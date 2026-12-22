"""Source-bound invariant synthesis and independent relational verification.

FrontReviewer translates consequence capabilities or exact-span host semantic
intent into typed check obligations. Principia establishes the rule derivation;
this adapter evaluates bounded raw observations, not application implementation.
No learned examples, finance/hardware assumptions or automatic data fetching.
"""
from __future__ import annotations
from collections import Counter,defaultdict
from datetime import date
from decimal import Decimal,InvalidOperation
import re
from copy import deepcopy
from functools import lru_cache
from principia import audit,rule
from .functional_gap_verification import _check,_seal,_sha,_digest,_canonical,_bounded,_text,_anchors,LEVELS

SCHEMA="frontreviewer.functional-invariant/0.1"
MAX_CASES=2048
MAX_TRIALS=4096
MAX_RECORDS=2048
# Explicit adapters to a closed set of general predicates. None encodes a
# particular app, ticker, scheduling policy, currency or price convention.
CATALOG={
 "identity_partition":("Active results must belong to the selected identity; a stale result must be explicitly non-current.",
    ("before_scope","after_scope","after_view","restored_scope","restored_view")),
 "revision_freshness":("A dependent representation must carry the current revision or explicitly retain an older revision as stale.",
    ("before_revision","after_revision","after_projection","restored_revision","restored_projection")),
 "state_isolation":("A change to independent or draft state must not alter the protected committed state.",
    ("before_trigger","after_trigger","before_protected","after_protected","restored_trigger","restored_protected")),
 "invalid_commit_preservation":("A refused operation under an independently established invalid prerequisite must not publish state.",
    ("before_published","attempted_invalid","invalid_draft","after_invalid_published","valid_draft","after_valid_published")),
 "historical_immutability":("Prior results retain identity, provenance and values when upstream state changes; new results may be added.",
    ("before_revision","after_revision","before_records","after_records","restored_revision","restored_records")),
 "prerequisite_explanation":("An invalid prerequisite must expose its independently specified reason and recovery route.",
    ("before_valid","after_valid","after_feedback","restored_valid","restored_feedback")),
 "projection_consistency":("A projection reflects the new revision (or is explicitly stale) without overwriting independent authoritative data.",
    ("before_revision","after_revision","after_projection","before_protected","after_protected","restored_revision","restored_projection","restored_protected")),
 "first_qualifying_event":("Within an explicitly complete observation window, return the earliest eligible event satisfying the declared predicate in the same identity and unit.",
    ("origin","events","coverage","selected_origin_id","observed_result")),
 "collection_completeness":("Each eligible source record appears once in the scoped result collection; no omission, duplicate, or foreign record.",
    ("input_scope","selected_scope","expected_ids","observed_ids")),
 "aggregate_allocation":("Validate an allocation using the actual scoped accounting policy.",()),
 "independent_authority":("Enforce authorization independently of the displayed control.",()),
}
CAP_RULES={
 "reconcile_identity":("identity_partition","state_isolation"),
 "recompute_or_mark_stale":("revision_freshness",),
 "revalidate_prerequisite":("invalid_commit_preservation",),
 "explain_prerequisite":("prerequisite_explanation",),
 "bind_result_revision":("historical_immutability",),
 "refresh_or_label_projection":("projection_consistency",),
 "revalidate_shared_allocation":("aggregate_allocation",),
 "recheck_authority":("independent_authority",),
}
# Typed intent is interpreted by a host against an exact source span, not
# keyword-classified or an arbitrary executable expression.
INTENTS={
 "partitioned_identity":("identity_partition",),
 "dependent_revision":("revision_freshness",),
 "draft_or_independent_state":("state_isolation",),
 "invalid_operation":("invalid_commit_preservation",),
 "immutable_history":("historical_immutability",),
 "actionable_prerequisite":("prerequisite_explanation",),
 "non_authoritative_projection":("projection_consistency",),
 "ordered_predicate_history":("first_qualifying_event",),
 "complete_scoped_collection":("collection_completeness",),
 "allocation_policy":("aggregate_allocation",),
 "authorization_policy":("independent_authority",),
}
RULES=tuple(rule(f"FI.{k}.{v}.{inv}",[(k,v)],("requires:invariant:"+inv,"required"),CATALOG[inv][0])
            for k,m in (("capability",CAP_RULES),("intent",INTENTS)) for v,invs in m.items() for inv in invs)
