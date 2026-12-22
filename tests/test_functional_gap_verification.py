import copy
import unittest
from frontreviewer.functional_gap_verification import make_verification_plan,bind_case,record_trial,verify_functional_gaps
from frontreviewer.consequence_reasoning import graph_from_mapping,graph_from_static_mapping,analyze_consequences
from frontreviewer.functional_probe_runner import bind_probe,run_probe,_walk
from frontreviewer.html_review import review_html
from frontreviewer.specification_completion import generation_handoff,build_specification_prompt

HTML='<div id="source"></div><div id="view"></div>'
ANCHOR={"start":0,"end":len(HTML),"quote":HTML}
def plan(relation="state_projection",conditional=True,roots=1,static=True):
    nodes=[{"id":i,"scope":"s","owner":i,"label":i,"capabilities":{},"evidence":ANCHOR} for i in ("source","view")]
    m={"nodes":nodes,"edges":[{"id":"e","source":"source","target":"view","relation":relation,"evidence":ANCHOR,"conditional_dependency":"Confirm applicability" if conditional else None}],"scenarios":[{"id":f"s{i}","node":"source","impact":"value_may_change","description":"Change source","evidence":ANCHOR} for i in range(roots)]}
    graph=graph_from_static_mapping(HTML,m,incomplete=False) if static else graph_from_mapping(HTML,m)
    report=analyze_consequences(graph)
    return make_verification_plan(graph["source_sha256"],None if static else report,report if static else None)

def contract(p,c=None,decision="APPLICABLE_TO_MOCK",expected=None):
    c=c or p["cases"][0]
    checks={r:{"operator":"eq","expected":True,"measurement":r} for r in c["roles"]}
    if expected:checks.update(expected)
    a={"decision":decision,"reason":"Source scoped test interpretation","anchors":[ANCHOR]} if decision else None
    return bind_case(HTML,p,c["id"],checks=checks,applicability=a)
def trial(b,level="LOCAL_BROWSER_UI",id="synthetic",changes=None,omit=()):
    # Fabricated observations test classifier behavior, not browser execution.
    v={r:{"value":True,"evidence":{"test_fixture":r}} for r in b["checks"] if r not in omit}
    for r,value in (changes or {}).items():v[r]["value"]=value
    return record_trial(b,execution_level=level,execution_id=id,observations=v)

