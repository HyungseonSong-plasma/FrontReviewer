"""Deterministic orchestration tests; patched browser receipts are fixtures only."""
import json
import unittest
from copy import deepcopy
from unittest.mock import patch
from hashlib import sha256

from frontreviewer import autonomous_refinement as ar
from frontreviewer import refinement_suite as rs
from frontreviewer.specification_completion import complete_specification
from frontreviewer.functional_gap_verification import record_trial
from frontreviewer.browser_capture import _unavailable
from frontreviewer.applicability import make_applicability_task
from frontreviewer.evidence_resolution import read_project_corpus,resolve_evidence
from pathlib import Path
from tempfile import TemporaryDirectory

A='<main><button id="new"></button><button id="save">Save</button></main>'
B='<main><button id="new">New</button><button id="save">Save</button></main>'
C='<main><button id="new">New</button><button id="save"></button></main>'
def submit(s,html,**kw):
    r=ar.next_refinement_request(s)
    return ar.submit_refinement(s,html,request_sha256=r["request_sha256"],**kw)

def presence(id,selector,count=1,visible=True):
    return {"id":id,"kind":"SOURCE_PRESENCE","intent":"Required fixture control census",
            "target_ids":[],"selector":selector,"expected_count":count,"visible_markup":visible}

def workflow(id="dependent-view"):
    return {"id":id,"kind":"WORKFLOW","intent":"Changing selected identity updates the dependent summary, then restore",
       "target_ids":[],
       "checks":{
          "baseline":{"operator":"eq","expected":"A","measurement":"Initial active identity"},
          "trigger":{"operator":"eq","expected":"B","measurement":"Change selected identity"},
          "projection":{"operator":"eq","expected":"B result","measurement":"Dependent result must follow selected identity"},
          "positive_control":{"operator":"eq","expected":"A result","measurement":"Restore and observe normal result"}},
       "steps":[
           {"action":"measure","selector":"#select","role":"baseline","read":"value"},
           {"action":"select","selector":"#select","value":"B"},
           {"action":"measure","selector":"#select","role":"trigger","read":"value"},
           {"action":"measure","selector":"#result","role":"projection","read":"text","require_visible":True},
           {"action":"select","selector":"#select","value":"A"},
           {"action":"measure","selector":"#result","role":"positive_control","read":"text","require_visible":True}]}

FIX='<label for="select">Identity</label><select id="select"><option>A</option><option>B</option></select><output id="result">A result</output>'
def fake_browser(html,contract,binding,**kw):
    """Synthetic test double for exact-source receipt evaluation, not a browser."""
    if "missing" in html:return {"status":"UNAVAILABLE","reason":"test fixture","trial":None}
    value="B result" if "correct" in html else "A result"
    observations={k:{"value":v,"evidence":{"fixture":True,"role":k}} for k,v in (
      ("baseline","A"),("trigger","B"),("projection",value),("positive_control","A result"))}
    return {"status":"EXECUTED","trial":record_trial(contract,execution_level="LOCAL_BROWSER_UI",execution_id="fixture",observations=observations)}

