"""Evidence-gated verification of consequence-derived functional obligations.

The engine compares observations with a separately sealed, source-bound
test contract. It never treats an absent declaration, handler name, skipped
test, simulation, or domain guess as a confirmed UI implementation gap.
"""
from __future__ import annotations
from collections import Counter,defaultdict
from hashlib import sha256
import json
import re
from .consequence_reasoning import DESIGN

SCHEMA="frontreviewer.functional-gap-verification/0.1"
MAX_CASES=1024
MAX_TRIALS=2048
# Baseline establishes initial reachability; trigger proves the source
# changed; positive_control proves the repaired/allowed route still works.
# The outcome roles are independent and capability-specific.
OUTCOMES={
    "reconcile_identity":("stale_reference_reconciled","independent_state_preserved"),
    "recompute_or_mark_stale":("derived_value_current_or_stale",),
    "revalidate_shared_allocation":("invalid_allocation_rejected","valid_allocation_accepted"),
    "revalidate_prerequisite":("invalid_operation_blocked","published_state_preserved"),
    "explain_prerequisite":("reason_present","resolution_route_present"),
    "bind_result_revision":("historical_revision_preserved","current_revision_distinguished"),
    "refresh_or_label_projection":("projection_current_or_stale","authoritative_state_preserved"),
    "recheck_authority":("unauthorized_operation_denied","independent_enforcement"),
}
ROLE_INTENT={
    "baseline":"Observe the reachable initial state before changing the upstream input.",
    "trigger":"Observe that the intended upstream mutation actually occurred.",
    "positive_control":"Restore a valid input and observe that the normal operation or projection works.",
    "stale_reference_reconciled":"Observe that an old reference is invalidated, remapped only by verified identity, or explicitly marked stale.",
    "independent_state_preserved":"Read independent committed state; verify it has not been overwritten.",
    "derived_value_current_or_stale":"Read the derived value or explicit stale status, not just the initiating field.",
    "invalid_allocation_rejected":"Observe refusal of an invalid allocation under the known accounting policy.",
    "valid_allocation_accepted":"Observe acceptance of a valid allocation under that same policy.",
    "invalid_operation_blocked":"Observe a consequential operation being refused under the invalid prerequisite.",
    "published_state_preserved":"Read committed state independently after the rejected attempt.",
    "reason_present":"Observe the currently applicable explanation before attempting the operation.",
    "resolution_route_present":"Observe an actionable resolution route or specific missing input.",
    "historical_revision_preserved":"Read historical output and its original revision.",
    "current_revision_distinguished":"Observe current versus historical revision identification.",
    "projection_current_or_stale":"Observe the dependent representation after the mutation.",
    "authoritative_state_preserved":"Read authoritative state separately from the representation.",
    "unauthorized_operation_denied":"Observe denied operation under an established authorization change.",
    "independent_enforcement":"Observe independent authorization enforcement outside the UI.",
}
DOMAIN_CAPS={"revalidate_shared_allocation","recheck_authority"}
LEVELS={"LOCAL_BROWSER_UI","SIMULATED_EVENT","HOST_OBSERVATION"}
SCOPE="LOCAL_UI_MOCK"

def _canonical(x):return json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False)
def _digest(x):return sha256(_canonical(x).encode()).hexdigest()
def _seal(x,key):return {**x,key:_digest(x)}
def _check(x,key):
    if not isinstance(x,dict) or x.get(key)!=_digest({k:v for k,v in x.items() if k!=key}):raise ValueError("Changed or invalid verification object")
def _sha(s):return sha256(s.encode()).hexdigest()
def _bounded(x,limit=16000):
    if len(_canonical(x).encode())>limit:raise ValueError("Observation or contract value exceeds budget")
    return x
def _text(s,lim=1000):
    return isinstance(s,str) and bool(s.strip()) and len(s)<=lim
def _anchors(html,anchors):
    if not isinstance(anchors,list) or not 1<=len(anchors)<=8:raise ValueError("Require exact source evidence")
    for a in anchors:
        if not isinstance(a,dict) or set(a)!={"start","end","quote"}:raise ValueError("Require exact source evidence")
        i,j=a["start"],a["end"]
        if type(i) is not int or type(j) is not int or not 0<=i<j<=len(html) or j-i>1600 or html[i:j]!=a["quote"]:raise ValueError("Source evidence not anchored")
def _case_id(lane,r,scenario):return "fg:"+_digest([lane,r["target"],r["capability"],scenario])[:28]