DOMAIN_ONLY={"aggregate_allocation","independent_authority"}
TOKEN=re.compile(r"^[A-Za-z0-9_.:-]{1,140}$")
DAY=re.compile(r"^\d{4}-\d{2}-\d{2}$")
DEC=re.compile(r"^-?\d{1,15}(?:\.\d{1,9})?$")

class Unresolved(ValueError):pass
def _need(c,why):
    if not c:raise Unresolved(why)
def _same(a,b):return _canonical(a)==_canonical(b)
def _token(v):return isinstance(v,str) and bool(TOKEN.fullmatch(v))
def _present(v):return v is not None and (not isinstance(v,str) or bool(v.strip()))
def _scalar_token(v):return _token(v)
def _date(v):
    _need(isinstance(v,str) and bool(DAY.fullmatch(v)),"Require an explicit ISO calendar date")
    try:return date.fromisoformat(v)
    except ValueError:raise Unresolved("Invalid calendar date")
def _num(v):
    # Decimal strings or exact JSON integers; never guess float precision,
    # currency conversion, price adjustment, date or unit semantics.
    _need(type(v) is int or isinstance(v,str) and DEC.fullmatch(v),"Require exact decimal string or integer")
    try:x=Decimal(v)
    except InvalidOperation:raise Unresolved("Invalid numeric observation")
    _need(x.is_finite() and abs(x)<=Decimal("999999999999999"),"Numeric observation out of bound")
    return x

@lru_cache(maxsize=64)
def _derived(k,v):
    q=audit([("case",k,v)],[],RULES,rule_order="declared")["requirements"]
    return tuple((r["property"].removeprefix("invariant:"),r["proof"]) for r in q if r["property"].startswith("invariant:"))

def invariant_templates_from_consequences(report):
    """Pre-generation obligations, not verification or a domain contract."""
    _check(report,"consequence_sha256")
    out=[]
    for r in report["requirements"]:
        for kind,proof in _derived("capability",r["capability"]):
            out.append({"owner":r["owner"],"capability":r["capability"],"kind":kind,"statement":CATALOG[kind][0],
                        "observation_roles":list(CATALOG[kind][1]),"proof":deepcopy(proof),
                        "domain_contract_required":kind in DOMAIN_ONLY,"conditional_dependencies":r["conditional_dependencies"],
                        "status":"PROVISIONAL_INVARIANT"})
    return out

