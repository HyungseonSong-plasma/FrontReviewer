"""Bounded declarative local browser runner for functional verification.

Opt-in trusted mock execution only. No page-supplied code injection, arbitrary
evaluation, external navigation, query-string construction or backend calls.
The runner records observations; it does not choose expected values.
"""
from __future__ import annotations
import re
from uuid import uuid4
from .functional_gap_verification import _check,_seal,_sha,_matches,record_trial
from .browser_capture import open_offline_page
from .html_extractor import MAX_BYTES

SCHEMA="frontreviewer.functional-probe-binding/0.1"
ID=re.compile(r"^#[A-Za-z_][A-Za-z0-9_-]{0,119}$")
MARKERS=re.compile(r'^(?:\[data-[a-z][a-z0-9-]{0,60}="[A-Za-z0-9_.:-]{1,120}"\]){1,4}$')
ATTR=re.compile(r"^(?:data-[a-z][a-z0-9-]{0,60}|aria-[a-z][a-z0-9-]{0,60}|role)$")
READS={"text","value","checked","visible","enabled","count","attribute","text_value_pair"}

def _selector(s):
    if not isinstance(s,str) or not (ID.fullmatch(s) or MARKERS.fullmatch(s)):raise ValueError("Use an exact ID or data marker selector")
    return s

def bind_probe(html,contract,steps):
    _check(contract,"contract_sha256")
    if contract["source_sha256"]!=_sha(html):raise ValueError("Foreign probe source")
    if not isinstance(steps,list) or not 1<=len(steps)<=80:raise ValueError("Probe step budget")
    roles=[]
    for s in steps:
        if not isinstance(s,dict):raise ValueError("Invalid probe step")
        op=s.get("action");_selector(s.get("selector"))
        if op in ("click","check","uncheck","blur"):
            if set(s)!={"action","selector"}:raise ValueError("Unexpected action arguments")
        elif op in ("fill","select"):
            if set(s)!={"action","selector","value"} or not isinstance(s["value"],str) or len(s["value"])>512:raise ValueError("Invalid action value")
        elif op=="measure":
            read=s.get("read");keys={"action","selector","role","read"}
            if "require_visible" in s:
                if s["require_visible"] is not True or read=="count":raise ValueError("Invalid visibility requirement")
                keys.add("require_visible")
            if read=="text_value_pair":
                keys.add("value_selector");_selector(s.get("value_selector"))
                if s["value_selector"]==s["selector"]:raise ValueError("Paired observation requires distinct surfaces")
            if read=="attribute":
                keys.add("attribute")
                if not isinstance(s.get("attribute"),str) or not ATTR.fullmatch(s["attribute"]):raise ValueError("Unsupported attribute")
            if set(s)!=keys or read not in READS or s["role"] not in contract["checks"]:raise ValueError("Invalid observation binding")
            roles.append(s["role"])
        else:raise ValueError("Unsupported action")
    # Exact role order: establishes baseline then trigger, then all affected
    # outcomes, then positive control. Require actual interaction before the
    # trigger and between outcomes and positive control.
    if len(roles)!=len(set(roles)) or set(roles)!=set(contract["checks"]) or roles[:2]!=["baseline","trigger"] or roles[-1]!="positive_control":raise ValueError("Missing, duplicate or out-of-order observation roles")
    idx={s["role"]:i for i,s in enumerate(steps) if s["action"]=="measure"}
    effect_end=max(idx[r] for r in roles if r not in ("baseline","trigger","positive_control"))
    if not any(s["action"]!="measure" for s in steps[idx["baseline"]+1:idx["trigger"]]) or not any(s["action"]!="measure" for s in steps[effect_end+1:idx["positive_control"]]):
        raise ValueError("Trigger and positive-control UI interactions required")
    return _seal({"schema":SCHEMA,"source_sha256":_sha(html),"contract_sha256":contract["contract_sha256"],"steps":steps},"binding_sha256")

def _walk(page,binding,contract=None):
    """Use Playwright-like locators; unexecuted later steps remain unobserved."""
    observations={};executed=[];error=None
    for i,s in enumerate(binding["steps"]):
        try:
            el=page.locator(s["selector"]);op=s["action"]
            if op=="measure" and s["read"]=="count":
                v=el.count()
            else:
                if el.count()!=1:raise ValueError("Observation/action binding not unique")
                if op=="click":el.click()
                elif op=="check":el.check()
                elif op=="uncheck":el.uncheck()
                elif op=="blur":el.blur()
                elif op=="fill":el.fill(s["value"])
                elif op=="select":el.select_option(value=s["value"])
                else:
                    if s.get("require_visible") and not el.is_visible():raise ValueError("Required observation is not visible")
                    read=s["read"]
                    if read=="text_value_pair":
                        other=page.locator(s["value_selector"])
                        if other.count()!=1 or (s.get("require_visible") and not other.is_visible()):raise ValueError("Paired observation unavailable")
                        v={"text":el.inner_text(timeout=2500),"value":other.input_value(timeout=2500)}
                    elif read=="text":v=el.inner_text(timeout=2500)
                    elif read=="value":v=el.input_value(timeout=2500)
                    elif read=="checked":v=el.is_checked()
                    elif read=="visible":v=el.is_visible()
                    elif read=="enabled":v=el.is_enabled()
                    elif read=="attribute":v=el.get_attribute(s["attribute"],timeout=2500)
            if op=="measure":observations[s["role"]]={"value":v,"evidence":{"binding_sha256":binding["binding_sha256"],"step":i,"selector":s["selector"],"read":s["read"],"attribute":s.get("attribute"),"require_visible":s.get("require_visible",False),"value_selector":s.get("value_selector")}}
            executed.append(i)
            if contract is not None and op=="measure" and s["role"] in ("baseline","trigger") and not _matches(contract["checks"][s["role"]],v):
                error={"step":i,"reason":"PRECONDITION_FAILED"};break
        except Exception as exc:
            error={"step":i,"reason":type(exc).__name__};break
    return observations,executed,error

def run_probe(html,contract,binding,*,trusted_html=False,executable_path=None,viewport=(1280,800)):
    if trusted_html is not True:raise ValueError("Explicit trust in local executable HTML required")
    if len(html.encode())>MAX_BYTES:raise ValueError("HTML size budget")
    _check(binding,"binding_sha256")
    if binding!=bind_probe(html,contract,binding["steps"]):raise ValueError("Invalid binding")
    if len(viewport)!=2 or any(type(x) is not int or not 240<=x<=4096 for x in viewport):raise ValueError("Invalid viewport")
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:return {"status":"UNAVAILABLE","reason":"PLAYWRIGHT_NOT_INSTALLED","trial":None}
    try:
        with sync_playwright() as pw:
            kwargs={"headless":True,"timeout":15000}
            if executable_path is not None:kwargs["executable_path"]=str(executable_path)
            browser=pw.chromium.launch(**kwargs)
            try:
                context,page=open_offline_page(browser,html,viewport,execute_scripts=True)
                try:observations,executed,error=_walk(page,binding,contract)
                finally:context.close()
                trial=record_trial(contract,execution_level="LOCAL_BROWSER_UI",execution_id=str(uuid4()),observations=observations)
                return {"status":"PARTIAL" if error else "EXECUTED","error":error,"executed_steps":executed,"browser_version":browser.version,"viewport":list(viewport),"trial":trial,
                        "boundary":"Fresh offline browser, exact mock source. UI observation only; no domain/backend authorization or actual hardware verification."}
            finally:browser.close()
    except Exception as exc:
        return {"status":"UNAVAILABLE","reason":type(exc).__name__,"trial":None}
