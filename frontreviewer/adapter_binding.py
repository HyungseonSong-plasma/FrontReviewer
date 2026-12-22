"""Compile declared API bindings and discover DOM candidates without guessing intent.

This module belongs to FrontReviewer. A binding is not a rule, and a source
hash is not authentication. Execution is opt-in, trusted, local test code.
"""
from __future__ import annotations
import json,re,subprocess
from pathlib import Path
from .html_extractor import Document,sha
from .workflow_scenarios import execute_scenarios,_validate_declaration

SCHEMA="frontreviewer.state-adapter/0.1"
IDENT=re.compile(r"^[A-Za-z_$][A-Za-z0-9_$]{0,79}$")
FORBIDDEN={"__proto__","prototype","constructor","eval","Function","globalThis","process","require"}
OPS={"select":{"record"},"edit":{"field","value"},"commit":set(),"discard":set()}
MAX_SCRIPTS=12
MAX_OUTPUT=8*1024*1024

def _name(v):
    if not isinstance(v,str) or not IDENT.fullmatch(v) or v in FORBIDDEN:
        raise ValueError("Unsafe or unsupported identifier")
    return v

def _path(v):
    if not isinstance(v,list) or not 1<=len(v)<=12:raise ValueError("Expected bounded identifier path")
    return [_name(x) for x in v]

def _arg(v,allowed,*,factory=False):
    if not isinstance(v,dict) or len(v)!=1:raise ValueError("Argument must declare one source")
    if "literal" in v:
        json.dumps(v["literal"],allow_nan=False)
        return v
    if "step" in v and not factory and v["step"] in allowed:return v
    if "global" in v and factory:return {"global":_name(v["global"])}
    raise ValueError("Unsupported argument source")

def _request(request):
    if not isinstance(request,dict) or request.get("schema")!=SCHEMA:
        raise ValueError("Explicit state adapter declaration required")
    if set(request)!={"schema","script_ids","factory","reader","actions","projection"}:
        raise ValueError("Unknown or missing binding members")
    ids=request["script_ids"]
    if not isinstance(ids,list) or not 1<=len(ids)<=MAX_SCRIPTS or not all(isinstance(x,str) and 0<len(x)<=128 for x in ids) or len(set(ids))!=len(ids):
        raise ValueError("Invalid script roster")
    f=request["factory"]
    if not isinstance(f,dict) or set(f)!={"path","args"} or not isinstance(f["args"],list) or len(f["args"])>12:raise ValueError("Invalid factory")
    factory={"path":_path(f["path"]),"args":[_arg(x,set(),factory=True) for x in f["args"]]}
    reader=_name(request["reader"])
    actions=request["actions"]
    if not isinstance(actions,dict) or not {"edit","commit"}<=set(actions) or not set(actions)<=set(OPS):raise ValueError("Invalid operation roster")
    out={}
    for op,a in actions.items():
        if not isinstance(a,dict) or set(a)!={"method","args"} or not isinstance(a["args"],list) or len(a["args"])>12:
            raise ValueError("Invalid method binding")
        args=[_arg(x,OPS[op]) for x in a["args"]]
        if {x["step"] for x in args if "step" in x}!=OPS[op]:raise ValueError("Every operation argument must be bound")
        out[op]={"method":_name(a["method"]),"args":args}
    p=request["projection"]
    if not isinstance(p,dict) or not {"selected","records","draft"}<=set(p) or not set(p)<={"selected","records","draft","permissions","edit_available","independent_edit_precondition","navigation_confirmation"}:
        raise ValueError("Invalid independent observation projection")
    records=p["records"]
    if not isinstance(records,dict) or set(records)!={"path","key"}:raise ValueError("Rows projection requires collection path and identity key")
    result={"selected":_path(p["selected"]),"draft":_path(p["draft"]),"records":{"path":_path(records["path"]),"key":_path(records["key"])}}
    # Do not bind draft and persisted records to the same source.
    dp=result["draft"];rp=result["records"]["path"]
    if dp[:len(rp)]==rp or rp[:len(dp)]==dp:raise ValueError("Draft and committed records must have distinct declared read paths")
    if "permissions" in p:
        v=p["permissions"]
        if not isinstance(v,dict) or set(v)!={"origin","edit","delete"}:raise ValueError("Explicit independent permissions required")
        result["permissions"]={k:_path(x) for k,x in v.items()}
    for k in ("edit_available","navigation_confirmation"):
        if k in p:result[k]=_path(p[k])
    if "independent_edit_precondition" in p:
        v=p["independent_edit_precondition"]
        if v=={"declared":True}:result["independent_edit_precondition"]=v
        else:result["independent_edit_precondition"]={"path":_path(v["path"])} if isinstance(v,dict) and set(v)=={"path"} else None
        if result["independent_edit_precondition"] is None:raise ValueError("Additional edit precondition must be explicitly declared or observed")
    return {"schema":SCHEMA,"script_ids":ids,"factory":factory,"reader":reader,"actions":out,"projection":result}