def make_invariant_plan(html,verification_plan,*,semantic_obligations=()):
    """Generate per-scenario invariant hypotheses with explicit proof and scope."""
    _check(verification_plan,"plan_sha256");h=_sha(html)
    if verification_plan["source_sha256"]!=h:raise ValueError("Foreign verification plan")
    if len(semantic_obligations)>256:raise ValueError("Semantic-obligation budget")
    cases=[];omitted=0;seen=set()
    def add(basis,k,v,owner,scope,source_case,domain,evidence,applicability):
        nonlocal omitted
        for kind,proof in _derived(k,v):
            if len(cases)>=MAX_CASES:omitted+=1;continue
            cid="fi:"+_digest([basis,scope,source_case,kind])[:28]
            if cid in seen:raise ValueError("Duplicate invariant scope")
            seen.add(cid)
            cases.append({"id":cid,"kind":kind,"basis":basis,"scope":scope,"owner":owner,"source_case":source_case,
                          "derivation":deepcopy(proof),"statement":CATALOG[kind][0],"roles":list(CATALOG[kind][1]),
                          "domain_contract_required":domain or kind in DOMAIN_ONLY,"applicability":applicability,"evidence":evidence})
    for c in verification_plan["cases"]:
        add("CONSEQUENCE_CAPABILITY","capability",c["capability"],c["owner"],c["id"],c["id"],c["domain_contract_required"],c["binding_hints"],c["applicability"])
    ids=set()
    for s in semantic_obligations:
        if not isinstance(s,dict) or set(s)!={"id","scope","intent","owner","reason","anchors","domain_contract_required"} or not _token(s["id"]) or s["id"] in ids or not _token(s["scope"]) or s["intent"] not in INTENTS or not _text(s["owner"]) or not _text(s["reason"]) or type(s["domain_contract_required"]) is not bool:raise ValueError("Invalid semantic invariant obligation")
        _anchors(html,s["anchors"]);ids.add(s["id"])
        add("HOST_SOURCE_INTERPRETATION","intent",s["intent"],s["owner"],s["scope"],s["id"],s["domain_contract_required"],{"reason":s["reason"],"anchors":s["anchors"]},"NEEDS_CONFIRMATION")
    return _seal({"schema":SCHEMA+".plan","source_sha256":h,"verification_plan_sha256":verification_plan["plan_sha256"],"cases":cases,"omitted_cases":omitted,
                  "boundary":"Principia-derived invariant templates are hypotheses; explicit source interpretation and independent measured facts are needed."},"invariant_plan_sha256")

def _policy(kind,p,decision="APPLICABLE_TO_MOCK"):
    if not isinstance(p,dict):raise ValueError("Explicit policy object required")
    if decision!="APPLICABLE_TO_MOCK" and not p:return p
    if kind=="first_qualifying_event":
        if set(p)!={"comparison","start","end","cutoff","coverage_basis"} or p["comparison"] not in ("ge","le","eq") or p["start"]!="strictly_after_origin" or p["end"]!="inclusive_cutoff" or not _text(p["coverage_basis"]):raise ValueError("Require independent, explicit temporal comparison and coverage policy")
        try:_date(p["cutoff"])
        except Unresolved as e:raise ValueError(str(e))
    elif kind=="prerequisite_explanation":
        if set(p)!={"reason_code","resolution_id"} or not all(_token(x) for x in p.values()):raise ValueError("Require independently specified reason and resolution")
    elif p:raise ValueError("Unexpected policy fields")
    return p

def bind_invariant(html,plan,case_id,*,applicability,policy):
    _check(plan,"invariant_plan_sha256")
    if plan["source_sha256"]!=_sha(html):raise ValueError("Foreign invariant plan")
    c=next((x for x in plan["cases"] if x["id"]==case_id),None)
    if c is None:raise ValueError("Unknown invariant case")
    if not isinstance(applicability,dict) or set(applicability)!={"decision","reason","anchors"} or applicability["decision"] not in ("APPLICABLE_TO_MOCK","DOMAIN_UNRESOLVED","NOT_APPLICABLE_TO_MOCK") or not _text(applicability["reason"]):raise ValueError("Explicit source interpretation required")
    _anchors(html,applicability["anchors"])
    if c["applicability"]=="DECLARED_REQUIRED" and applicability["decision"]=="NOT_APPLICABLE_TO_MOCK":raise ValueError("Cannot override declared obligation")
    return _seal({"schema":SCHEMA+".contract","source_sha256":plan["source_sha256"],"invariant_plan_sha256":plan["invariant_plan_sha256"],"case_id":case_id,"kind":c["kind"],
                  "roles":c["roles"],"applicability":applicability,"policy":_policy(c["kind"],policy,applicability["decision"])},"invariant_contract_sha256")