def make_verification_plan(source_sha256,declared=None,static=None):
    """One independent test obligation per capability × initiating scenario.

    Keep declaration and static lanes distinct; do not pool similarly named
    DOM/state owners or automatically promote a provisional relationship.
    """
    cases=[];requirements=[];omitted=0
    for lane,report in (("declared",declared),("static",static)):
        if report is None:continue
        _check(report,"consequence_sha256")
        if report["source_sha256"]!=source_sha256:raise ValueError("Consequence report belongs to another source")
        nodes={n["id"]:n for n in report["graph"]["nodes"]}
        scenarios={s["id"]:s for s in report["graph"]["scenarios"]}
        for r in report["requirements"]:
            cap=r["capability"]
            if cap not in OUTCOMES:raise ValueError("Unsupported capability")
            rid="fr:"+_digest([lane,r["target"],cap])[:28]
            item={"id":rid,"lane":lane,"target":r["target"],"owner":r["owner"],"capability":cap,"proposal":r["proposal"],
                  "acceptance_test":r["acceptance_test"],"status":r["status"],"scenario_count":len(r["scenarios"]),"case_ids":[]}
            for sid in r["scenarios"]:
                if len(cases)>=MAX_CASES:omitted+=1;continue
                scenario=scenarios[sid];root=nodes[scenario["node"]]
                # Even a graph-level unconditional path can belong to another
                # initiating scenario. Use its own trace, not aggregate status.
                result=next(x for x in report["scenarios"] if x["scenario"]["id"]==sid)
                local=next(x for x in result["requirements"] if x["target"]==r["target"] and x["capability"]==cap)
                confirmed_declared=lane=="declared" and report["source_kind"]=="DECLARED_WORKFLOW_ADAPTER" and local["has_unconditional_path"]
                domain=cap in DOMAIN_CAPS or any(any(word in d.lower() for word in ("actual scheduling","authorization contract","backend contract","domain contract")) for d in local["conditional_dependencies"])
                cid=_case_id(lane,r,sid)
                roles=["baseline","trigger",*OUTCOMES[cap],"positive_control"]
                owner=r["owner"]
                selector=owner.removeprefix("DOM ") if owner.startswith("DOM #") and re.fullmatch(r"#[A-Za-z_][A-Za-z0-9_-]{0,119}",owner.removeprefix("DOM ")) else None
                cases.append({"id":cid,"requirement_id":rid,"lane":lane,"scenario_id":sid,"root":root["label"],"scenario":scenario["description"],
                              "target":r["target"],"owner":r["owner"],"capability":cap,"roles":roles,
                              "observation_intents":{role:ROLE_INTENT[role] for role in roles},
                              "binding_hints":{"target_selector_candidate":selector,"root_evidence":root["evidence"],"target_evidence":nodes[r["target"]]["evidence"],"expected_values":"Host must bind against source/domain policy before execution; selector uniqueness and visibility require measurement."},
                              "applicability":"DECLARED_REQUIRED" if confirmed_declared else "NEEDS_CONFIRMATION",
                              "domain_contract_required":domain,"conditional_dependencies":local["conditional_dependencies"],
                              "graph_sha256":report["graph_sha256"]})
                item["case_ids"].append(cid)
            requirements.append(item)
    return _seal({"schema":SCHEMA+".plan","source_sha256":source_sha256,"cases":cases,"requirements":requirements,"omitted_cases":omitted,
                  "boundary":"A case is an obligation to investigate, not a defect. A bounded test confirms only the exact source, scope, and initiating scenario."},"plan_sha256")

def bind_case(html,plan,case_id,*,checks,applicability=None):
    """Seal host-authored expected outcomes before executing observations.

    Applicability is a source-anchored interpretation, not authenticated
    authority. This adapter deliberately cannot settle actual domain policy.
    """
    _check(plan,"plan_sha256")
    if plan["source_sha256"]!=_sha(html):raise ValueError("Verification plan belongs to another source")
    case=next((c for c in plan["cases"] if c["id"]==case_id),None)
    if case is None:raise ValueError("Unknown case")
    if applicability is not None:
        if not isinstance(applicability,dict) or set(applicability)!={"decision","reason","anchors"} or applicability["decision"] not in ("APPLICABLE_TO_MOCK","NOT_APPLICABLE_TO_MOCK","DOMAIN_UNRESOLVED") or not _text(applicability["reason"]):raise ValueError("Invalid applicability interpretation")
        _anchors(html,applicability["anchors"])
        if case["applicability"]=="DECLARED_REQUIRED" and applicability["decision"]=="NOT_APPLICABLE_TO_MOCK":raise ValueError("Cannot override a declared requirement")
    if not isinstance(checks,dict) or set(checks)!=set(case["roles"]):raise ValueError("All capability-specific observation roles required")
    for role,check in checks.items():
        if not isinstance(check,dict) or set(check)!={"operator","expected","measurement"} or check["operator"] not in ("eq","ne","contains","one_of") or not _text(check["measurement"]):raise ValueError("Invalid observation contract")
        _bounded(check["expected"])
        if check["operator"]=="contains" and not _text(check["expected"]):raise ValueError("Contains requires nonempty text")
        if check["operator"]=="one_of" and (not isinstance(check["expected"],list) or not check["expected"]):raise ValueError("one_of requires alternatives")
    return _seal({"schema":SCHEMA+".contract","source_sha256":plan["source_sha256"],"plan_sha256":plan["plan_sha256"],"case_id":case_id,
                  "scope":SCOPE,"applicability":applicability,"checks":checks},"contract_sha256")