def compile_state_adapter(html,request):
    """Resolve script identifiers in exact source, without executing code."""
    contract=_request(request)
    doc=Document(html)
    if doc.truncated:raise ValueError("HTML node budget exceeded")
    scripts=[]
    for ident in contract["script_ids"]:
        nodes=[n for n in doc.nodes if not doc.in_inert(n) and n.attrs.get("id")==ident]
        if len(nodes)!=1:raise ValueError("Script ID missing or ambiguous")
        n=nodes[0];typ=n.attrs.get("type","").lower().split(";")[0].strip()
        if n.tag!="script" or "src" in n.attrs or typ not in ("","text/javascript","application/javascript"):
            raise ValueError("Only unique inline classic JavaScript scripts are supported")
        body=doc.raw_text(n)
        scripts.append({"id":ident,"sha256":sha(body),"source_line":n.line})
    return {"schema":SCHEMA,"input_sha256":sha(html),"script_bindings":scripts,"request":contract,
            "status":"COMPILED_NOT_EXECUTED","boundary":"Explicit API and independent-state bindings, not automatically proven semantics."}

def read_embedded_adapter(html):
    """Read one explicit authored adapter and workflow contract from HTML.

    This is an intent declaration, not extracted truth or permission to run.
    Compute the input digest instead of embedding a self-referential hash.
    """
    doc=Document(html)
    if doc.truncated:raise ValueError("HTML node budget exceeded")
    nodes=[n for n in doc.nodes if not doc.in_inert(n) and n.tag=="script" and "data-frontreviewer-adapter" in n.attrs]
    if not nodes:return None
    if len(nodes)!=1 or nodes[0].attrs.get("type","").lower().split(";")[0].strip()!="application/json" or "src" in nodes[0].attrs:
        raise ValueError("Expected one inline JSON adapter declaration")
    data=json.loads(doc.raw_text(nodes[0]))
    if not isinstance(data,dict) or set(data)!={"binding","workflow"} or not isinstance(data["workflow"],dict):
        raise ValueError("Invalid embedded adapter shape")
    workflow=dict(data["workflow"])
    if "source_sha256" in workflow:raise ValueError("Embedded workflow must omit self-referential source digest")
    workflow["source_sha256"]=sha(html)
    _validate_declaration(workflow)
    if workflow["scope"]!="EXECUTED_JS_STATE_HANDLER":raise ValueError("Embedded adapter is JS-state only")
    compiled=compile_state_adapter(html,data["binding"])
    return {"compiled_adapter":compiled,"workflow":workflow,"status":"AUTHORED_BINDINGS_NOT_EXECUTED"}

