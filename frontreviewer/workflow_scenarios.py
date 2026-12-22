"""Generate and evaluate record-editor experiments from explicit capabilities.

The driver is a trusted, resettable test adapter. It executes only the given
steps and returns independent snapshots; it receives no expected answers.
The same experiments apply to state/handler adapters and browser adapters,
but their evidence scopes must stay distinct.
"""
from __future__ import annotations
from collections import Counter
from copy import deepcopy
from .reasoning import RULES
from .observation_gate import evaluate_observations
from .value_validation import validate_value,json_equal,finite_number
from .html_extractor import sha
import json

SCHEMA="frontreviewer.workflow-scenarios/0.1"
KINDS={"number","text","boolean","choice"}
MAX_RECORDS=12
MAX_FIELDS=16
MAX_SCENARIOS=300

def value_vectors(schema,current):
    """Deterministic valid alternative and invalid single-fault candidates.
    Values are screened by the declared contract, not by a product response.
    No claim about representability in a particular editor is made.
    """
    kind=schema.get("kind")
    if kind not in KINDS:return None,[]
    valid=[];invalid=[("blank","")]
    if kind=="number":
        n=finite_number(current)
        if n is not None:valid.extend([n+1,n-1,n+0.5,n-0.5])
        valid.extend([0,1,-1,2])
        if "min" in schema:
            lo=schema["min"];valid.extend([lo,lo+1]);invalid.append(("below_min",lo-1))
            if schema.get("exclusive_min"):invalid.append(("exclusive_min",lo))
        if "max" in schema:
            hi=schema["max"];valid.extend([hi,hi-1]);invalid.append(("above_max",hi+1))
            if schema.get("exclusive_max"):invalid.append(("exclusive_max",hi))
        if schema.get("integer"):invalid.extend([("fractional",0.5),("unsafe_integer","9007199254740993")])
        invalid.append(("not_number","not-a-number"))
    elif kind=="text":valid=[str(current)+" review-probe","review-probe"]
    elif kind=="boolean":valid=[not current]
    elif kind=="choice":valid=list(schema.get("choices",[]));invalid.append(("not_choice","__review_probe_invalid_choice__"))
    alternate=next((v for v in valid if not json_equal(v,current) and not validate_value(v,schema,"field")),None)
    cases=[]
    for label,v in invalid:
        if validate_value(v,schema,"field") and not any(json_equal(v,x["value"]) for x in cases):
            cases.append({"case":label,"value":v,"issues":validate_value(v,schema,"field")})
    return alternate,cases

def _validate_declaration(d):
    if not isinstance(d,dict) or d.get("scope") not in ("EXECUTED_JS_STATE_HANDLER","EXECUTED_BROWSER_UI","TEST_FIXTURE_STATE"):
        raise ValueError("Explicit evidence scope is required")
    if not isinstance(d.get("source_sha256"),str) or len(d["source_sha256"])!=64 or any(c not in "0123456789abcdef" for c in d["source_sha256"]):
        raise ValueError("Exact source SHA256 required")
    if not isinstance(d.get("intent_source"),str) or not d["intent_source"].strip():raise ValueError("Normative source is required")
    if any(type(d.get(k)) is not bool for k in ("entity_scoped","explicit_commit","discard_available","switch_entity","independent_permissions","validate_before_commit")):
        raise ValueError("Explicit workflow semantics required")
    if not d["explicit_commit"]:raise ValueError("This adapter family requires an explicit commit contract")
    fields=d.get("fields")
    if not isinstance(fields,dict) or not fields or len(fields)>MAX_FIELDS:raise ValueError("Invalid field roster")
    for k,v in fields.items():
        if not isinstance(k,str) or not k or not isinstance(v,dict) or v.get("kind") not in KINDS:raise ValueError("Invalid scalar field contract")
        # Reject non-finite, non-JSON declarations.
        json.dumps(v,allow_nan=False)
    return fields

