import copy
import unittest
from frontreviewer.functional_invariant_engine import make_invariant_plan,bind_invariant,record_invariant_trial,evaluate_invariants
from frontreviewer.functional_gap_verification import make_verification_plan
from frontreviewer.html_review import review_html
from frontreviewer.specification_completion import generation_handoff,build_specification_prompt
from frontreviewer.dependency_discovery import discover_dependencies
from hashlib import sha256

H="<p>Example contract: first event, independent records, scoped changes.</p>"
ANCHOR={"start":0,"end":len(H),"quote":H}
def obligation(intent):
    return {"id":"case","scope":"test","owner":"Example","intent":intent,"reason":"Fixture declares a relation","anchors":[ANCHOR],"domain_contract_required":False}
def make(intent,policy=None,decision="APPLICABLE_TO_MOCK"):
    p=make_invariant_plan(H,make_verification_plan(sha256(H.encode()).hexdigest()),semantic_obligations=[obligation(intent)])
    b=bind_invariant(H,p,p["cases"][0]["id"],applicability={"decision":decision,"reason":"Fixture interpretation","anchors":[ANCHOR]},policy=policy or {})
    return p,b
def trial(b,values,level="SIMULATED_EVENT",id="t"):
    return record_invariant_trial(b,level=level,execution_id=id,observations={k:{"value":v,"evidence":{"fixture":k}} for k,v in values.items()})
def check(p,b,v,level="SIMULATED_EVENT"):
    r=evaluate_invariants(p,[b],[trial(b,v,level)]);return r["cases"][0],r
def policy(comp="ge",cutoff="2025-01-05"):
    return {"comparison":comp,"start":"strictly_after_origin","end":"inclusive_cutoff","cutoff":cutoff,"coverage_basis":"Complete fictional observation fixture"}
def event(id,day,value,scope="a",unit="u"):
    return {"id":id,"scope":scope,"unit":unit,"date":day,"value":value}
def value():
    return {"origin":event("r","2025-01-02","10"),"events":[event("p3","2025-01-05","13"),event("p1","2025-01-03","11"),event("old","2025-01-02","10"),event("p2","2025-01-04","12"),event("foreign","2025-01-03","99","b")],"coverage":{"scope":"a","unit":"u","start":"2025-01-01","end":"2025-01-06","complete":True},"selected_origin_id":"r",
            "observed_result":{"status":"matched","origin_id":"r","event_id":"p1","date":"2025-01-03","value":"11.00","unit":"u"}}
def untouched():
    return {"before_trigger":"old","after_trigger":"new","before_protected":{"saved":1},"after_protected":{"saved":1},"restored_trigger":"old","restored_protected":{"saved":1}}
