"""Held-out semantic acceptance cases with post-generation source binding.

The host supplies independent role-based scenarios before generation. Neither
the binding selectors nor oracle appear in the generation handoff. A separate
interpreter binds roles to exact existing markup after generation. Only the
offline browser runner measures runtime behavior; a declared missing source
role is a design contrast, not observed runtime absence.
"""
from __future__ import annotations
from collections import Counter
from decimal import Decimal,InvalidOperation,localcontext
from copy import deepcopy
from html.parser import HTMLParser
from uuid import uuid4
import re

from .functional_gap_verification import _check,_seal,_sha,_digest,_canonical,_text,_bounded,record_trial
from .functional_probe_runner import _selector,_walk,ATTR
from .browser_capture import open_offline_page
from .html_extractor import Document,_is_control
from .refinement_suite import _matches_selector
from .specification_completion import generation_handoff

SCHEMA="frontreviewer.role-acceptance/0.1"
TOKEN=re.compile(r"^[A-Za-z0-9_.:-]{1,100}$")
MAX_CASES=24
MAX_SURFACES=16
KINDS={"CONTROL","FIELD","VIEW","ANY"}
READS={"text","value","checked","visible","enabled","attribute"}
OPS={"eq","ne","contains","not_contains","number_eq"}
ACTIONS={"click","check","uncheck","blur","fill","select"}

def _token(s):return isinstance(s,str) and TOKEN.fullmatch(s) is not None

def _validate_ref(ref,obs,*,numeric=False,depth=0):
    if not isinstance(ref,dict) or len(ref)!=1:raise ValueError("Use a bounded relation operand")
    if "observation" in ref:
        if not _token(ref["observation"]) or ref["observation"] not in obs:raise ValueError("Unknown observation role")
    elif "literal" in ref:_bounded(ref["literal"],2048)
    elif numeric and depth==0 and ("difference" in ref or "sum" in ref):
        key=next(iter(ref));parts=ref[key]
        if not isinstance(parts,list) or not (len(parts)==2 if key=="difference" else 2<=len(parts)<=8):raise ValueError("Invalid bounded arithmetic operand")
        for p in parts:_validate_ref(p,obs,numeric=True,depth=1)
    else:raise ValueError("Unknown relation operand")

def _refs(ref):
    if "observation" in ref:return {ref["observation"]}
    if "literal" in ref:return set()
    return set().union(*(_refs(v) for v in next(iter(ref.values()))))

