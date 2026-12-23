"""Public, synthetic mock browser regression. Real Chromium required.

No private projects, browser doubles, network-dependent HTML or model API.
Returns nonzero on browser launch failure, assertion failure or missing
workflow observations. The intentionally broken and regressed drafts are
negative controls, not product data.
"""
from __future__ import annotations
import argparse,json,sys
from pathlib import Path
from frontreviewer import prepare_refinement,next_refinement_request,submit_refinement
from frontreviewer.browser_qualification import browser_doctor,browser_scope_report,recheck_browser,PASS,PENDING
from frontreviewer.browser_capture import capture_html
from frontreviewer.functional_gap_verification import _sha
from frontreviewer.role_acceptance import make_role_binding_task

def surf(kind,intent):return {"kind":kind,"intent":intent}
def obs(surface,o,read="text"):return {"action":"measure","surface":surface,"observation":o,"read":read,"require_visible":True}
def click(surface):return {"action":"click","surface":surface}
def ref(o):return {"observation":o}
def rel(id,op,left,right):
    return {"id":id,"operator":op,"measurement":id,"left":ref(left) if isinstance(left,str) else left,"right":ref(right) if isinstance(right,str) else right}
def identity_case():
    return {"id":"identity","kind":"RELATIONAL_WORKFLOW","intent":"Selected record's detail identity follows selection and restoration","target_ids":[],
        "surfaces":{"a":surf("CONTROL","Select initial record"),"b":surf("CONTROL","Select different record"),
                    "selected":surf("VIEW","Current selection"),"detail":surf("VIEW","Independent detail")},
        "steps":[obs("selected","baseline"),obs("detail","detail_before"),click("b"),obs("selected","trigger"),obs("detail","detail_after"),
                 click("a"),obs("detail","detail_restored"),obs("selected","positive_control")],
        "controls":[rel("changed","ne","baseline","trigger"),rel("restore","eq","baseline","positive_control")],
        "effects":[rel("dependent","eq","trigger","detail_after"),rel("restore_detail","eq","detail_before","detail_restored")]}
def arithmetic_case():
    return {"id":"arithmetic","kind":"RELATIONAL_WORKFLOW","intent":"Values for selected record produce difference independently","target_ids":[],
        "surfaces":{"a":surf("CONTROL","Select initial record"),"b":surf("CONTROL","Select second record"),"selected":surf("VIEW","Current selection"),
                    "observed":surf("VIEW","Observed count"),"reference":surf("VIEW","Reference count"),"derived":surf("VIEW","Displayed difference")},
        "steps":[obs("selected","baseline"),click("b"),obs("selected","trigger"),obs("observed","observed"),obs("reference","reference"),
                 obs("derived","derived"),click("a"),obs("selected","positive_control")],
        "controls":[rel("changed","ne","baseline","trigger"),rel("restore","eq","baseline","positive_control")],
        "effects":[rel("delta","number_eq","derived",{"difference":[ref("observed"),ref("reference")]})]}
def isolation_case():
    return {"id":"isolation","kind":"RELATIONAL_WORKFLOW","intent":"Local preview mutation leaves other record untouched, restores on reset","target_ids":[],
        "surfaces":{"prepare":surf("CONTROL","Prepare local preview"),"reset":surf("CONTROL","Reset preview"),
                    "current":surf("VIEW","Local preview outcome"),"other":surf("VIEW","Independent record status")},
        "steps":[obs("current","baseline"),obs("other","other_before"),click("prepare"),obs("current","trigger"),obs("other","other_after"),
                 click("reset"),obs("other","other_restored"),obs("current","positive_control")],
        "controls":[rel("changed","ne","baseline","trigger"),rel("restored","eq","baseline","positive_control")],
        "effects":[rel("isolated","eq","other_before","other_after"),rel("other_restored","eq","other_before","other_restored")]}
def fixed_case():
    checks={k:{"operator":"eq","expected":v,"measurement":k} for k,v in (("baseline","A"),("trigger","B"),("detail","B"),("positive_control","A"))}
    def m(selector,role):return {"action":"measure","selector":"#"+selector,"role":role,"read":"text","require_visible":True}
    def c(selector):return {"action":"click","selector":"#"+selector}
    return {"id":"fixed-detail","kind":"WORKFLOW","intent":"Fixed independent selection/detail fixture","target_ids":[],
            "checks":checks,"steps":[m("selected","baseline"),c("right"),m("selected","trigger"),m("detail","detail"),c("left"),m("selected","positive_control")]}