def record_invariant_trial(contract,*,level,execution_id,observations):
    _check(contract,"invariant_contract_sha256")
    if level not in LEVELS or not _text(execution_id,180) or not isinstance(observations,dict) or set(observations)-set(contract["roles"]):raise ValueError("Invalid trial")
    for r,v in observations.items():
        if not isinstance(v,dict) or set(v)!={"value","evidence"} or not isinstance(v["evidence"],dict) or not v["evidence"]:raise ValueError("Raw observation with witness required")
        _bounded(v,256000)
    return _seal({"schema":SCHEMA+".trial","contract_sha256":contract["invariant_contract_sha256"],"source_sha256":contract["source_sha256"],"case_id":contract["case_id"],"level":level,
                  "execution_id":execution_id,"observations":observations},"invariant_trial_sha256")

def _active_view(v,scope,*,allow_stale):
    _need(isinstance(v,dict) and set(v)=={"scope","state","rows"} and v["state"] in ("current","empty","stale") and isinstance(v["rows"],list) and len(v["rows"])<=MAX_RECORDS,"Malformed view observation")
    _need(all(isinstance(x,dict) and _token(x.get("scope")) for x in v["rows"]),"Row identity is unobserved")
    if v["state"]=="stale":return allow_stale and _token(v["scope"])
    if v["state"]=="empty":return v["scope"]==scope and not v["rows"]
    return v["scope"]==scope and all(r["scope"]==scope for r in v["rows"])

def _projection(v,revision,*,allow_stale):
    _need(isinstance(v,dict) and set(v)=={"state","revision"} and v["state"] in ("current","stale") and _token(v["revision"]),"Projection revision or readiness not observed")
    return v["revision"]==revision if v["state"]=="current" else allow_stale and v["revision"]!=revision

def _records(v):
    _need(isinstance(v,list) and len(v)<=MAX_RECORDS and all(isinstance(x,dict) and _token(x.get("id")) and _token(x.get("revision")) for x in v),"Historical receipt missing record/revision identity")
    ids=[x["id"] for x in v];_need(len(ids)==len(set(ids)),"Duplicate historical record identity")
    return {x["id"]:x for x in v}
def _preserved(before,after):return all(k in after and _same(v,after[k]) for k,v in before.items())

def _earliest(v,p):
    o=v["origin"];events=v["events"];cov=v["coverage"]
    _need(isinstance(o,dict) and set(o)=={"id","scope","unit","date","value"} and all(_token(o[k]) for k in ("id","scope","unit")),"Invalid or missing origin identity/unit")
    _need(v["selected_origin_id"]==o["id"],"Requested origin was not observed")
    start=_date(o["date"]);threshold=_num(o["value"])
    _need(isinstance(cov,dict) and set(cov)=={"scope","unit","start","end","complete"} and cov["scope"]==o["scope"] and cov["unit"]==o["unit"] and cov["complete"] is True,"Incomplete or incompatible independent observation coverage")
    cstart,cend=_date(cov["start"]),_date(cov["end"]);cutoff=_date(p["cutoff"])
    _need(cstart<=start<cutoff<=cend,"Coverage does not include full requested subsequent window")
    _need(isinstance(events,list) and len(events)<=MAX_RECORDS,"Invalid or excessive events")
    eligible=[];seen=set();dates=set()
    for e in events:
        _need(isinstance(e,dict) and set(e)=={"id","scope","unit","date","value"} and all(_token(e[k]) for k in ("id","scope","unit")),"Malformed event identity/unit")
        if e["scope"]!=o["scope"]:continue
        _need(e["unit"]==o["unit"],"A relevant observation uses a different unit")
        day=_date(e["date"]);num=_num(e["value"])
        if not start<day<=cutoff:continue
        _need(e["id"] not in seen and day not in dates,"Ambiguous duplicate event/date in selected daily series")
        seen.add(e["id"]);dates.add(day)
        if (p["comparison"]=="ge" and num>=threshold) or (p["comparison"]=="le" and num<=threshold) or (p["comparison"]=="eq" and num==threshold):eligible.append((day,e))
    if eligible:
        _,e=min(eligible,key=lambda x:x[0]);return {"status":"matched","origin_id":o["id"],"event_id":e["id"],"date":e["date"],"value":e["value"],"unit":o["unit"]}
    return {"status":"unmatched","origin_id":o["id"],"event_id":None,"date":None,"value":None,"unit":o["unit"]}