def _validate_cases(cases,targets):
    if not isinstance(cases,list) or len(cases)>MAX_CASES:raise ValueError("Role case budget")
    seen=set()
    for c in cases:
        if (not isinstance(c,dict) or not _token(c.get("id")) or c["id"] in seen or not _text(c.get("intent"),800)
            or not isinstance(c.get("target_ids"),list) or any(not isinstance(t,str) for t in c["target_ids"])
            or len(c["target_ids"])!=len(set(c["target_ids"])) or any(t not in targets for t in c["target_ids"]) or not isinstance(c.get("surfaces"),dict)
            or not 1<=len(c["surfaces"])<=MAX_SURFACES):raise ValueError("Invalid independent role case")
        seen.add(c["id"])
        for k,v in c["surfaces"].items():
            if not _token(k) or not isinstance(v,dict) or set(v)!={"kind","intent"} or v["kind"] not in KINDS or not _text(v["intent"],500):
                raise ValueError("Invalid semantic surface role")
        core={"id","kind","intent","target_ids","surfaces"}
        if c.get("kind")=="SOURCE_ROLE":
            if set(c)!=core or len(c["surfaces"])!=1:raise ValueError("Source role cases census exactly one semantic role")
            continue
        if c.get("kind")!="RELATIONAL_WORKFLOW" or set(c)!=core|{"steps","controls","effects"}:
            raise ValueError("Unknown role case kind")
        if not isinstance(c["steps"],list) or not 5<=len(c["steps"])<=60:raise ValueError("Workflow step budget")
        obs={};actions=[];used=set()
        for i,step in enumerate(c["steps"]):
            if not isinstance(step,dict) or step.get("surface") not in c["surfaces"]:raise ValueError("Unknown semantic surface")
            used.add(step["surface"])
            op=step.get("action");kind=c["surfaces"][step["surface"]]["kind"]
            if op=="measure":
                read=step.get("read");keys={"action","surface","observation","read"}
                if read=="attribute":
                    keys.add("attribute")
                    if not isinstance(step.get("attribute"),str) or not ATTR.fullmatch(step["attribute"]):raise ValueError("Unsupported measurement attribute")
                if "require_visible" in step:
                    keys.add("require_visible")
                    if step["require_visible"] is not True:raise ValueError("Invalid visibility check")
                if read in ("text","value","checked","attribute") and step.get("require_visible") is not True:raise ValueError("Value and text measurements must be visible")
                if (set(step)!=keys or read not in READS or not _token(step["observation"]) or step["observation"] in obs):
                    raise ValueError("Invalid or duplicate observation")
                obs[step["observation"]]=i
            elif op in ACTIONS:
                if kind not in ("CONTROL","FIELD"):raise ValueError("Interaction requires declared control or field")
                keys={"action","surface"}
                if op in ("fill","select"):
                    keys.add("value")
                    if not isinstance(step.get("value"),str) or len(step["value"])>512:raise ValueError("Invalid action value")
                if set(step)!=keys:raise ValueError("Unsupported interaction argument")
                actions.append(i)
            else:raise ValueError("Unsupported workflow action")
        if used!=set(c["surfaces"]) or not {"baseline","trigger","positive_control"}<=set(obs) or len(obs)<4:
            raise ValueError("Require baseline, trigger, effect and positive control observations")
        if not (obs["baseline"]<obs["trigger"]<obs["positive_control"]==len(c["steps"])-1 and
                any(obs["baseline"]<i<obs["trigger"] for i in actions)):
            raise ValueError("Ordered baseline, trigger and final positive control required")
        control_steps=[c["steps"][obs[k]] for k in ("baseline","trigger","positive_control")]
        if any({k:v for k,v in step.items() if k!="observation"}!={k:v for k,v in control_steps[0].items() if k!="observation"} for step in control_steps[1:]):
            raise ValueError("Baseline, trigger and restoration must measure the same state surface")
        restore=max(actions)
        effects_obs={k for k,i in obs.items() if k not in ("baseline","trigger","positive_control") and obs["trigger"]<i<restore
                     and c["steps"][i]["surface"]!=control_steps[0]["surface"]}
        if not effects_obs or not obs["trigger"]<restore<obs["positive_control"]:
            raise ValueError("Require independent effect observation followed by positive-control interaction")
        ids=set();control_refs=set();effect_refs=set()
        for lane,refs in (("controls",control_refs),("effects",effect_refs)):
            if not isinstance(c[lane],list) or not 1<=len(c[lane])<=12:raise ValueError("Nonempty bounded relation list required")
            for rel in c[lane]:
                if (not isinstance(rel,dict) or set(rel)!={"id","measurement","operator","left","right"}
                    or not _token(rel["id"]) or rel["id"] in ids or not _text(rel["measurement"],500) or rel["operator"] not in OPS):
                    raise ValueError("Invalid independent relation")
                ids.add(rel["id"])
                numeric=rel["operator"]=="number_eq"
                _validate_ref(rel["left"],obs,numeric=numeric);_validate_ref(rel["right"],obs,numeric=numeric)
                related=_refs(rel["left"])|_refs(rel["right"])
                if rel["left"]==rel["right"] or not related:raise ValueError("Trivial relation")
                refs.update(related)
        if not {"baseline","trigger","positive_control"}<=control_refs or not effects_obs&effect_refs:
            raise ValueError("Control relations must establish baseline/trigger/positive control, effects must test outcomes")
        # A change between identity/state observations is required. This avoids
        # vacuous pass when the intended trigger never actually occurs.
        if not any(r["operator"]=="ne" and {r["left"].get("observation"),r["right"].get("observation")}=={"baseline","trigger"} for r in c["controls"]):
            raise ValueError("Controls must establish a changed trigger")
        if not any(r["operator"]=="eq" and {r["left"].get("observation"),r["right"].get("observation")}=={"baseline","positive_control"} for r in c["controls"]):
            raise ValueError("Controls must establish restored state")

def make_role_suite(plan,cases):
    h=generation_handoff(plan)
    if h["original_brief"] is None:raise ValueError("Role suite needs original task")
    _validate_cases(cases,{x["id"] for x in h["applicability_decisions"]})
    return _seal({"schema":SCHEMA+".suite","plan_sha256":plan["plan_sha256"],"cases":deepcopy(cases),
                  "boundary":"Host-declared independent local mock oracle; no selectors or expected values supplied during generation."},"role_suite_sha256")

def check_role_suite(plan,suite):
    _check(suite,"role_suite_sha256")
    if suite!=make_role_suite(plan,suite["cases"]):raise ValueError("Foreign or changed role suite")