class InvariantTests(unittest.TestCase):
    def test_principia_proof(self):
        p,b=make("ordered_predicate_history",policy())
        self.assertEqual(p["cases"][0]["kind"],"first_qualifying_event")
        self.assertIn("FI.intent.",p["cases"][0]["derivation"]["rule"])
    def test_earliest_is_order_independent(self):
        p,b=make("ordered_predicate_history",policy());v=value()
        c,r=check(p,b,v);self.assertEqual(c["status"],"SIMULATED_INVARIANT_OK")
        v["events"].reverse();self.assertEqual(check(p,b,v)[0]["status"],"SIMULATED_INVARIANT_OK")
    def test_later_event_violation(self):
        p,b=make("ordered_predicate_history",policy());v=value();v["observed_result"].update(event_id="p2",date="2025-01-04",value="12")
        c,r=check(p,b,v);self.assertEqual(c["status"],"SIMULATED_VIOLATION_CANDIDATE");self.assertFalse(r["repair_candidates"])
    def test_same_day_excluded(self):
        p,b=make("ordered_predicate_history",policy());v=value();v["observed_result"].update(event_id="old",date="2025-01-02",value="10")
        self.assertEqual(check(p,b,v)[0]["status"],"SIMULATED_VIOLATION_CANDIDATE")
    def test_future_cutoff_excluded(self):
        p,b=make("ordered_predicate_history",policy(cutoff="2025-01-03"));v=value();v["observed_result"].update(event_id="p2",date="2025-01-04",value="12")
        self.assertEqual(check(p,b,v)[0]["status"],"SIMULATED_VIOLATION_CANDIDATE")
    def test_downward_and_no_match(self):
        p,b=make("ordered_predicate_history",policy("le"));v=value();v["observed_result"].update(status="unmatched",event_id=None,date=None,value=None)
        self.assertEqual(check(p,b,v)[0]["status"],"SIMULATED_INVARIANT_OK")
        v["events"][0]=event("low","2025-01-05","9");self.assertEqual(check(p,b,v)[0]["status"],"SIMULATED_VIOLATION_CANDIDATE")
    def test_unit_mismatch_abstains(self):
        p,b=make("ordered_predicate_history",policy());v=value();v["events"][0]["unit"]="other"
        self.assertEqual(check(p,b,v)[0]["status"],"INSUFFICIENT_OBSERVATION")
    def test_missing_coverage_abstains(self):
        p,b=make("ordered_predicate_history",policy());v=value();v["coverage"]["complete"]=False
        self.assertEqual(check(p,b,v)[0]["status"],"INSUFFICIENT_OBSERVATION")
    def test_short_coverage_abstains(self):
        p,b=make("ordered_predicate_history",policy());v=value();v["coverage"]["end"]="2025-01-03"
        self.assertEqual(check(p,b,v)[0]["status"],"INSUFFICIENT_OBSERVATION")
    def test_duplicate_dates_abstain(self):
        p,b=make("ordered_predicate_history",policy());v=value();v["events"].append(event("dupe","2025-01-03","9"))
        self.assertEqual(check(p,b,v)[0]["status"],"INSUFFICIENT_OBSERVATION")
    def test_wrong_requested_origin_abstains(self):
        p,b=make("ordered_predicate_history",policy());v=value();v["selected_origin_id"]="different"
        self.assertEqual(check(p,b,v)[0]["status"],"INSUFFICIENT_OBSERVATION")
    def test_same_condition_conflict(self):
        p,b=make("ordered_predicate_history",policy());v=value();w=copy.deepcopy(v);w["observed_result"]["event_id"]="p2"
        r=evaluate_invariants(p,[b],[trial(b,v,id="a"),trial(b,w,id="b")])
        self.assertEqual(r["cases"][0]["status"],"SIMULATED_CONFLICT")
    def test_different_inputs_can_have_counterexample(self):
        p,b=make("ordered_predicate_history",policy());v=value();w=copy.deepcopy(v);w["origin"]["value"]="12"
        r=evaluate_invariants(p,[b],[trial(b,v,id="a"),trial(b,w,id="b")])
        self.assertEqual(r["cases"][0]["status"],"SIMULATED_VIOLATION_CANDIDATE")
    def test_identity_partition(self):
        p,b=make("partitioned_identity")
        v={"before_scope":"a","after_scope":"b","after_view":{"scope":"b","state":"current","rows":[{"scope":"a"}]},"restored_scope":"a","restored_view":{"scope":"a","state":"current","rows":[{"scope":"a"}]}}
        self.assertEqual(check(p,b,v)[0]["status"],"SIMULATED_VIOLATION_CANDIDATE")
        v["after_view"]["rows"]=[{"scope":"b"}];self.assertEqual(check(p,b,v)[0]["status"],"SIMULATED_INVARIANT_OK")
    def test_revision_stale_ok_current_wrong(self):
        p,b=make("dependent_revision");v={"before_revision":"v1","after_revision":"v2","after_projection":{"state":"stale","revision":"v1"},"restored_revision":"v2","restored_projection":{"state":"current","revision":"v2"}}
        self.assertEqual(check(p,b,v)[0]["status"],"SIMULATED_INVARIANT_OK")
        v["after_projection"]["state"]="current";self.assertEqual(check(p,b,v)[0]["status"],"SIMULATED_VIOLATION_CANDIDATE")
    def test_protected_state_after_restore_detected(self):
        p,b=make("draft_or_independent_state");v=untouched()
        self.assertEqual(check(p,b,v)[0]["status"],"SIMULATED_INVARIANT_OK")
        v["after_protected"]={"saved":2};v["restored_protected"]={"saved":2}
        self.assertEqual(check(p,b,v)[0]["status"],"SIMULATED_VIOLATION_CANDIDATE")
    def test_invalid_commit_positive_control(self):
        p,b=make("invalid_operation");v={"before_published":"a","attempted_invalid":{"attempted":True,"valid":False},"invalid_draft":"bad","after_invalid_published":"bad","valid_draft":"good","after_valid_published":"good"}
        self.assertEqual(check(p,b,v)[0]["status"],"SIMULATED_VIOLATION_CANDIDATE")
        v["after_valid_published"]="a";self.assertEqual(check(p,b,v)[0]["status"],"INSUFFICIENT_OBSERVATION")
    def test_history_preserved(self):
        p,b=make("immutable_history");v={"before_revision":"a","after_revision":"b","before_records":[{"id":"r","revision":"a","value":1}],"after_records":[],"restored_revision":"a","restored_records":[]}
        self.assertEqual(check(p,b,v)[0]["status"],"SIMULATED_VIOLATION_CANDIDATE")
        v["after_records"]=v["restored_records"]=v["before_records"];self.assertEqual(check(p,b,v)[0]["status"],"SIMULATED_INVARIANT_OK")
    def test_reason_and_route(self):
        p,b=make("actionable_prerequisite",{"reason_code":"invalid","resolution_id":"fix"});v={"before_valid":True,"after_valid":False,"after_feedback":{"state":"blocked","reason_code":"invalid","resolution_id":"wrong"},"restored_valid":True,"restored_feedback":{"state":"ready","reason_code":None,"resolution_id":None}}
        c,r=check(p,b,v);self.assertEqual(c["status"],"SIMULATED_VIOLATION_CANDIDATE");self.assertFalse(c["trials"][0]["checks"]["actionable_route"])
    def test_collection_census(self):
        p,b=make("complete_scoped_collection");v={"input_scope":"a","selected_scope":"a","expected_ids":["x","y"],"observed_ids":["x","x"]}
        self.assertEqual(check(p,b,v)[0]["status"],"SIMULATED_VIOLATION_CANDIDATE")
        v["observed_ids"]=["y","x"];self.assertEqual(check(p,b,v)[0]["status"],"SIMULATED_INVARIANT_OK")
    def test_domain_hold_without_guess(self):
        p,b=make("ordered_predicate_history",decision="DOMAIN_UNRESOLVED")
        self.assertEqual(evaluate_invariants(p,[b])["cases"][0]["status"],"DOMAIN_UNDETERMINED")
        p,b=make("allocation_policy")
        self.assertEqual(evaluate_invariants(p,[b])["cases"][0]["status"],"DOMAIN_UNDETERMINED")
    def test_browser_provenance_gate(self):
        p,b=make("draft_or_independent_state");v=untouched();v["after_protected"]={"wrong":1}
        c,r=check(p,b,v,"LOCAL_BROWSER_UI");self.assertEqual(c["status"],"OBSERVED_INVARIANT_VIOLATION");self.assertEqual(len(r["repair_candidates"]),1)
        # Imported trial is a declared provenance assertion, not a real browser test.
        c,r=check(p,b,v,"HOST_OBSERVATION");self.assertFalse(r["repair_candidates"])
    def test_missing_observation_abstains(self):
        p,b=make("draft_or_independent_state");v=untouched();del v["after_trigger"]
        self.assertEqual(check(p,b,v)[0]["status"],"INSUFFICIENT_OBSERVATION")
    def test_tamper_and_foreign_rejected(self):
        p,b=make("draft_or_independent_state")
        t=trial(b,untouched());t["observations"]["after_trigger"]["value"]="changed"
        with self.assertRaises(ValueError):evaluate_invariants(p,[b],[t])
        with self.assertRaises(ValueError):bind_invariant(H+" ",p,b["case_id"],applicability=b["applicability"],policy={})
    def test_exact_source_anchor(self):
        p=make_verification_plan(sha256(H.encode()).hexdigest())
        o=obligation("dependent_revision");o["anchors"]=[{**ANCHOR,"quote":"not exact"}]
        with self.assertRaises(ValueError):make_invariant_plan(H,p,semantic_obligations=[o])
    def test_integration_and_handoff(self):
        r=review_html(H,dependency_parser="off",invariant_semantic_obligations=[obligation("draft_or_independent_state")])
        p=r["functional_invariant_plan"];b=bind_invariant(H,p,p["cases"][0]["id"],applicability={"decision":"APPLICABLE_TO_MOCK","reason":"Fixture","anchors":[ANCHOR]},policy={})
        v=untouched();v["after_protected"]={"changed":1}
        t=trial(b,v,"LOCAL_BROWSER_UI")
        r=review_html(H,dependency_parser="off",invariant_semantic_obligations=[obligation("draft_or_independent_state")],invariant_contracts=[b],invariant_trials=[t])
        self.assertEqual(len(generation_handoff(r["specification_completion"])["functional_invariants"]["repair_candidates"]),1)
        self.assertIn("OBSERVED INVARIANT VIOLATIONS",build_specification_prompt(r["specification_completion"])["prompt"])