def declaration_from_model(model,context_id,*,supported_fields,capabilities):
    """Build a scalar workflow declaration from an authored model.

    Adapter declares a specific context and its action/state bindings. Use
    only exact field identifiers in that context, excluding conditional and
    sweep fields until a dedicated adapter establishes their active state.
    Authored validation constraints are not guessed from current behavior.
    """
    contexts=[c for c in model["contexts"] if c["id"]==context_id]
    if len(contexts)!=1:raise ValueError("Explicit unique context required")
    c=contexts[0];schemas=model["field_schemas"]
    supported=set(supported_fields)
    allowed=set(c["required_fields"])-set(c.get("field_conditions",{}))-set(c.get("sweep_fields",[]))
    fields={k:schemas[k] for k in sorted(supported&allowed) if k in schemas and schemas[k].get("kind") in KINDS}
    if not fields:raise ValueError("No supported unconditional scalar fields")
    d={**capabilities,"source_sha256":model["source"]["source_sha256"],
       "fields":fields,"validate_before_commit":bool(c.get("validate_values")),
       "model_context":context_id,"field_binding_boundary":"Adapter declares exact field IDs; active bindings and state must be measured."}
    _validate_declaration(d)
    return d

def _snapshot(s):
    if not isinstance(s,dict) or not isinstance(s.get("records"),dict) or not isinstance(s.get("draft"),dict) or not isinstance(s.get("selected"),str) or s["selected"] not in s["records"]:
        raise ValueError("Snapshot must expose selected identity, committed records and draft independently")
    for k,v in s["records"].items():
        if not isinstance(k,str) or not isinstance(v,dict):raise ValueError("Invalid record snapshot")
    json.dumps(s,allow_nan=False)
    return s

def _step(op,**args):return {"op":op,**args}

def generate_scenarios(declaration,initial,*,limit=MAX_SCENARIOS):
    """No test results or fault labels consumed. Each case has fresh state."""
    fields=_validate_declaration(declaration);base=_snapshot(initial)
    if type(limit) is not int or not 1<=limit<=MAX_SCENARIOS:raise ValueError("Invalid scenario budget")
    records=sorted(base["records"]);selected=base["selected"]
    if len(records)>MAX_RECORDS:records=[selected]+[r for r in records if r!=selected][:MAX_RECORDS-1]
    scenarios=[];deferred=[];total=0
    def add(prop,expected,record,field,steps,facts,**details):
        nonlocal total
        total+=1
        payload={"property":prop,"expected":expected,"record":record,"field":field,"steps":steps,"facts":facts,**details}
        ident=sha(json.dumps(payload,sort_keys=True,ensure_ascii=False,allow_nan=False))[:20]
        if len(scenarios)<limit:scenarios.append({"id":"scenario:"+ident,"subject":"trial:"+ident,**payload})
        else:deferred.append({"id":"scenario:"+ident,"property":prop,"record":record,"field":field,"reason":"scenario budget"})
    txn=[["editable","yes"],["commit","explicit"],["dismiss","available"]]
    entity=[["selection","entity"],["editable","yes"]]
    nav=entity+[["commit","explicit"],["navigation","switch_entity"]]
    value=[["operation","commit_configuration"],["inputs","required_active_values"]]
    auth=[["operation","edit_record"],["record_origin","mixed"],["authorization","explicit_operation_permissions"]]
    # Normative permission facts come from an explicit permission model,
    # not an observed UI's enabled state or an origin label.
    permissions=base.get("permissions",{})
    origins={p.get("origin") for p in permissions.values() if isinstance(p,dict) and isinstance(p.get("origin"),str)}
    for record in records:
        if record!=selected and not declaration["switch_entity"]:continue
        select=[_step("select",record=record)] if record!=selected else []
        other=next((x for x in records if x!=record),None) if declaration["switch_entity"] else None
        if declaration["independent_permissions"] and len(origins)>=2 and permissions.get(record,{}).get("edit") is True:
            add("edit_availability","enabled_when_permitted",record,None,select,auth+[["permission","edit_allowed"]],
                experiment="permission",target=record)
        if permissions.get(record,{}).get("edit") is False:continue
        for field,schema in sorted(fields.items()):
            if field not in base["records"][record]:continue
            old=base["records"][record][field]
            if validate_value(old,schema,field):continue
            alternate,invalid=value_vectors(schema,old)
            if alternate is not None:
                edit=select+[_step("edit",field=field,value=alternate)]
                if declaration["discard_available"]:
                    add("draft","isolated",record,field,edit,txn,experiment="draft",value=alternate)
                    add("dismiss","discard_draft",record,field,edit+[_step("discard")],txn,experiment="dismiss",value=alternate)
                    add("commit","publish_draft",record,field,edit+[_step("commit")],txn,experiment="commit",value=alternate)
                if declaration["entity_scoped"]:
                    add("state_scope","entity",record,field,edit+[_step("commit")],entity,experiment="scope",value=alternate)
                    if other is not None:
                        switch=[_step("select",record=other),_step("select",record=record)]
                        add("reselect","restore_entity_state",record,field,edit+[_step("commit")]+switch,entity,experiment="reselect",value=alternate,other=other)
                        add("draft_navigation","preserve_or_confirm",record,field,edit+switch,nav,experiment="navigation",value=alternate,other=other)
                        add("draft_scope","entity",record,field,edit+switch,nav,experiment="draft_scope",value=alternate,other=other)
            if declaration["validate_before_commit"]:
                for vector in invalid:
                    add("value_gate","validate_before_commit",record,field,select+[_step("edit",field=field,value=vector["value"]),_step("commit")],
                        value,experiment="invalid",value=vector["value"],vector=vector["case"],issues=vector["issues"])
    return {"schema":SCHEMA,"declaration":deepcopy(declaration),"initial_sha256":sha(json.dumps(base,sort_keys=True,ensure_ascii=False)),
            "scenarios":scenarios,"deferred":deferred,"total_generated":total,
            "record_scope":records,"records_omitted":len(base["records"])-len(records),"boundary":"Generated cases are not observations. One fresh, trusted test instance per case."}

