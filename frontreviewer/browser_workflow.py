"""Declarative browser UI workflow driver for trusted, instrumented local HTML.

Independent committed-state JSON is authored by the application. UI draft,
selected row and enabled state are read from actual DOM. No business method is
called by evaluation; steps use normal browser clicks/fills. A missing state
read or ambiguous marker abstains. The caller must explicitly trust the HTML.
"""
from __future__ import annotations
import json,re
from pathlib import Path
from .html_extractor import sha,MAX_BYTES
from .workflow_scenarios import execute_scenarios,_validate_declaration
from .browser_capture import open_offline_page
from .value_validation import finite_number

SCHEMA="frontreviewer.browser-workflow-binding/0.1"
MARKER=re.compile(r"^data-[a-z][a-z0-9-]{0,60}$")
VALUE=re.compile(r"^[A-Za-z0-9_.:-]{1,120}$")
def _value(x):
    if not isinstance(x,str) or not VALUE.fullmatch(x):raise ValueError("Unsupported or unsafe marker value")
    return x
def _marker(x):
    if not isinstance(x,str) or not MARKER.fullmatch(x):raise ValueError("Explicit data-* marker required")
    return x
def _selector(attr,value):return "["+attr+"="+json.dumps(_value(value))+"]"
def validate_binding(html,binding,declaration):
    _validate_declaration(declaration)
    if declaration["scope"]!="EXECUTED_BROWSER_UI" or declaration["source_sha256"]!=sha(html):
        raise ValueError("Exact browser workflow declaration required")
    if declaration["independent_permissions"]:raise ValueError("Permission workflow requires a dedicated independent authorization binding")
    if not isinstance(binding,dict) or set(binding)!={"schema","source_sha256","state_script_id","editor_id","row_attribute","field_attribute","action_attribute","commit","discard","synchronous"} or binding["schema"]!=SCHEMA or binding["source_sha256"]!=sha(html):
        raise ValueError("Exact browser binding required")
    if binding.get("synchronous") is not True:raise ValueError("Only explicitly synchronous local mock workflows are supported")
    for k in ("state_script_id","editor_id","commit"):_value(binding[k])
    for k in ("row_attribute","field_attribute","action_attribute"):_marker(binding[k])
    if len({binding[k] for k in ("row_attribute","field_attribute","action_attribute")})!=3:raise ValueError("Row, field and action markers must differ")
    if declaration["discard_available"]:
        _value(binding["discard"])
        if binding["discard"]==binding["commit"]:raise ValueError("Commit and discard must have distinct bindings")
    elif binding["discard"] is not None:raise ValueError("Discard outside declared workflow")
    for k in declaration["fields"]:_value(k)
    if len(html.encode("utf8"))>MAX_BYTES:raise ValueError("HTML size limit")
    return binding

def _unique(locator):
    if locator.count()!=1:raise ValueError("Expected unique live binding")
    return locator

def _field_value(el,schema):
    info=el.evaluate("el=>({tag:el.localName,type:el.type,multiple:!!el.multiple,value:el.value,checked:!!el.checked})")
    tag=info.get("tag");typ=info.get("type")
    if info.get("multiple"):raise ValueError("Compound native editor unsupported")
    if schema["kind"]=="boolean":
        if tag!="input" or typ!="checkbox":raise ValueError("Expected checkbox editor")
        return info["checked"]
    if schema["kind"]=="choice":
        if tag!="select":raise ValueError("Expected native select")
        return info["value"]
    if tag not in {"input","textarea"} or (tag=="input" and typ not in {"text","search","tel","url","email","number"}):
        raise ValueError("Unsupported scalar editor")
    x=info["value"]
    if schema["kind"]=="number":
        n=finite_number(x)
        return n if n is not None else x
    return x