def state_driver(html,compiled,*,trusted=False,node="node"):
    """Return a generic isolated-VM driver. No app-specific JavaScript bridge.

    Node VM is not a security sandbox. Only explicitly authorized trusted
    HTML and declarations may be executed; this function does not run code
    unless trusted=True.
    """
    if trusted is not True:raise ValueError("Trusted local execution must be explicitly enabled")
    canonical=compile_state_adapter(html,compiled["request"])
    if canonical!=compiled:raise ValueError("Stale or modified compiled adapter")
    doc=Document(html)
    bodies={n.attrs.get("id"):doc.raw_text(n) for n in doc.nodes if n.tag=="script" and not doc.in_inert(n) and n.attrs.get("id") in compiled["request"]["script_ids"]}
    packet={"request":compiled["request"],"scripts":[bodies[x["id"]] for x in compiled["script_bindings"]]}
    script=Path(__file__).resolve().parents[1]/"web"/"state_adapter_runner.js"
    if not script.is_file():raise ValueError("Generic state adapter runtime missing")
    def drive(steps):
        if not isinstance(steps,list) or len(steps)>12:raise ValueError("Step budget exceeded")
        for s in steps:
            if not isinstance(s,dict) or s.get("op") not in compiled["request"]["actions"] or set(s)!={"op",*OPS[s["op"]]}:
                raise ValueError("Unbound operation or arguments")
        result=subprocess.run([node,str(script)],input=json.dumps({**packet,"steps":steps},ensure_ascii=False,allow_nan=False),
                              text=True,capture_output=True,check=True,timeout=10)
        if len(result.stdout.encode("utf8"))>MAX_OUTPUT:raise ValueError("State output exceeds budget")
        value=json.loads(result.stdout)
        if not isinstance(value,list) or len(value)!=len(steps)+1:raise ValueError("Adapter must return complete trace")
        return value
    return drive

def run_bound_workflow(html,request,declaration,*,trusted=False,limit=300,node="node"):
    _validate_declaration(declaration)
    if declaration["source_sha256"]!=sha(html):raise ValueError("Workflow contract source digest mismatch")
    if declaration["scope"]!="EXECUTED_JS_STATE_HANDLER":raise ValueError("This runner provides JS-state evidence only")
    compiled=compile_state_adapter(html,request)
    required={"edit","commit"}|({"select"} if declaration["switch_entity"] else set())|({"discard"} if declaration["discard_available"] else set())
    if not required<=set(compiled["request"]["actions"]):raise ValueError("Required action binding missing")
    projection=compiled["request"]["projection"]
    if declaration["independent_permissions"] and not {"permissions","edit_available","independent_edit_precondition"}<=set(projection):raise ValueError("Permission projection missing")
    report=execute_scenarios(declaration,state_driver(html,compiled,trusted=trusted,node=node),limit=limit)
    return {"compiled_adapter":compiled,"workflow_report":report,"boundary":"Actual trusted local JS API execution; not real browser interaction."}