def _evaluate(kind,v,p):
    def result(checks,expected=None):return {"checks":checks,"expected":expected,"result":"ALL_CHECKS_MET" if all(checks.values()) else "COUNTEREXAMPLE"}
    if kind=="identity_partition":
        b,a,r=v["before_scope"],v["after_scope"],v["restored_scope"]
        _need(all(_token(x) for x in (b,a,r)) and b!=a and r==b,"Identity change or restoration not established")
        _need(_active_view(v["restored_view"],r,allow_stale=False),"Positive control view did not restore")
        return result({"active_partition_consistency":_active_view(v["after_view"],a,allow_stale=True)})
    if kind in ("revision_freshness","projection_consistency"):
        b,a,r=v["before_revision"],v["after_revision"],v["restored_revision"]
        _need(all(_token(x) for x in (b,a,r)) and b!=a,"Revision change not established")
        _need(_projection(v["restored_projection"],r,allow_stale=False),"Positive control projection not current")
        checks={"revision_current_or_explicitly_stale":_projection(v["after_projection"],a,allow_stale=True)}
        if kind=="projection_consistency":
            _need(_present(v["before_protected"]),"Protected state baseline not established")
            checks["authoritative_state_preserved"]=_same(v["before_protected"],v["after_protected"])
            checks["authoritative_state_preserved_on_restore"]=_same(v["before_protected"],v["restored_protected"])
        return result(checks)
    if kind=="state_isolation":
        _need(_present(v["before_protected"]) and _present(v["before_trigger"]) and _present(v["after_trigger"]) and not _same(v["before_trigger"],v["after_trigger"]) and _same(v["before_trigger"],v["restored_trigger"])  ,"Independent change/recovery control not established")
        return result({"protected_state_preserved":_same(v["before_protected"],v["after_protected"]),"protected_state_preserved_on_restore":_same(v["before_protected"],v["restored_protected"])})
    if kind=="invalid_commit_preservation":
        a=v["attempted_invalid"]
        _need(isinstance(a,dict) and set(a)=={"attempted","valid"} and a["attempted"] is True and a["valid"] is False and _present(v["before_published"]) and _present(v["invalid_draft"]) and not _same(v["invalid_draft"],v["before_published"]),"Invalid consequential operation not independently established")
        _need(_present(v["valid_draft"]) and not _same(v["valid_draft"],v["before_published"]) and _same(v["valid_draft"],v["after_valid_published"]),"Valid operation positive control not established")
        return result({"invalid_publish_preserved":_same(v["before_published"],v["after_invalid_published"])})
    if kind=="historical_immutability":
        _need(_token(v["before_revision"]) and _token(v["after_revision"]) and v["before_revision"]!=v["after_revision"],"Revision change not established")
        b=_records(v["before_records"]);a=_records(v["after_records"]);r=_records(v["restored_records"])
        _need(bool(b) and v["restored_revision"]==v["before_revision"],"Original history or restoration control missing")
        return result({"historical_records_preserved":_preserved(b,a),"history_preserved_on_restore":_preserved(b,r)})
    if kind=="prerequisite_explanation":
        _need(v["before_valid"] is True and v["after_valid"] is False and v["restored_valid"] is True,"Independent prerequisite transition not established")
        f=v["after_feedback"];r=v["restored_feedback"]
        _need(isinstance(f,dict) and isinstance(r,dict) and set(f)==set(r)=={"state","reason_code","resolution_id"} and r["state"]=="ready","Feedback/restoration not observed")
        return result({"invalid_state_explained":f["state"]=="blocked" and f["reason_code"]==p["reason_code"],"actionable_route":f["resolution_id"]==p["resolution_id"]})
    if kind=="collection_completeness":
        a,b=v["expected_ids"],v["observed_ids"]
        _need(_token(v["input_scope"]) and v["input_scope"]==v["selected_scope"],"Selected input scope not established")
        _need(isinstance(a,list) and len(a)<=MAX_RECORDS and all(_token(x) for x in a) and len(a)==len(set(a)),"Independent record census unavailable")
        _need(isinstance(b,list) and len(b)<=MAX_RECORDS and all(_token(x) for x in b),"Observed record census unavailable")
        return result({"no_missing_or_foreign_records":set(a)==set(b),"unique_results":len(b)==len(set(b))})
    if kind=="first_qualifying_event":
        expected=_earliest(v,p);o=v["observed_result"]
        _need(isinstance(o,dict) and set(o)==set(expected),"Result fields are not independently observed")
        # Numeric formatting, e.g. 110 vs 110.00, is not a mismatch.
        same_value=(o["value"] is None and expected["value"] is None)
        if o["value"] is not None and expected["value"] is not None:same_value=_num(o["value"])==_num(expected["value"])
        return result({"origin_identity":o["origin_id"]==expected["origin_id"],"match_status":o["status"]==expected["status"],"first_event_identity":o["event_id"]==expected["event_id"],"event_date":o["date"]==expected["date"],"event_value":same_value,"unit":o["unit"]==expected["unit"]},expected)
    raise Unresolved("Actual domain contract unavailable")