class SuiteTests(unittest.TestCase):
    def setUp(self):self.plan=complete_specification("Select a device. View its readings.")
    def test_freeze_suite(self):
        cases=[presence("a","#select"),workflow()]
        s=rs.make_refinement_suite(self.plan,cases)
        cases[0]["expected_count"]=0
        self.assertEqual(s["cases"][0]["expected_count"],1)
        rs.check_suite(self.plan,s)
    def test_foreign_plan(self):
        s=rs.make_refinement_suite(self.plan,[presence("a","#x")])
        with self.assertRaises(ValueError):rs.check_suite(complete_specification("Display orders"),s)
    def test_duplicate_case(self):
        with self.assertRaises(ValueError):rs.make_refinement_suite(self.plan,[presence("a","#x"),presence("a","#y")])
    def test_foreign_target(self):
        p=presence("a","#x");p["target_ids"]=["not-a-requirement"]
        with self.assertRaises(ValueError):rs.make_refinement_suite(self.plan,[p])
    def test_unsafe_selector(self):
        for selector in ("body *","a[href='http://example.com']","#x;script"):
            with self.subTest(selector=selector),self.assertRaises(ValueError):rs.make_refinement_suite(self.plan,[presence("a",selector)])
    def test_presence_missing_is_failure(self):
        s=rs.make_refinement_suite(self.plan,[presence("a","#x")])
        r=rs.evaluate_suite('<button id="y">Y</button>',s)
        self.assertEqual(r["cases"][0]["status"],"FAIL")
    def test_presence_hidden_does_not_pass(self):
        s=rs.make_refinement_suite(self.plan,[presence("a","#x")])
        r=rs.evaluate_suite('<section hidden><button id="x">X</button></section>',s)
        self.assertEqual(r["cases"][0]["status"],"FAIL")
    def test_presence_marker_exact(self):
        s=rs.make_refinement_suite(self.plan,[presence("a",'[data-action="create"][data-context="orders"]')])
        r=rs.evaluate_suite('<button data-action="create" data-context="orders">Create</button>',s)
        self.assertEqual(r["cases"][0]["status"],"PASS")
    def test_presence_negative_census(self):
        s=rs.make_refinement_suite(self.plan,[presence("prohibited","#delete",0)])
        self.assertEqual(rs.evaluate_suite("<main>View only</main>",s)["cases"][0]["status"],"PASS")
    def test_workflow_requires_trigger_and_positive_control(self):
        c=workflow();c["steps"].pop(4)
        with self.assertRaises(ValueError):rs.make_refinement_suite(self.plan,[c])
    def test_workflow_no_script_without_opt_in(self):
        s=rs.make_refinement_suite(self.plan,[workflow()])
        with patch.object(rs,"run_probe",side_effect=AssertionError("should not execute")):
            r=rs.evaluate_suite(FIX,s,authorized=False)
        self.assertEqual(r["cases"][0]["status"],"UNOBSERVED")
    def test_workflow_fixture_gap_and_pass(self):
        s=rs.make_refinement_suite(self.plan,[workflow()])
        with patch.object(rs,"run_probe",side_effect=fake_browser):
            a=rs.evaluate_suite(FIX,s,authorized=True);b=rs.evaluate_suite(FIX+"<!-- correct -->",s,authorized=True)
        self.assertEqual(a["cases"][0]["status"],"FAIL")
        self.assertEqual(b["cases"][0]["status"],"PASS")
        self.assertNotEqual(a["cases"][0]["contract_sha256"],b["cases"][0]["contract_sha256"])
    def test_precondition_failure_not_confirmed_gap(self):
        s=rs.make_refinement_suite(self.plan,[workflow()])
        def runner(html,contract,binding,**kw):
            return {"status":"PARTIAL","trial":record_trial(contract,execution_level="LOCAL_BROWSER_UI",execution_id="fixture",observations={
                "baseline":{"value":"unexpected","evidence":{"fixture":True}}})}
        with patch.object(rs,"run_probe",side_effect=runner):r=rs.evaluate_suite(FIX,s,authorized=True)
        self.assertEqual(r["cases"][0]["status"],"UNOBSERVED")
    def test_partial_receipt_with_effect_failure_is_not_verified(self):
        s=rs.make_refinement_suite(self.plan,[workflow()])
        def runner(html,contract,binding,**kw):
            return {**fake_browser(html,contract,binding,**kw),"status":"PARTIAL"}
        with patch.object(rs,"run_probe",side_effect=runner):
            r=rs.evaluate_suite(FIX,s,authorized=True)
        self.assertEqual(r["cases"][0]["status"],"UNOBSERVED")
    def test_unavailable_browser_is_unknown(self):
        s=rs.make_refinement_suite(self.plan,[workflow()])
        with patch.object(rs,"run_probe",return_value={"status":"UNAVAILABLE","reason":"not installed","trial":None}):
            r=rs.evaluate_suite(FIX,s,authorized=True)
        self.assertEqual(r["cases"][0]["status"],"UNOBSERVED")
    def test_reject_foreign_trial(self):
        s=rs.make_refinement_suite(self.plan,[workflow()])
        def runner(html,contract,binding,**kw):
            other={k:v for k,v in contract.items() if k!="contract_sha256"}
            other["source_sha256"]="foreign"
            return fake_browser(html,rs._seal(other,"contract_sha256"),binding)
        with patch.object(rs,"run_probe",side_effect=runner),self.assertRaises(ValueError):
            rs.evaluate_suite(FIX,s,authorized=True)