def record_trial(contract,*,execution_level,execution_id,observations):
    """Record raw observed values with separate witness and precondition data.

    The caller/adapter is responsible for faithful provenance. A checksum is
    an integrity binding, not a signature or authentication of execution.
    """
    _check(contract,"contract_sha256")
    if execution_level not in LEVELS or not _text(execution_id,200):raise ValueError("Invalid execution provenance")
    if not isinstance(observations,dict) or set(observations)-set(contract["checks"]):raise ValueError("Unexpected observation roles")
    for role,o in observations.items():
        if not isinstance(o,dict) or set(o)!={"value","evidence"} or not isinstance(o["evidence"],dict) or not o["evidence"]:raise ValueError("Raw observation and witness required")
        _bounded(o)
    return _seal({"schema":SCHEMA+".trial","contract_sha256":contract["contract_sha256"],"source_sha256":contract["source_sha256"],"case_id":contract["case_id"],
                  "execution_level":execution_level,"execution_id":execution_id,"observations":observations},"trial_sha256")

def _matches(check,value):
    expected=check["expected"];op=check["operator"]
    if op=="eq":return _canonical(value)==_canonical(expected)
    if op=="ne":return _canonical(value)!=_canonical(expected)
    if op=="contains":return isinstance(value,str) and expected in value
    if op=="one_of":return any(_canonical(value)==_canonical(v) for v in expected)
    raise ValueError("Unknown comparison")