def candidate(*,stale=False,wrong_delta=False):
    return '''<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Record review fixture</title>
<style>body{font:16px sans-serif;margin:24px}button{height:42px;padding:6px 14px}output{display:block;margin:12px 0}</style></head>
<body><main><h1>Record preview</h1><button id="left">Select A</button><button id="right">Select B</button>
<p>Selected</p><output id="selected">A</output><p>Detail</p><output id="detail">A</output>
<p>Observed</p><output id="observed">10</output><p>Reference</p><output id="reference">8</output><p>Difference</p><output id="derived">2</output>
<button id="prepare">Prepare preview</button><button id="reset">Reset preview</button>
<p>Local outcome</p><output id="current">Draft</output><p>Other record</p><output id="other">Draft B</output></main>
<script>
const records=[{id:"A",observed:10,reference:8},{id:"B",observed:18,reference:13}];let active=0;
const el=id=>document.getElementById(id);
function render(){const x=records[active];el("selected").textContent=x.id;
''' + ('el("detail").textContent="A";' if stale else 'el("detail").textContent=x.id;') + '''
el("observed").textContent=x.observed;el("reference").textContent=x.reference;
''' + ('el("derived").textContent=x.reference-x.observed;' if wrong_delta else 'el("derived").textContent=x.observed-x.reference;') + '''
}
el("left").addEventListener("click",()=>{active=0;render()});el("right").addEventListener("click",()=>{active=1;render()});
el("prepare").addEventListener("click",()=>{el("current").textContent="Prepared"});
el("reset").addEventListener("click",()=>{el("current").textContent="Draft"});render();
</script></body></html>'''
def bind(task):
    h=task["html"];ids={"a":"left","b":"right"}
    tags={"left":"button","right":"button","prepare":"button","reset":"button"}
    rows=[]
    for c in task["cases"]:
        roles={}
        for role in c["surfaces"]:
            ident=ids.get(role,role);q='<'+tags.get(ident,"output")+' id="'+ident+'">'
            i=h.index(q)
            roles[role]={"status":"BOUND","selector":"#"+ident,"span":{"start":i,"end":i+len(q),"quote":q},"reason":"Public synthetic fixture semantic role"}
        rows.append({"case_id":c["id"],"roles":roles})
    return {"source_sha256":task["source_sha256"],"role_suite_sha256":task["role_suite_sha256"],"bindings":rows}
def require(condition,message):
    if not condition:raise AssertionError(message)
def write(path,obj):path.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
def step(s,h,exe):
    r=next_refinement_request(s);require(r is not None,"Expected repair request")
    return submit_refinement(s,h,request_sha256=r["request_sha256"],execution_authorizer=lambda digest,text:digest==_sha(h),
                             role_binding_provider=bind,executable_path=exe)
def actual_status(a):
    rows={}
    review=a["review"]
    require(review["capture_status"]=="CAPTURED","Real capture required at every revision")
    for key in ("suite","role_suite"):
        for r in review[key]["cases"]:
            t=r.get("receipt",{}).get("trial") or {}
            require(r["level"]=="LOCAL_BROWSER_UI" and r["receipt"]["status"]=="EXECUTED" and t.get("source_sha256")==a["source_sha256"]
                    and r["receipt"].get("browser_version"),"Complete real browser workflow required: "+r["id"])
            rows[r["id"]]=r["status"]
    return rows
def main(argv=None):
    p=argparse.ArgumentParser();p.add_argument("--out-dir",required=True);p.add_argument("--browser-executable")
    args=p.parse_args(argv);out=Path(args.out_dir);out.mkdir(parents=True,exist_ok=True)
    result={"status":"FAIL","negative_controls":"Deliberately broken public fixtures; expected failures must be observed, not skipped"}
    try:
        doctor=browser_doctor(executable_path=args.browser_executable);write(out/"doctor.json",doctor)
        require(doctor["status"]=="READY","Chromium doctor unavailable; no real test pass")
        # Native constraints on a real rendered field. No submission.
        native=capture_html('<label for="qty">Quantity</label><input id="qty" type="number" required min="0" max="100" value="12">',
                executable_path=args.browser_executable,execute_scripts=True,interactive=True,native_only=True)
        write(out/"native.json",native)
        require(native["status"]=="CAPTURED","Native capture missing")
        trials=native["native_validity"]["trials"]
        require(len(trials)==3 and all(t["status"]=="pass" for t in trials),"Required and min/max vectors must all be observed passing")
        s=prepare_refinement("View related records and validate a local preview",cases=[fixed_case()],role_cases=[identity_case(),arithmetic_case(),isolation_case()],
                             policy={"capture_browser":True,"max_repairs":3,"max_rejections":2})
        s=step(s,candidate(stale=True),args.browser_executable);write(out/"session.json",s)
        first=actual_status(s["attempts"][0]);require(first=={"fixed-detail":"FAIL","identity":"FAIL","arithmetic":"PASS","isolation":"PASS"},"Original defects and independent controls did not match")
        s=step(s,candidate(wrong_delta=True),args.browser_executable);write(out/"session.json",s)
        regression=actual_status(s["attempts"][1]);require(regression=={"fixed-detail":"PASS","identity":"PASS","arithmetic":"FAIL","isolation":"PASS"},"Arithmetic regression not observed")
        require(not s["attempts"][1]["accepted"] and s["accepted_index"]==0,"Regression must not replace baseline")
        good=candidate();s=step(s,good,args.browser_executable);write(out/"session.json",s)
        final=actual_status(s["attempts"][2]);require(all(x=="PASS" for x in final.values()) and len(final)==4,"Repaired candidate did not pass every workflow")
        require(s["attempts"][2]["accepted"] and s["accepted_index"]==2,"Correct repair must be accepted")
        gate=browser_scope_report(s);write(out/"browser_scope.json",gate);require(gate["browser_gate"]==PASS,"Strict final gate did not pass")
        # Requalification of unchanged exact accepted source and frozen oracle.
        replay=recheck_browser(s,good,trusted_source_sha256=_sha(good),role_mapping=bind(make_role_binding_task(good,s["role_suite"])),executable_path=args.browser_executable)
        write(out/"recheck.json",replay);require(replay["browser_scope"]["browser_gate"]==PASS,"Recheck must actually pass")
        result.update(status="PASS",browser_version=doctor["browser_version"],first=first,rejected=regression,final=final,native_trials=len(trials),recheck=replay["browser_scope"]["counts"])
    except Exception as exc:
        result.update(error_type=type(exc).__name__,reason=str(exc))
    write(out/"summary.json",result);print(json.dumps(result,ensure_ascii=False,indent=2))
    return 0 if result["status"]=="PASS" else 1

if __name__=="__main__":sys.exit(main())