class LoopTests(unittest.TestCase):
    def session(self,**kwargs):return ar.prepare_refinement("Manage jobs",**kwargs)
    def test_first_request_no_test_expected_or_vectors(self):
        s=self.session(cases=[workflow()])
        q=ar.next_refinement_request(s);encoded=json.dumps(q)
        self.assertEqual(q["phase"],"GENERATE")
        self.assertIn("#select",q["binding_selectors"])
        self.assertNotIn("B result",encoded)
        self.assertNotIn('"checks"',encoded)
    def test_source_fix_accepted(self):
        s=submit(self.session(),A);s=submit(s,B)
        r=ar.refinement_result(s)
        self.assertEqual(r["html"],B);self.assertEqual(r["final_check_counts"],{"PASS":4})
        self.assertEqual(r["accepted_revisions"],2);self.assertIn(r["stop_reason"],("AWAITING_EVIDENCE","NO_ACTIONABLE_GAPS_IN_TESTED_SCOPE"))
    def test_deleted_failing_control_not_repair(self):
        s=submit(self.session(),A);s=submit(s,'<main><button id="save">Save</button></main>')
        self.assertEqual(ar.refinement_result(s)["html"],A)
        why=s["attempts"][-1]["comparison"]
        self.assertTrue(why["lost_observations"]);self.assertTrue(why["surface_losses"])
    def test_hiding_failing_control_not_repair(self):
        s=submit(self.session(),A);s=submit(s,'<main><button id="new" hidden>New</button><button id="save">Save</button></main>')
        self.assertFalse(s["attempts"][-1]["accepted"]);self.assertTrue(s["attempts"][-1]["comparison"]["surface_losses"])
    def test_fix_with_regression_rejected(self):
        s=submit(self.session(),A);s=submit(s,C)
        self.assertFalse(s["attempts"][-1]["accepted"])
        self.assertTrue(s["attempts"][-1]["comparison"]["regressions"])
        self.assertEqual(ar.refinement_result(s)["html"],A)
    def test_unrequested_control_added_with_markup_fix_rejected(self):
        s=submit(self.session(),A);s=submit(s,B+'<button id="erase">Erase all</button>')
        self.assertFalse(s["attempts"][-1]["accepted"])
        self.assertTrue(s["attempts"][-1]["comparison"]["unsupported_control_additions"])
    def test_existing_control_renamed_rejected(self):
        s=submit(self.session(),A);s=submit(s,B.replace(">Save<",">Delete<"))
        self.assertFalse(s["attempts"][-1]["accepted"])
        self.assertEqual(s["attempts"][-1]["comparison"]["surface_losses"][0]["reason"],"CONTROL_NAME_OR_IDENTITY_CHANGED")
    def test_existing_native_constraint_removed_rejected(self):
        extra='<label for="x">Count</label><input id="x" type="number" min="1" required>'
        s=submit(self.session(),A+extra)
        s=submit(s,B+extra.replace(' min="1"',''))
        self.assertFalse(s["attempts"][-1]["accepted"])
        self.assertTrue(any(x["reason"]=="EXISTING_DECLARED_CONTROL_CONTRACT_CHANGED" for x in s["attempts"][-1]["comparison"]["surface_losses"]))
    def test_disabled_existing_control_rejected(self):
        s=submit(self.session(),A);s=submit(s,B.replace('id="save"','id="save" disabled'))
        self.assertFalse(s["attempts"][-1]["accepted"])
    def test_new_failure_rejected(self):
        s=submit(self.session(),A);s=submit(s,B+'<label for="missing">X</label>')
        self.assertTrue(s["attempts"][-1]["comparison"]["new_failures"]);self.assertFalse(s["attempts"][-1]["accepted"])
    def test_missing_requested_presence_can_be_added(self):
        s=submit(self.session(cases=[presence("needed","#filter")]),'<main><button id="save">Save</button></main>')
        s=submit(s,'<main><button id="save">Save</button><button id="filter">Filter</button></main>')
        self.assertTrue(s["attempts"][-1]["accepted"]);self.assertIn("FIXED_SUITE:needed",s["attempts"][-1]["comparison"]["resolved"])
    def test_no_progress_rejected(self):
        s=submit(self.session(),A);s=submit(s,A+"<!-- cosmetic -->")
        self.assertFalse(s["attempts"][-1]["accepted"]);self.assertFalse(s["attempts"][-1]["comparison"]["resolved"])
    def test_rejected_candidate_does_not_change_parent(self):
        s=submit(self.session(),A);s=submit(s,C)
        r=ar.next_refinement_request(s)
        self.assertEqual(r["html"],A);self.assertTrue(r["last_rejection"]["regressions"])
        s=submit(s,B);self.assertEqual(ar.refinement_result(s)["html"],B)
    def test_repeated_source_stops(self):
        s=submit(self.session(),A);s=submit(s,A)
        self.assertEqual(s["stop_reason"],"REPEATED_CANDIDATE");self.assertEqual(len(s["attempts"]),1)
    def test_rejection_budget(self):
        s=submit(self.session(policy={"max_rejections":1}),A);s=submit(s,C)
        self.assertEqual(s["stop_reason"],"REJECTION_BUDGET")
    def test_repair_budget(self):
        s=submit(self.session(policy={"max_repairs":0}),A)
        self.assertEqual(s["stop_reason"],"REPAIR_BUDGET")
    def test_stale_request_rejected(self):
        s=self.session();req=ar.next_refinement_request(s);s=submit(s,A)
        with self.assertRaises(ValueError):ar.submit_refinement(s,B,request_sha256=req["request_sha256"])
    def test_json_resume_preserves_hashes(self):
        s=submit(self.session(),A);s=json.loads(json.dumps(s))
        s=submit(s,B);self.assertEqual(ar.refinement_result(s)["html"],B)
    def test_resealed_accepted_flag_rejected(self):
        s=submit(self.session(),A);s=submit(s,C)
        s["attempts"][-1]["accepted"]=True;s["accepted_index"]=1
        s=ar._seal({k:v for k,v in s.items() if k!="session_sha256"},"session_sha256")
        with self.assertRaises(ValueError):ar.refinement_result(s)
    def test_provider_failure_retains_best(self):
        def callback(r):
            if r["phase"]=="GENERATE":return A
            raise RuntimeError("fixture unavailable")
        s=ar.run_refinement(self.session(),generator=callback)
        self.assertEqual(ar.refinement_result(s)["html"],A);self.assertEqual(s["stop_reason"],"GENERATOR_UNAVAILABLE")
    def test_malformed_repair_retains_best(self):
        s=ar.run_refinement(self.session(),generator=lambda r:A if r["phase"]=="GENERATE" else "")
        self.assertEqual(ar.refinement_result(s)["html"],A);self.assertEqual(s["stop_reason"],"CANDIDATE_REVIEW_FAILED")
    def test_callback_driven_full_loop(self):
        phases=[]
        def callback(r):
            phases.append(r["phase"]);return A if r["phase"]=="GENERATE" else B
        s=ar.run_refinement(self.session(),generator=callback)
        self.assertEqual(phases,["GENERATE","REPAIR"]);self.assertEqual(ar.refinement_result(s)["html"],B)
    def test_workflow_fixture_improvement_under_exact_authorization(self):
        s=ar.prepare_refinement("Select a device. View its readings.",cases=[workflow()])
        with patch.object(rs,"run_probe",side_effect=fake_browser):
            s=submit(s,FIX,execution_authorizer=lambda digest,html:True)
            s=submit(s,FIX+"<!-- correct -->",execution_authorizer=lambda digest,html:True)
        self.assertTrue(s["attempts"][-1]["accepted"])
        self.assertIn("FIXED_SUITE:dependent-view",s["attempts"][-1]["comparison"]["resolved"])
    def test_unobserved_after_gap_is_not_resolution(self):
        s=ar.prepare_refinement("Select a device. View its readings.",cases=[workflow()])
        with patch.object(rs,"run_probe",side_effect=fake_browser):
            s=submit(s,FIX,execution_authorizer=lambda digest,html:True)
            s=submit(s,FIX+"<!-- missing -->",execution_authorizer=lambda digest,html:True)
        self.assertFalse(s["attempts"][-1]["accepted"])
        self.assertIn("FIXED_SUITE:dependent-view",s["attempts"][-1]["comparison"]["lost_observations"])
    def test_no_browser_cannot_claim_workflow_pass(self):
        s=ar.prepare_refinement("Select a device. View its readings.",cases=[workflow()])
        with patch.object(rs,"run_probe",return_value={"status":"UNAVAILABLE","trial":None}):
            s=submit(s,FIX,execution_authorizer=lambda digest,html:True)
        self.assertEqual(s["attempts"][0]["review"]["suite"]["cases"][0]["status"],"UNOBSERVED")
        self.assertEqual(s["stop_reason"],"AWAITING_EVIDENCE")
        self.assertEqual(ar.refinement_result(s)["release_gate"],"INCOMPLETE_PRODUCT_VERIFICATION")
    def test_no_authorizer_does_not_execute_browser_scripts(self):
        with patch.object(ar,"capture_html",side_effect=lambda html,**kw:_unavailable(html,"fixture")) as cap:
            s=submit(self.session(policy={"capture_browser":True}),A)
        self.assertIs(cap.call_args.kwargs["execute_scripts"],False)
        self.assertIs(cap.call_args.kwargs["interactive"],False)
    def test_independent_adapter_cannot_overwrite_plan_or_html(self):
        with self.assertRaises(ValueError):submit(self.session(),A,observation_provider=lambda _:{"original_brief":"new brief"})
    def test_frozen_v38_evidence_retained(self):
        plan=complete_specification("Sweep run interface")
        context=plan["functional_closure"]["contexts"][0]
        with TemporaryDirectory() as tmp:
            root=Path(tmp);(root/"config.json").write_text(json.dumps({"frontreviewer":{"guards":{"workset_fans_out":False}}}))
            corpus=read_project_corpus(root,[{"path":"config.json","kind":"PRODUCT_CONTRACT","contexts":[{"kind":context["kind"],"id":context["id"]}]}])
            plan=resolve_evidence(plan,corpus)
        s=submit(ar.prepare_refinement(plan=plan),A)
        self.assertEqual(s["plan"]["plan_sha256"],plan["plan_sha256"])
        self.assertIn("NOT_APPLICABLE_TO_DERIVATION",ar.next_refinement_request(s)["generation_prompt"])
    def test_required_design_projection_refinement(self):
        from frontreviewer.specification_completion import attach_applicability_evidence
        p=complete_specification("Track when target matches price")
        t=make_applicability_task(p["brief"],p["functional_closure"],p["counterexample_discovery"])
        question=next(q for q in t["questions"] if q["subject"]=="historical_as_of_goal")
        quote="Reconstruct information available at a selected historical cutoff."
        packet={**{k:t[k] for k in ("source_sha256","closure_sha256","counterexample_sha256")},
                "sources":[{"id":"test","kind":"PRODUCT_CONTRACT","text":quote,"sha256":sha256(quote.encode()).hexdigest()}],
                "assertions":[{"question_id":question["id"],"source_id":"test","value":"TRUE",
                 "span":{"start":0,"end":len(quote),"quote":quote},"reason":"Explicit test contract"}]}
        p=attach_applicability_evidence(p,packet)
        d=next(d for d in p["applicability"]["decisions"] if d["model"]=="knowledge_cutoff")
        self.assertEqual(d["decision"],"REQUIRED_DISTINCTION")
        def mapping(t):
            h=t["design_source"];c=next(c for c in t["cases"] if c["model"]=="knowledge_cutoff")
            def span(q):
                start=h.index(q);return {"start":start,"end":start+len(q),"quote":q}
            return {**{k:t[k] for k in ("counterexample_sha256","design_sha256","source_kind")},
                    "bindings":[{"case_id":c["case_id"],"coverage":"DECLARED_COMPLETE_SCOPE","scope_span":span(h),
                    "reason":"Declared synthetic data contract fixture",
                    "roles":{r:span(r) for r in c["information_roles"] if r in h}}]}
        h="<main><p>Declared complete information: event_time, cutoff</p></main>"
        s=submit(ar.prepare_refinement(plan=p),h,design_provider=mapping)
        s=submit(s,h.replace("cutoff","cutoff, available_time"),design_provider=mapping)
        self.assertTrue(s["attempts"][-1]["accepted"])
        self.assertIn("DESIGN_PROJECTION:"+d["id"],s["attempts"][-1]["comparison"]["resolved"])
        self.assertEqual(s["stop_reason"],"AWAITING_EVIDENCE")
    def test_simulation_is_never_runtime_repair_evidence(self):
        from frontreviewer.functional_invariant_engine import make_invariant_plan,bind_invariant,record_invariant_trial
        from frontreviewer.functional_gap_verification import make_verification_plan
        h="<p>Scoped dataset</p>"
        def provider(req):
            anchor={"start":0,"end":len(h),"quote":h}
            o={"id":"scope-change","scope":"example","owner":"data","intent":"partitioned_identity","reason":"Fixture contract",
               "anchors":[anchor],"domain_contract_required":False}
            ip=make_invariant_plan(h,make_verification_plan(req["source_sha256"]),semantic_obligations=[o])
            c=bind_invariant(h,ip,ip["cases"][0]["id"],applicability={"decision":"APPLICABLE_TO_MOCK","reason":"Fixture","anchors":[anchor]},policy={})
            v={"before_scope":"a","after_scope":"b","after_view":{"scope":"b","state":"current","rows":[{"scope":"a"}]},
               "restored_scope":"a","restored_view":{"scope":"a","state":"current","rows":[{"scope":"a"}]}}
            t=record_invariant_trial(c,level="SIMULATED_EVENT",execution_id="fixture",
              observations={k:{"value":x,"evidence":{"fixture":True}} for k,x in v.items()})
            return {"invariant_semantic_obligations":[o],"invariant_contracts":[c],"invariant_trials":[t]}
        s=submit(ar.prepare_refinement("View scoped datasets"),h,observation_provider=provider)
        rows=[r for r in s["attempts"][0]["review"]["checks"] if r["lane"]=="INVARIANT"]
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]["status"],"UNOBSERVED")
        self.assertEqual(rows[0]["detail"]["original_status"],"SIMULATED_VIOLATION_CANDIDATE")
        self.assertEqual(s["stop_reason"],"AWAITING_EVIDENCE")
    def test_changed_contract_fingerprint_blocks_resolution(self):
        p={"checks":[ar._row("a","FUNCTIONAL","FAIL",{},fingerprint="old")],"surfaces":{},"capture_status":"NOT_REQUESTED","script_execution_authorized":False}
        q={"checks":[ar._row("a","FUNCTIONAL","PASS",{},fingerprint="changed")],"surfaces":{},"capture_status":"NOT_REQUESTED","script_execution_authorized":False}
        change=ar._compare(p,q);self.assertFalse(change["accept"]);self.assertEqual(change["changed_expectations"],["FUNCTIONAL:a"])

if __name__=="__main__":unittest.main()