def page_driver(html,binding,declaration,new_page,*,trusted=False):
    """Create resettable browser driver against the documented page protocol.

    Test doubles may exercise this protocol, but only actual Chromium launch
    through run_browser_workflow may be labelled executed browser UI.
    """
    validate_binding(html,binding,declaration)
    if trusted is not True:raise ValueError("Explicitly trusted local test execution required")
    fields=declaration["fields"]
    def read(page):
        script=_unique(page.locator('script[type="application/json"]'+_selector("id",binding["state_script_id"])))
        payload=json.loads(script.text_content())
        if not isinstance(payload,dict) or not isinstance(payload.get("records"),dict):raise ValueError("Independent committed records missing")
        records=payload["records"]
        if not all(isinstance(k,str) and VALUE.fullmatch(k) and isinstance(v,dict) for k,v in records.items()):raise ValueError("Invalid record identity or value")
        rows=page.locator("["+binding["row_attribute"]+'][aria-selected="true"]')
        selected=_unique(rows).get_attribute(binding["row_attribute"])
        if selected not in records:raise ValueError("Selected row not bound to committed record")
        if payload.get("selected") is not None and payload["selected"]!=selected:raise ValueError("App selection and DOM selection disagree")
        editor=_unique(page.locator(_selector("id",binding["editor_id"])))
        draft={}
        for key,schema in fields.items():
            control=editor.locator(_selector(binding["field_attribute"],key))
            if control.count()==0:continue
            el=_unique(control)
            if not el.is_visible():continue
            draft[key]=_field_value(el,schema)
        result={"selected":selected,"records":records,"draft":draft}
        if "navigation_confirmation" in payload and type(payload["navigation_confirmation"]) is bool:
            result["navigation_confirmation"]=payload["navigation_confirmation"]
        return result
    def drive(steps):
        if not isinstance(steps,list) or len(steps)>12:raise ValueError("Step budget")
        context,page=new_page()
        try:
            trace=[read(page)]
            for step in steps:
                op=step["op"];editor=_unique(page.locator(_selector("id",binding["editor_id"])))
                if op=="select":
                    if not declaration["switch_entity"]:raise ValueError("Selection not declared")
                    # Explicit record surface only; no text-label guessing.
                    row=_unique(page.locator(_selector(binding["row_attribute"],step["record"])))
                    if row.get_attribute("aria-selected") not in {"true","false"}:raise ValueError("Selection marker missing")
                    # Do not let a generic center click accidentally activate
                    # an independent nested action. Dedicated marked selection
                    # surfaces are supported; composite rows need a specific adapter.
                    if row.evaluate("el=>!!el.querySelector('button,input,select,textarea,a[href],[role=button],[role=link],[contenteditable=true]')"):
                        raise ValueError("Composite row target is ambiguous")
                    row.click()
                elif op=="edit":
                    field=step["field"];schema=fields[field]
                    el=_unique(editor.locator(_selector(binding["field_attribute"],field)))
                    _field_value(el,schema) # establish editor family before action
                    v=step["value"]
                    if schema["kind"]=="boolean":
                        if type(v) is not bool:raise ValueError("Unrepresentable boolean")
                        el.set_checked(v)
                    elif schema["kind"]=="choice":
                        if not isinstance(v,str):raise ValueError("Unrepresentable choice")
                        el.select_option(value=v)
                    else:el.fill(str(v))
                elif op in {"commit","discard"}:
                    val=binding[op]
                    if val is None:raise ValueError("Unbound operation")
                    _unique(editor.locator(_selector(binding["action_attribute"],val))).click()
                else:raise ValueError("Unsupported step")
                # No synthetic event or direct business state mutation.
                if page.url!="about:blank":raise ValueError("Unexpected navigation")
                trace.append(read(page))
            return trace
        finally:context.close()
    return drive

def run_browser_workflow(html,binding,declaration,*,trusted=False,limit=30,executable_path=None,viewport=(1280,800)):
    validate_binding(html,binding,declaration)
    if trusted is not True:raise ValueError("Explicit trust required")
    if type(limit) is not int or not 1<=limit<=60:raise ValueError("Browser workflow trial budget")
    if len(viewport)!=2 or any(type(v) is not int or not 240<=v<=4096 for v in viewport):raise ValueError("Invalid viewport")
    def unavailable(reason):
        return {"schema":SCHEMA,"status":"UNAVAILABLE","input_sha256":sha(html),"reason":reason,"workflow_report":None,
                "boundary":"No browser workflow observations."}
    if executable_path is not None and not Path(executable_path).is_file():return unavailable("Specified browser executable is missing")
    try:from playwright.sync_api import sync_playwright
    except ImportError:return unavailable("Optional Playwright package not installed")
    try:
        with sync_playwright() as pw:
            kw={"headless":True,"timeout":15000}
            if executable_path is not None:kw["executable_path"]=str(executable_path)
            browser=pw.chromium.launch(**kw)
            try:
                driver=page_driver(html,binding,declaration,lambda:open_offline_page(browser,html,viewport,execute_scripts=True),trusted=True)
                r=execute_scenarios(declaration,driver,limit=limit)
                return {"schema":SCHEMA,"status":"EXECUTED","input_sha256":sha(html),"browser_version":browser.version,"viewport":list(viewport),"workflow_report":r,
                        "boundary":"Offline browser sample with authored independent state projection; no backend or authorization certification."}
            finally:browser.close()
    except Exception as exc:return unavailable("Browser or baseline failed: "+type(exc).__name__)

def main():
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("html",type=Path)
    p.add_argument("--binding",type=Path,required=True)
    p.add_argument("--workflow",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--trusted",action="store_true")
    p.add_argument("--browser-executable")
    p.add_argument("--limit",type=int,default=30)
    a=p.parse_args()
    if not a.trusted:p.error("--trusted required for local interactive execution")
    r=run_browser_workflow(a.html.read_text(encoding="utf8"),json.loads(a.binding.read_text(encoding="utf8")),
                           json.loads(a.workflow.read_text(encoding="utf8")),trusted=True,limit=a.limit,executable_path=a.browser_executable)
    with a.out.open("x",encoding="utf8") as f:json.dump(r,f,indent=2,ensure_ascii=False,allow_nan=False)
    print(r["status"],(r.get("workflow_report") or {}).get("counts",{}))
    return 1 if (r.get("workflow_report") or {}).get("counts",{}).get("mismatch") else 2

if __name__=="__main__":raise SystemExit(main())