def _evaluate(case,trace,initial):
    """Return a measured predicate or abstain when a prerequisite is missing."""
    states=[_snapshot(s) for s in trace]
    steps=case["steps"];record=case["record"];field=case["field"];exp=case["experiment"]
    if len(states)!=len(steps)+1 or not json_equal(states[0],initial):return None,"fresh baseline not established"
    offset=int(bool(steps and steps[0]["op"]=="select"))
    before=states[offset]
    if before["selected"]!=record:return None,"target selection not established"
    if not json_equal(before["records"],initial["records"]):return None,"selection changed committed records"
    if exp=="permission":
        if before.get("permissions",{}).get(record,{}).get("edit") is not True:return None,"edit authorization not established"
        if before.get("independent_edit_precondition") is not True:return None,"other editing preconditions not established"
        if type(before.get("edit_available")) is not bool:return None,"edit availability not observed"
        return before["edit_available"],"authorized record editor availability"
    old=before["records"][record].get(field)
    if field not in before["draft"] or not json_equal(before["draft"][field],old):return None,"clean editable baseline not established"
    edit=states[offset+1];after=states[-1]
    if edit["selected"]!=record or field not in edit["draft"] or not json_equal(edit["draft"][field],case["value"]):return None,"test edit not established (rejected or normalized)"
    same=lambda a,b:json_equal(a,b)
    unchanged=same(edit["records"],before["records"])
    if exp=="draft":return unchanged,"committed state before and after draft edit"
    if not unchanged:return None,"upstream draft isolation failed"
    if exp=="dismiss":
        return after["selected"]==record and same(after["records"],before["records"]) and field in after["draft"] and same(after["draft"][field],old),"dismiss and restore persisted value"
    if exp=="invalid":
        return same(after["records"],before["records"]),"invalid value must not publish"
    if exp in {"commit","scope","reselect"}:
        committed=states[offset+2]
        if record not in committed["records"] or field not in committed["records"][record]:return None,"committed target missing"
        published=same(committed["records"][record][field],case["value"])
        if exp=="commit":return published,"explicit commit publishes test value"
        if not published:return None,"upstream commit not established"
        if exp=="scope":
            a={k:v for k,v in before["records"].items() if k!=record};b={k:v for k,v in committed["records"].items() if k!=record}
            return same(a,b),"non-target committed records unchanged"
        if states[offset+3]["selected"]!=case["other"] or after["selected"]!=record:return None,"away/return selection not established"
        if not same(after["records"],committed["records"]):return False,"reselection mutated committed state"
        return field in after["draft"] and same(after["draft"][field],case["value"]),"reselection restores committed value"
    away=states[offset+2]
    if exp=="navigation" and away["selected"]==record and away.get("navigation_confirmation") is True and same(away["records"],before["records"]) and same(away["draft"].get(field),case["value"]):
        return True,"navigation explicitly confirmed or withheld while draft remains"
    if away["selected"]!=case["other"] or after["selected"]!=record:return None,"away/return selection not established"
    if exp=="navigation":
        return same(after["records"],before["records"]) and same(after["draft"].get(field),case["value"]),"draft preserved on away/return without publishing"
    if exp=="draft_scope":
        other=case["other"]
        if field not in before["records"][other] or field not in away["draft"]:return None,"other record field not observed"
        if same(before["records"][other][field],case["value"]):return None,"test value does not distinguish the other record"
        return same(away["draft"][field],before["records"][other][field]) and same(away["records"],before["records"]),"other record does not inherit pending value"
    return None,"unsupported experiment"