def make_role_binding_task(html,suite):
    _check(suite,"role_suite_sha256")
    doc=Document(html)
    if doc.truncated:raise ValueError("Incomplete HTML source")
    return {"schema":SCHEMA+".binding-task","source_sha256":_sha(html),"role_suite_sha256":suite["role_suite_sha256"],
            "html":html,"cases":[{k:deepcopy(c[k]) for k in ("id","intent","surfaces")} for c in suite["cases"]],
            "mapping_schema":{"source_sha256":"exact source digest","role_suite_sha256":"suite digest",
              "bindings":[{"case_id":"case id","roles":{"surface role":
                {"status":"BOUND","selector":"unique exact #id or data marker","span":"exact opening tag span","reason":"semantic fit"}}}],
              "missing_role":{"status":"MISSING_IN_DECLARED_SOURCE","scope_span":"entire exact HTML source span","reason":"why a complete authored source review did not identify an equivalent role"}},
            "instructions":["Map semantically equivalent existing roles without editing HTML or requiring a specific widget or identifier.",
                            "Use exact opening-tag spans and unique selectors. Do not infer presence from code comments or names alone.",
                            "Omit uncertain roles. A missing-role declaration requires explicit review of the entire authored source and is only a source design interpretation, never runtime absence. Do not mark a dynamically constructed or uncertain role missing.",
                            "No workflow steps, relation operators or private test vectors are supplied; do not invent any."]}

class _Tags(HTMLParser):
    def __init__(self,html):
        super().__init__(convert_charrefs=True);self.lines=[0]
        for m in re.finditer("\n",html):self.lines.append(m.end())
        self.tags={};self.feed(html);self.close()
    def handle_starttag(self,tag,attrs):
        line,col=self.getpos();start=self.lines[line-1]+col;raw=self.get_starttag_text()
        self.tags[start]=(start+len(raw),tag)
    handle_startendtag=handle_starttag

def _source_span(html,s,*,whole=False):
    if (not isinstance(s,dict) or set(s)!={"start","end","quote"} or type(s["start"]) is not int or type(s["end"]) is not int
        or not 0<=s["start"]<s["end"]<=len(html) or html[s["start"]:s["end"]]!=s["quote"]
        or (whole and (s["start"],s["end"])!=(0,len(html)))):raise ValueError("Exact source span required")

def bind_role_suite(html,suite,mapping=None):
    t=make_role_binding_task(html,suite)
    if mapping is None:mapping={k:t[k] for k in ("source_sha256","role_suite_sha256")}|{"bindings":[]}
    if (not isinstance(mapping,dict) or set(mapping)!={"source_sha256","role_suite_sha256","bindings"} or
        any(mapping[k]!=t[k] for k in ("source_sha256","role_suite_sha256")) or not isinstance(mapping["bindings"],list)
        or len(mapping["bindings"])>MAX_CASES):raise ValueError("Foreign or malformed role binding")
    doc=Document(html);tags=_Tags(html);case_by={c["id"]:c for c in suite["cases"]};seen=set();rows={}
    non_ui={"head","script","style","meta","link","title","base"}
    live=[n for n in doc.nodes if not doc.in_inert(n) and n.tag not in non_ui and not any(a.tag in non_ui for a in doc.ancestors(n))]
    for b in mapping["bindings"]:
        if (not isinstance(b,dict) or set(b)!={"case_id","roles"} or b["case_id"] not in case_by or b["case_id"] in seen or
            not isinstance(b["roles"],dict) or not set(b["roles"])<=set(case_by[b["case_id"]]["surfaces"])):raise ValueError("Invalid role mapping")
        seen.add(b["case_id"]);c=case_by[b["case_id"]];row={};selectors=set();node_ids=set()
        for role,v in b["roles"].items():
            if not isinstance(v,dict) or not _text(v.get("reason"),1000):raise ValueError("Role binding needs semantic rationale")
            if v.get("status")=="MISSING_IN_DECLARED_SOURCE":
                if set(v)!={"status","scope_span","reason"}:raise ValueError("Invalid declared source absence")
                _source_span(html,v["scope_span"],whole=True)
                row[role]=deepcopy(v);continue
            if v.get("status")!="BOUND" or set(v)!={"status","selector","span","reason"}:raise ValueError("Unknown role binding")
            selector=_selector(v["selector"]);_source_span(html,v["span"])
            if selector in selectors:raise ValueError("Independent roles must have distinct surfaces")
            selectors.add(selector)
            nodes=[n for n in live if _matches_selector(n,selector)]
            if len(nodes)!=1:raise ValueError("Role selector not uniquely bound in source")
            n=nodes[0]
            if n.index in node_ids:raise ValueError("Semantic roles cannot alias the same source node")
            node_ids.add(n.index);start=tags.lines[n.line-1]+n.col
            if start!=v["span"]["start"] or tags.tags.get(start)!=(v["span"]["end"],n.tag):
                raise ValueError("Role anchor does not identify selected opening tag")
            kind=c["surfaces"][role]["kind"]
            if (kind=="CONTROL" and not _is_control(n) or
                kind=="FIELD" and n.tag not in ("input","select","textarea")):raise ValueError("Source element does not match declared role kind")
            row[role]={**deepcopy(v),"tag":n.tag,"hidden_markup":doc.hidden_markup(n)}
        rows[b["case_id"]]=row
    # Do not retain repeated full HTML in each missing-role row.
    for row in rows.values():
        for v in row.values():
            if v["status"]=="MISSING_IN_DECLARED_SOURCE":v["scope_span"]={k:v["scope_span"][k] for k in ("start","end")}|{"source_sha256":_sha(html)}
    return _seal({"schema":SCHEMA+".binding","source_sha256":_sha(html),"role_suite_sha256":suite["role_suite_sha256"],
                  "rows":rows},"role_binding_sha256")