def evaluate_invariants(plan,contracts=(),trials=()):
    _check(plan,"invariant_plan_sha256")
    if len(contracts)>MAX_CASES or len(trials)>MAX_TRIALS:raise ValueError("Invariant execution budget")
    cases={c["id"]:c for c in plan["cases"]};bound={};by=defaultdict(list);keys=set()
    for b in contracts:
        _check(b,"invariant_contract_sha256");cid=b["case_id"]
        if cid not in cases or cid in bound or b["source_sha256"]!=plan["source_sha256"] or b["invariant_plan_sha256"]!=plan["invariant_plan_sha256"] or b["kind"]!=cases[cid]["kind"] or b["roles"]!=cases[cid]["roles"]:raise ValueError("Foreign or duplicate invariant contract")
        _policy(b["kind"],b["policy"],b["applicability"]["decision"]);bound[cid]=b
    for t in trials:
        _check(t,"invariant_trial_sha256");cid=t["case_id"];b=bound.get(cid);key=(cid,t["execution_id"])
        if not b or key in keys or t["contract_sha256"]!=b["invariant_contract_sha256"] or t["source_sha256"]!=plan["source_sha256"] or t["level"] not in LEVELS or set(t["observations"])-set(b["roles"]):raise ValueError("Foreign, duplicate or invalid invariant trial")
        keys.add(key);by[cid].append(t)
    rows=[];repairs=[]
    for c in plan["cases"]:
        b=bound.get(c["id"]);decision=b["applicability"]["decision"] if b else None;tests=[]
        for t in by[c["id"]]:
            try:
                _need(decision=="APPLICABLE_TO_MOCK" and not c["domain_contract_required"],"Actual applicability or domain contract unresolved")
                _need(set(t["observations"])==set(c["roles"]),"Missing required observation")
                res=_evaluate(c["kind"],{r:x["value"] for r,x in t["observations"].items()},b["policy"])
            except Unresolved as e:res={"result":"INSUFFICIENT_OBSERVATION","reason":str(e),"checks":{},"expected":None}
            # Different independent stimulus/fixture inputs are not conflicting
            # observations of the same condition. A counterexample in any
            # independently established input is sufficient within this scope.
            values={r:x["value"] for r,x in t["observations"].items()}
            input_roles={
                "identity_partition":("before_scope","after_scope","restored_scope"),
                "revision_freshness":("before_revision","after_revision","restored_revision"),
                "state_isolation":("before_trigger","after_trigger","before_protected","restored_trigger"),
                "invalid_commit_preservation":("before_published","invalid_draft","attempted_invalid","valid_draft"),
                "historical_immutability":("before_revision","after_revision","before_records","restored_revision"),
                "prerequisite_explanation":("before_valid","after_valid","restored_valid"),
                "projection_consistency":("before_revision","after_revision","before_protected","restored_revision"),
                "first_qualifying_event":("origin","events","coverage","selected_origin_id"),
                "collection_completeness":("input_scope","selected_scope","expected_ids"),
            }.get(c["kind"],())
            condition_key=_digest([b["policy"],{r:values.get(r) for r in input_roles}])
            tests.append({**res,"condition_key":condition_key,"level":t["level"],"execution_id":t["execution_id"],"trial_sha256":t["invariant_trial_sha256"]})
        def evidence(level):
            by_key=defaultdict(set)
            for t in tests:
                if t["level"]==level:by_key[t["condition_key"]].add(t["result"])
            all_results=set().union(*by_key.values()) if by_key else set()
            conflict=any({"COUNTEREXAMPLE","ALL_CHECKS_MET"}<=rs for rs in by_key.values())
            return all_results,conflict
        live,live_conflict=evidence("LOCAL_BROWSER_UI")
        sim,sim_conflict=evidence("SIMULATED_EVENT")
        if c["domain_contract_required"] or decision=="DOMAIN_UNRESOLVED":status="DOMAIN_UNDETERMINED"
        elif decision=="NOT_APPLICABLE_TO_MOCK":status="NOT_APPLICABLE_TO_MOCK"
        elif not b or decision!="APPLICABLE_TO_MOCK":status="APPLICABILITY_UNRESOLVED"
        elif live_conflict:status="CONFLICTING_OBSERVATIONS"
        elif "COUNTEREXAMPLE" in live:status="OBSERVED_INVARIANT_VIOLATION"
        elif "ALL_CHECKS_MET" in live:status="VERIFIED_INVARIANT_SCENARIO"
        elif sim_conflict:status="SIMULATED_CONFLICT"
        elif "COUNTEREXAMPLE" in sim:status="SIMULATED_VIOLATION_CANDIDATE"
        elif "ALL_CHECKS_MET" in sim:status="SIMULATED_INVARIANT_OK"
        elif tests:status="INSUFFICIENT_OBSERVATION"
        else:status="UNOBSERVED"
        row={**c,"status":status,"trials":tests,"contract_sha256":b["invariant_contract_sha256"] if b else None}
        rows.append(row)
        if status=="OBSERVED_INVARIANT_VIOLATION":
            repairs.append({"case_id":c["id"],"owner":c["owner"],"invariant":c["kind"],"statement":c["statement"],"failed_checks":sorted({k for t in tests if t["level"]=="LOCAL_BROWSER_UI" and t["result"]=="COUNTEREXAMPLE" for k,v in t["checks"].items() if v is False}),"instruction":"Fix only the observed violation; preserve independent state and rerun against a new source-bound plan."})
    return _seal({"schema":SCHEMA+".report","source_sha256":plan["source_sha256"],"invariant_plan_sha256":plan["invariant_plan_sha256"],"verification_plan_sha256":plan["verification_plan_sha256"],"cases":rows,
                  "counts":dict(Counter(c["status"] for c in rows)),"repair_candidates":repairs,"omitted_cases":plan["omitted_cases"],"release_gate":"INCOMPLETE_PRODUCT_VERIFICATION",
                  "boundary":"Independent relational oracle on supplied witnesses; caller provenance is not authenticated. Simulated or missing evidence is never a confirmed UI defect, domain or product certification."},"invariant_report_sha256")