# DOM inventory is an independent lane. These are candidates only, never
# authorization to click a business action or to assert stored-state meaning.
def discover_dom_bindings(inventory):
    controls=inventory["controls"];groups={};records=[]
    for c in controls:
        if c.get("region_subject") is not None:groups.setdefault(c["region_subject"],[]).append(c)
    regions={r["subject"]:r for r in inventory["regions"]}
    candidates=[]
    for rid,cs in groups.items():
        fields={};actions={"commit":[],"discard":[]}
        for c in cs:
            if c["hidden_by_markup"]:continue
            a=c.get("declared_markers",{});field=a.get("data-field")
            if field and c["tag"] in {"input","textarea","select"}:
                fields.setdefault(field,[]).append({"subject":c["subject"],"selector":c["selector"],"disabled_declared":c["disabled_declared"],"basis":"exact data-field marker"})
            if c["tag"]!="button" and c.get("role")!="button":continue
            hints=set(c["action_hints"]);marker=a.get("data-action","")
            for kind,tokens in (("commit",{"save","apply","commit","update","submit","reserve"}),("discard",{"discard","cancel","reset","close"})):
                if hints&tokens or marker.lower() in tokens:
                    actions[kind].append({"subject":c["subject"],"selector":c["selector"],"marker":marker or None,"basis":"explicit marker" if marker.lower() in tokens else "lexical hint","disabled_declared":c["disabled_declared"]})
        if not fields and not any(actions.values()):continue
        unique_fields={k:v[0] for k,v in fields.items() if len(v)==1}
        candidates.append({"region":rid,"region_selector":regions.get(rid,{}).get("selector"),"fields":unique_fields,
                           "ambiguous_field_ids":sorted(k for k,v in fields.items() if len(v)!=1),
                           "actions":actions,"unique_action_candidate_count":sum(len(v)==1 for v in actions.values()),
                           "status":"CANDIDATES_ONLY","missing":["confirmed action effects","independent committed record read","active workflow context"]})
    # Keep unscoped markers in their own inventory. Do not join a footer
    # action to the nearest arbitrary editor or infer persistence.
    unscoped=[];declared_actions=[];record_markers=[]
    for c in controls:
        a=c.get("declared_markers",{})
        if a.get("data-action"):
            declared_actions.append({"subject":c["subject"],"selector":c["selector"],"action_id":a["data-action"],"effect":a.get("data-effect"),
                                     "region_subject":c.get("region_subject"),"hidden_by_markup":c["hidden_by_markup"],"status":"AUTHORED_ACTION_MARKER"})
        if c.get("region_subject") is None and (a.get("data-action") or a.get("data-field") or c["action_hints"]):
            unscoped.append({"subject":c["subject"],"selector":c["selector"],"markers":a,"action_hints":c["action_hints"],"status":"UNSCOPED_NOT_JOINED"})
        for k in ("data-record","data-review-record","data-select","data-project","data-row"):
            if a.get(k):record_markers.append({"subject":c["subject"],"selector":c["selector"],"attribute":k,"value":a[k],"status":"IDENTITY_MARKER_CANDIDATE"})
    for row in inventory["selectable_rows"]:
        records.append({"subject":row["subject"],"selector":row["selector"],"selected_declared":row["selected_declared"],"markers":row.get("declared_markers",{}),
                        "status":"ROW_SELECTION_CANDIDATE","basis":"explicit aria-selected in table/grid"})
    return {"schema":"frontreviewer.dom-binding-candidates/0.1","inventory_sha256":inventory["source_sha256"],
            "regions":candidates,"records":records,"unscoped":unscoped,"declared_actions":declared_actions,"record_markers":record_markers,"summary":{"candidate_regions":len(candidates),"unambiguous_field_markers":sum(len(x["fields"]) for x in candidates),
                "ambiguous_field_markers":sum(len(x["ambiguous_field_ids"]) for x in candidates),"unique_action_candidates":sum(x["unique_action_candidate_count"] for x in candidates),"selectable_rows":len(records),"declared_action_markers":len(declared_actions),"unscoped_candidates":len(unscoped),"record_marker_candidates":len(record_markers)},
            "boundary":"Regional exact identifiers and lexical candidates only. Missing or ambiguous committed-state/intent bindings prevent business workflow execution."}

def main():
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("html",type=Path)
    p.add_argument("--binding",type=Path,help="Omit with --workflow to use an explicitly embedded adapter")
    p.add_argument("--workflow",type=Path)
    p.add_argument("--trusted",action="store_true",help="Run explicitly trusted local JavaScript (not sandboxed)")
    p.add_argument("--limit",type=int,default=300)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    if not a.trusted:p.error("--trusted required for JavaScript execution")
    html=a.html.read_text(encoding="utf8")
    if bool(a.binding)!=bool(a.workflow):p.error("Supply both external declarations, or neither")
    if a.binding:
        request=json.loads(a.binding.read_text(encoding="utf8"));workflow=json.loads(a.workflow.read_text(encoding="utf8"))
    else:
        embedded=read_embedded_adapter(html)
        if embedded is None:p.error("No embedded adapter declaration")
        request=embedded["compiled_adapter"]["request"];workflow=embedded["workflow"]
    r=run_bound_workflow(html,request,workflow,trusted=True,limit=a.limit)
    with a.out.open("x",encoding="utf8") as f:json.dump(r,f,ensure_ascii=False,indent=2,allow_nan=False)
    print(r["workflow_report"]["counts"])
    return 1 if r["workflow_report"]["counts"].get("mismatch") else 2

if __name__=="__main__":raise SystemExit(main())