def _workflow_contract(html,suite,c,binding,steps):
    return _seal({"schema":SCHEMA+".workflow-contract","source_sha256":_sha(html),"role_suite_sha256":suite["role_suite_sha256"],
                  "role_binding_sha256":binding["role_binding_sha256"],"steps_sha256":_digest(steps),"case_id":c["id"],
                  "checks":{s["observation"]:{"measurement":s["observation"]} for s in c["steps"] if s["action"]=="measure"}},
                 "contract_sha256")

def _bound_steps(c,roles):
    steps=[]
    for step in c["steps"]:
        s={k:v for k,v in step.items() if k not in ("surface","observation")}
        s["selector"]=roles[step["surface"]]["selector"]
        if s["action"]=="measure":s["role"]=step["observation"]
        steps.append(s)
    return steps

def run_role_workflow(html,contract,steps,*,trusted_html=False,executable_path=None,viewport=(1280,800)):
    if trusted_html is not True:raise ValueError("Explicit trust for exact local source required")
    _check(contract,"contract_sha256")
    if contract["source_sha256"]!=_sha(html) or contract["steps_sha256"]!=_digest(steps):raise ValueError("Foreign workflow source or changed steps")
    if not isinstance(steps,list) or not 5<=len(steps)<=60:raise ValueError("Invalid workflow budget")
    for s in steps:
        _selector(s["selector"])
        if s["action"] not in ACTIONS|{"measure"}:raise ValueError("Unsupported action")

    binding=_seal({"source_sha256":_sha(html),"contract_sha256":contract["contract_sha256"],"steps":deepcopy(steps)},"binding_sha256")
    try:from playwright.sync_api import sync_playwright
    except ImportError:return {"status":"UNAVAILABLE","reason":"PLAYWRIGHT_NOT_INSTALLED","trial":None}
    try:
        with sync_playwright() as pw:
            kw={"headless":True,"timeout":15000}
            if executable_path is not None:kw["executable_path"]=str(executable_path)
            browser=pw.chromium.launch(**kw)
            try:
                context,page=open_offline_page(browser,html,viewport,execute_scripts=True)
                try:observations,executed,error=_walk(page,binding)
                finally:context.close()
                trial=record_trial(contract,execution_level="LOCAL_BROWSER_UI",execution_id=str(uuid4()),observations=observations)
                return {"status":"PARTIAL" if error else "EXECUTED","error":error,"executed_steps":executed,
                        "browser_version":browser.version,"viewport":list(viewport),"trial":trial}
            finally:browser.close()
    except Exception as exc:return {"status":"UNAVAILABLE","reason":type(exc).__name__,"trial":None}

def _number(x):
    if type(x) is int:x=str(x)
    if not isinstance(x,str) or not re.fullmatch(r"[+-]?(?:[0-9]{1,20})(?:\.[0-9]{1,8})?",x.strip()):return None
    try:return Decimal(x.strip())
    except InvalidOperation:return None