class GapTests(unittest.TestCase):
    def test_no_evidence_is_not_a_gap(self):
        p=plan();r=verify_functional_gaps(p)
        self.assertEqual(r["case_counts"],{"APPLICABILITY_UNRESOLVED":1})
        self.assertFalse(r["repair_candidates"])
    def test_confirmed_but_unobserved(self):
        p=plan();b=contract(p);r=verify_functional_gaps(p,[b])
        self.assertEqual(r["case_counts"],{"UNOBSERVED":1})
    def test_live_check_passes_scope_only(self):
        p=plan();b=contract(p);r=verify_functional_gaps(p,[b],[trial(b)])
        self.assertEqual(r["case_counts"],{"VERIFIED_SCENARIO":1})
        self.assertEqual(r["requirements"][0]["status"],"VERIFIED_TESTED_SCENARIOS")
        self.assertEqual(r["release_gate"],"INCOMPLETE_PRODUCT_VERIFICATION")
    def test_counterexample_repair_is_specific(self):
        p=plan();b=contract(p);r=verify_functional_gaps(p,[b],[trial(b,changes={"projection_current_or_stale":False})])
        self.assertEqual(r["case_counts"],{"OBSERVED_FUNCTIONAL_GAP":1})
        self.assertEqual(r["repair_candidates"][0]["failed_roles"],["projection_current_or_stale"])
    def test_positive_control_failure_abstains(self):
        p=plan();b=contract(p);r=verify_functional_gaps(p,[b],[trial(b,changes={"positive_control":False,"projection_current_or_stale":False})])
        self.assertEqual(r["case_counts"],{"INSUFFICIENT_OBSERVATION":1})
        self.assertFalse(r["repair_candidates"])
    def test_trigger_failure_abstains(self):
        p=plan();b=contract(p);r=verify_functional_gaps(p,[b],[trial(b,changes={"trigger":False,"projection_current_or_stale":False})])
        self.assertEqual(r["case_counts"],{"INSUFFICIENT_OBSERVATION":1})
    def test_missing_outcome_abstains(self):
        p=plan();b=contract(p);r=verify_functional_gaps(p,[b],[trial(b,omit=["authoritative_state_preserved"])])
        self.assertEqual(r["case_counts"],{"INSUFFICIENT_OBSERVATION":1})
    def test_simulation_pass(self):
        p=plan();b=contract(p);r=verify_functional_gaps(p,[b],[trial(b,level="SIMULATED_EVENT")])
        self.assertEqual(r["case_counts"],{"SIMULATED_SCENARIO_OK":1})
        self.assertFalse(r["repair_candidates"])
    def test_simulation_fail(self):
        p=plan();b=contract(p);r=verify_functional_gaps(p,[b],[trial(b,level="SIMULATED_EVENT",changes={"projection_current_or_stale":False})])
        self.assertEqual(r["case_counts"],{"SIMULATED_GAP_CANDIDATE":1})
        self.assertFalse(r["repair_candidates"])
    def test_host_only_no_automatic_pass(self):
        p=plan();b=contract(p);r=verify_functional_gaps(p,[b],[trial(b,level="HOST_OBSERVATION")])
        self.assertEqual(r["case_counts"],{"INSUFFICIENT_OBSERVATION":1})
    def test_conflict(self):
        p=plan();b=contract(p);r=verify_functional_gaps(p,[b],[trial(b),trial(b,id="other",changes={"projection_current_or_stale":False})])
        self.assertEqual(r["case_counts"],{"CONFLICTING_OBSERVATIONS":1})
        self.assertFalse(r["repair_candidates"])
    def test_partial_scenario_coverage(self):
        p=plan(roots=2);b=contract(p);r=verify_functional_gaps(p,[b],[trial(b)])
        self.assertEqual(r["requirements"][0]["status"],"PARTIALLY_VERIFIED")
    def test_domain_hold_even_mock_checks_pass(self):
        p=plan("capacity_allocation");b=contract(p);r=verify_functional_gaps(p,[b],[trial(b)])
        self.assertEqual(r["case_counts"],{"DOMAIN_UNDETERMINED":1})
        self.assertFalse(r["repair_candidates"])
    def test_unresolved_static_even_observed(self):
        p=plan();b=contract(p,decision=None);r=verify_functional_gaps(p,[b],[trial(b)])
        self.assertEqual(r["case_counts"],{"APPLICABILITY_UNRESOLVED":1})
    def test_explicit_nonapplicability(self):
        p=plan();b=contract(p,decision="NOT_APPLICABLE_TO_MOCK");r=verify_functional_gaps(p,[b])
        self.assertEqual(r["case_counts"],{"NOT_APPLICABLE_TO_MOCK":1})
    def test_source_hash_and_span(self):
        p=plan();b=contract(p)
        with self.assertRaises(ValueError):bind_case(HTML+" ",p,b["case_id"],checks=b["checks"])
        a=copy.deepcopy(b["applicability"]);a["anchors"][0]["quote"]="wrong"
        with self.assertRaises(ValueError):bind_case(HTML,p,b["case_id"],checks=b["checks"],applicability=a)
    def test_changed_trial_rejected(self):
        p=plan();b=contract(p);t=trial(b);t["observations"]["trigger"]["value"]=False
        with self.assertRaises(ValueError):verify_functional_gaps(p,[b],[t])
    def test_duplicate_trial_rejected(self):
        p=plan();b=contract(p);t=trial(b)
        with self.assertRaises(ValueError):verify_functional_gaps(p,[b],[t,t])
    def test_incomplete_contract_rejected(self):
        p=plan();b=contract(p);checks=copy.deepcopy(b["checks"]);del checks["trigger"]
        with self.assertRaises(ValueError):bind_case(HTML,p,b["case_id"],checks=checks)
    def test_bool_and_integer_distinct(self):
        p=plan();b=contract(p);t=trial(b,changes={"projection_current_or_stale":1})
        self.assertEqual(verify_functional_gaps(p,[b],[t])["case_counts"],{"OBSERVED_FUNCTIONAL_GAP":1})
    def test_review_integrated(self):
        r=review_html(HTML,dependency_parser="off")
        self.assertIn("functional_verification_plan",r)
        self.assertEqual(generation_handoff(r["specification_completion"])["functional_gap_repairs"],[])
    def test_generation_handoff_routes_only_observed_gap(self):
        h='<div id="view"></div><script>let a=0;function render(){document.getElementById("view").textContent=a;}</script>'
        r=review_html(h,dependency_parser="node_internal")
        p=r["functional_verification_plan"]
        if not p["cases"]:self.skipTest("optional parser not available")
        c=next(c for c in p["cases"] if c["owner"]=="DOM #view")
        self.assertEqual(c["binding_hints"]["target_selector_candidate"],"#view")
        checks={role:{"operator":"eq","expected":True,"measurement":role} for role in c["roles"]}
        b=bind_case(h,p,c["id"],checks=checks,applicability={"decision":"APPLICABLE_TO_MOCK","reason":"Projection in test fixture","anchors":[{"start":0,"end":19,"quote":h[:19]}]})
        t=trial(b,changes={"projection_current_or_stale":False})
        r=review_html(h,dependency_parser="node_internal",functional_contracts=[b],functional_trials=[t])
        handoff=generation_handoff(r["specification_completion"])
        self.assertEqual(len(handoff["functional_gap_repairs"]),1)
        self.assertIn("OBSERVED FUNCTIONAL GAPS",build_specification_prompt(r["specification_completion"])["prompt"])
        ok=review_html(h,dependency_parser="node_internal",functional_contracts=[b],functional_trials=[trial(b)])
        self.assertEqual(generation_handoff(ok["specification_completion"])["static_dependency_requirements"],[])
        with self.assertRaises(ValueError):review_html(h+" ",dependency_parser="node_internal",functional_contracts=[b],functional_trials=[t])
    def test_browser_binding_validation(self):
        p=plan();b=contract(p)
        def measure(role):return {"action":"measure","selector":"#view","role":role,"read":"visible"}
        steps=[measure("baseline"),{"action":"click","selector":"#source"},measure("trigger"),measure("projection_current_or_stale"),measure("authoritative_state_preserved"),{"action":"click","selector":"#source"},measure("positive_control")]
        binding=bind_probe(HTML,b,steps)
        with self.assertRaises(ValueError):run_probe(HTML,b,binding)
        broken=copy.deepcopy(steps);broken[1]["selector"]="body"
        with self.assertRaises(ValueError):bind_probe(HTML,b,broken)
        with self.assertRaises(ValueError):bind_probe(HTML,b,[s for s in steps if s["action"]=="measure"])
        class Loc:
            def count(self):return 1
            def click(self):pass
            def is_visible(self):return True
        class Page:
            def locator(self,s):return Loc()
        obs,executed,error=_walk(Page(),binding)
        self.assertEqual(len(obs),5);self.assertIsNone(error);self.assertEqual(len(executed),7)
    def test_browser_ambiguous_target_withholds(self):
        p=plan();b=contract(p)
        def measure(role):return {"action":"measure","selector":"#view","role":role,"read":"visible"}
        steps=[measure("baseline"),{"action":"click","selector":"#source"},measure("trigger"),measure("projection_current_or_stale"),measure("authoritative_state_preserved"),{"action":"click","selector":"#source"},measure("positive_control")]
        binding=bind_probe(HTML,b,steps)
        class Loc:
            def count(self):return 2
        class Page:
            def locator(self,s):return Loc()
        obs,executed,error=_walk(Page(),binding)
        self.assertEqual(obs,{});self.assertEqual(error["step"],0)