def verify_functional_gaps(plan,contracts=(),trials=()):
    """Classify observed behavior without inferring unobserved absence."""
    _check(plan,"plan_sha256")
    if len(contracts)>MAX_CASES or len(trials)>MAX_TRIALS:raise ValueError("Verification budget exceeded")
    cases={c["id"]:c for c in plan["cases"]};bindings={};by_trials=defaultdict(list);execution_keys=set()
    for contract in contracts:
        _check(contract,"contract_sha256");cid=contract["case_id"]
        if cid not in cases or cid in bindings or contract["plan_sha256"]!=plan["plan_sha256"] or contract["source_sha256"]!=plan["source_sha256"]:raise ValueError("Foreign or duplicate contract")
        if contract["scope"]!=SCOPE or set(contract["checks"])!=set(cases[cid]["roles"]):raise ValueError("Contract scope/roles mismatch")
        bindings[cid]=contract
    for t in trials:
        _check(t,"trial_sha256");cid=t["case_id"];b=bindings.get(cid)
        k=(cid,t["execution_id"])
        if not b or t["contract_sha256"]!=b["contract_sha256"] or t["source_sha256"]!=plan["source_sha256"] or k in execution_keys:raise ValueError("Foreign or duplicate trial")
        if t["execution_level"] not in LEVELS or set(t["observations"])-set(b["checks"]):raise ValueError("Invalid trial")
        execution_keys.add(k);by_trials[cid].append(t)
    results=[]
    for cid,c in cases.items():
        b=bindings.get(cid);a=(b or {}).get("applicability") or {};decision=a.get("decision")
        applicable=c["applicability"]=="DECLARED_REQUIRED" or decision=="APPLICABLE_TO_MOCK"
        measurements=[]
        for t in by_trials[cid]:
            outcomes={r:None if r not in t["observations"] else _matches(b["checks"][r],t["observations"][r]["value"]) for r in c["roles"]}
            controls=all(outcomes[r] is True for r in ("baseline","trigger","positive_control"))
            observed=[outcomes[r] for r in OUTCOMES[c["capability"]]]
            if not controls:state="PRECONDITION_UNESTABLISHED"
            elif any(x is False for x in observed):state="COUNTEREXAMPLE"
            elif all(x is True for x in observed):state="ALL_CHECKS_MET"
            else:state="INCOMPLETE_OBSERVATION"
            measurements.append({"execution_id":t["execution_id"],"level":t["execution_level"],"comparison":outcomes,"result":state,"trial_sha256":t["trial_sha256"]})
        live=[m for m in measurements if m["level"]=="LOCAL_BROWSER_UI"]
        simulation=[m for m in measurements if m["level"]=="SIMULATED_EVENT"]
        live_evidence={m["result"] for m in live};sim_evidence={m["result"] for m in simulation}
        if c["domain_contract_required"] or decision=="DOMAIN_UNRESOLVED":status="DOMAIN_UNDETERMINED"
        elif decision=="NOT_APPLICABLE_TO_MOCK":status="NOT_APPLICABLE_TO_MOCK"
        elif not applicable:status="APPLICABILITY_UNRESOLVED"
        elif {"COUNTEREXAMPLE","ALL_CHECKS_MET"}<=live_evidence:status="CONFLICTING_OBSERVATIONS"
        elif "COUNTEREXAMPLE" in live_evidence:status="OBSERVED_FUNCTIONAL_GAP"
        elif "ALL_CHECKS_MET" in live_evidence:status="VERIFIED_SCENARIO"
        elif {"COUNTEREXAMPLE","ALL_CHECKS_MET"}<=sim_evidence:status="SIMULATED_CONFLICT"
        elif "COUNTEREXAMPLE" in sim_evidence:status="SIMULATED_GAP_CANDIDATE"
        elif "ALL_CHECKS_MET" in sim_evidence:status="SIMULATED_SCENARIO_OK"
        elif measurements:status="INSUFFICIENT_OBSERVATION"
        else:status="UNOBSERVED"
        results.append({**c,"status":status,"observations":measurements,"contract_sha256":b["contract_sha256"] if b else None,"applicability_interpretation":a or None})
    by_case={r["id"]:r for r in results};summary=[];repairs=[]
    for req in plan["requirements"]:
        rows=[by_case[cid] for cid in req["case_ids"]];statuses=Counter(r["status"] for r in rows)
        unresolved=req["scenario_count"]-len(rows)
        if statuses["OBSERVED_FUNCTIONAL_GAP"]:status="OBSERVED_FUNCTIONAL_GAP"
        elif statuses["CONFLICTING_OBSERVATIONS"]:status="CONFLICTING_OBSERVATIONS"
        elif rows and not unresolved and all(r["status"]=="VERIFIED_SCENARIO" for r in rows):status="VERIFIED_TESTED_SCENARIOS"
        elif rows and not unresolved and all(r["status"]=="NOT_APPLICABLE_TO_MOCK" for r in rows):status="NOT_APPLICABLE_TO_MOCK"
        elif statuses["VERIFIED_SCENARIO"]:status="PARTIALLY_VERIFIED"
        elif statuses["SIMULATED_GAP_CANDIDATE"]:status="SIMULATED_GAP_CANDIDATE"
        elif statuses["SIMULATED_SCENARIO_OK"]:status="SIMULATED_EVIDENCE_ONLY"
        elif statuses["DOMAIN_UNDETERMINED"]:status="DOMAIN_UNDETERMINED"
        else:status="NOT_VERIFIED"
        summary.append({**req,"status":status,"case_counts":dict(statuses),"omitted_cases":unresolved})
        for row in rows:
            if row["status"]=="OBSERVED_FUNCTIONAL_GAP":
                repairs.append({"requirement_id":req["id"],"case_id":row["id"],"owner":req["owner"],"capability":req["capability"],"proposal":req["proposal"],"acceptance_test":req["acceptance_test"],
                                "failed_roles":sorted({k for m in row["observations"] if m["level"]=="LOCAL_BROWSER_UI" and m["result"]=="COUNTEREXAMPLE" for k,v in m["comparison"].items() if v is False}),
                                "instruction":"Inspect the failing path; implement the minimal repair, preserve passing behavior, and rerun the exact test against the new source. This is observed missing/incorrect behavior, not proof that no implementation exists."})
    return _seal({"schema":SCHEMA+".report","source_sha256":plan["source_sha256"],"plan_sha256":plan["plan_sha256"],"cases":results,"requirements":summary,
                  "case_counts":dict(Counter(r["status"] for r in results)),"requirement_counts":dict(Counter(r["status"] for r in summary)),
                  "repair_candidates":repairs,"omitted_cases":plan["omitted_cases"],"release_gate":"INCOMPLETE_PRODUCT_VERIFICATION",
                  "boundary":"Evidence checks are conditional on the host's observation contract and provenance. Simulation is not UI verification. Domain contracts and full product coverage are not certified."},"verification_sha256")