def _relation(r,values):
    def read(x):
        if "literal" in x:return True,x["literal"]
        if "observation" in x:
            key=x["observation"];return key in values,values.get(key)
        kind=next(iter(x));parts=[]
        for child in x[kind]:
            ok,v=read(child);n=_number(v)
            if not ok or n is None:return False,None
            parts.append(n)
        with localcontext() as ctx:
            ctx.prec=40
            return True,parts[0]-parts[1] if kind=="difference" else sum(parts,Decimal(0))
    ok,a=read(r["left"]);ok2,b=read(r["right"])
    if not ok or not ok2:return None
    op=r["operator"]
    if op=="number_eq":
        a=a if isinstance(a,Decimal) else _number(a);b=b if isinstance(b,Decimal) else _number(b)
        return a==b if a is not None and b is not None else None
    if op=="eq":return _canonical(a)==_canonical(b)
    if op=="ne":return _canonical(a)!=_canonical(b)
    if not isinstance(a,str) or not isinstance(b,str) or not b:return None
    return b in a if op=="contains" else b not in a

def evaluate_role_suite(html,suite,mapping=None,*,authorized=False,executable_path=None,viewport=(1280,800)):
    if type(authorized) is not bool:raise ValueError("Explicit authorization flag required")
    if len(viewport)!=2 or any(type(x) is not int or not 240<=x<=4096 for x in viewport):raise ValueError("Invalid viewport")
    binding=bind_role_suite(html,suite,mapping)
    rows=[]
    for c in suite["cases"]:
        roles=binding["rows"].get(c["id"],{})
        missing=[k for k,v in roles.items() if v["status"]=="MISSING_IN_DECLARED_SOURCE"]
        unbound=sorted(set(c["surfaces"])-set(roles))
        row={"id":c["id"],"kind":c["kind"],"intent":c["intent"],"target_ids":c["target_ids"],"bound_roles":sorted(k for k,v in roles.items() if v["status"]=="BOUND"),
             "declared_missing_roles":missing,"unbound_roles":unbound,"status":"UNOBSERVED","level":"NOT_EXECUTED"}
        if c["kind"]=="SOURCE_ROLE":
            if missing:row.update(status="FAIL",level="DECLARED_SOURCE_INTERPRETATION",reason="INDEPENDENTLY_DECLARED_SOURCE_ROLE_ABSENCE")
            elif not unbound:
                # Presence in authored markup is not CSS visibility or runtime.
                hidden=[k for k,v in roles.items() if v.get("hidden_markup")]
                row.update(status="UNOBSERVED" if hidden else "PASS",level="SOURCE_DIAGNOSTIC",reason="ROLE_HIDDEN_IN_MARKUP" if hidden else None)
            else:row["reason"]="SOURCE_ROLE_UNBOUND"
        elif missing or unbound:row["reason"]="WORKFLOW_SURFACES_NOT_FULLY_BOUND"
        elif not authorized:row["reason"]="EXACT_CANDIDATE_NOT_AUTHORIZED_FOR_SCRIPT_EXECUTION"
        else:
            steps=_bound_steps(c,roles)
            contract=_workflow_contract(html,suite,c,binding,steps)
            receipt=run_role_workflow(html,contract,steps,trusted_html=True,executable_path=executable_path,viewport=viewport)
            row.update(receipt=receipt,contract_sha256=contract["contract_sha256"],reason=receipt.get("reason") or "INCOMPLETE_WORKFLOW_OBSERVATION")
            t=receipt.get("trial")
            if t is not None:
                _check(t,"trial_sha256")
                if (t["source_sha256"]!=_sha(html) or t["contract_sha256"]!=contract["contract_sha256"] or
                    t["case_id"]!=c["id"] or set(t["observations"])-set(contract["checks"])):raise ValueError("Foreign relational trial")
                values={k:v["value"] for k,v in t["observations"].items()}
                controls={r["id"]:_relation(r,values) for r in c["controls"]}
                effects={r["id"]:_relation(r,values) for r in c["effects"]}
                complete=(receipt["status"]=="EXECUTED" and t["execution_level"]=="LOCAL_BROWSER_UI" and set(values)==set(contract["checks"])
                          and all(v is True for v in controls.values()) and all(v is not None for v in effects.values()))
                row.update(level=t["execution_level"],controls=controls,effects=effects,failed_relations=[k for k,v in effects.items() if v is False])
                if complete:row.update(status="PASS" if all(effects.values()) else "FAIL",reason=None)
                else:row["reason"]="CONTROL_OR_COMPLETE_LOCAL_BROWSER_EVIDENCE_REQUIRED"
        rows.append(row)
    return _seal({"schema":SCHEMA+".report","source_sha256":_sha(html),"role_suite_sha256":suite["role_suite_sha256"],
                  "binding":binding,"cases":rows,"counts":dict(Counter(r["status"] for r in rows)),
                  "boundary":"Source interpretation and real local workflow outcomes remain separate. No claim about unseen paths or production behavior."},"role_report_sha256")