def execute_scenarios(declaration,driver,*,limit=MAX_SCENARIOS):
    """driver(steps) -> snapshots [initial, after_step1, ...]. Fresh per call.

    Driver is trusted external code, never inferred from arbitrary JavaScript.
    It sees only operation arguments, not case labels or expected values.
    """
    _validate_declaration(declaration)
    initial=_snapshot(driver([])[0])
    plan=generate_scenarios(declaration,initial,limit=limit)
    probes=[];results=[];audits=[]
    for case in plan["scenarios"]:
        subject=case["subject"];p=case["property"]
        # Independent trial scope; avoids cross-subject joins and preserves
        # Principia's bounded inference budget.
        facts=[[subject,*f] for f in case["facts"]]
        inferred=evaluate_observations(facts,[],rules=RULES)
        expected={(r["subject"],r["property"]):r["expected"] for r in inferred["requirements"] if r["status"]=="unobserved"}
        if expected.get((subject,p))!=case["expected"]:raise ValueError("Experiment not justified by active Principia requirement")
        evidence={"source_sha256":declaration["source_sha256"],"source_kind":declaration["scope"],"intent_source":declaration["intent_source"],"steps":case["steps"],"record":case["record"],"field":case["field"]}
        try:
            trace=driver(deepcopy(case["steps"]))
            outcome,reason=_evaluate(case,trace,initial)
            evidence.update(trace=trace,reason=reason)
        except Exception as exc:
            outcome=None;evidence["reason"]="driver or snapshot failed: "+type(exc).__name__
        probe={"id":case["id"],"subject":subject,"property":p,"status":"unobserved" if outcome is None else "observed","evidence":evidence}
        if outcome is not None:probe["observed"]=case["expected"] if outcome else "measured_counterexample"
        probes.append(probe)
        audit=evaluate_observations(facts,[probe],rules=RULES)
        # Keep results and proof traces; raw traces are stored once in probes.
        audits.append({"case_id":case["id"],"requirements":audit["requirements"],"counts":audit["counts"]})
        req=next((r for r in audit["requirements"] if r["subject"]==subject and r["property"]==p),None)
        results.append({"id":case["id"],"property":case["property"],"record":case["record"],"field":case["field"],"experiment":case["experiment"],
                        "vector":case.get("vector"),"status":req["status"] if req else "unmapped","reason":probe["evidence"]["reason"]})
    return {"schema":SCHEMA,"plan":plan,"results":results,"counts":dict(Counter(r["status"] for r in results)),
            "case_audits":audits,"probes":probes,"coverage":"SAMPLED_NOT_RELEASE_CERTIFICATION","boundary":"Only executed declared record-editor experiments. State-handler evidence is not browser interaction, accessibility, backend persistence, or authorization enforcement."}

def main():
    import argparse,subprocess
    from pathlib import Path
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("html",type=Path)
    p.add_argument("--declaration",required=True,type=Path,help="Explicit JSON workflow contract, bound to the HTML digest")
    p.add_argument("--driver",required=True,type=Path,help="Trusted local Node adapter (executed as code); not a sandbox")
    p.add_argument("--limit",type=int,default=MAX_SCENARIOS)
    p.add_argument("--out",required=True,type=Path)
    a=p.parse_args()
    src=a.html.resolve();driver_path=a.driver.resolve()
    declaration=json.loads(a.declaration.read_text(encoding="utf8"))
    if declaration.get("source_sha256")!=sha(src.read_text(encoding="utf8")):p.error("Contract source digest does not match the supplied HTML")
    def driver(steps):
        result=subprocess.run(["node",str(driver_path),str(src)],input=json.dumps(steps,ensure_ascii=False,allow_nan=False),
                              capture_output=True,text=True,timeout=10,check=True)
        if len(result.stdout.encode("utf8"))>8*1024*1024:raise ValueError("Driver output exceeds capture budget")
        return json.loads(result.stdout)
    report=execute_scenarios(declaration,driver,limit=a.limit)
    with a.out.open("x",encoding="utf8") as f:json.dump(report,f,indent=2,ensure_ascii=False,allow_nan=False)
    print(report["counts"],report["coverage"])
    return 1 if report["counts"].get("mismatch") else 2

if __name__=="__main__":raise SystemExit(main())
