"""Qualification contracts. Mocked runtime receipts are test doubles, not UI evidence."""
import json, unittest, copy
from unittest.mock import patch
from frontreviewer.specification_completion import complete_specification
from frontreviewer import sparse_goal as sg, role_acceptance as ra, autonomous_refinement as ar
from frontreviewer.qualification import qualification_report
from frontreviewer.functional_gap_verification import record_trial

BRIEF="Make a frontend for approving expense claims."
A='<main><button id="left">Alpha</button><button id="right">Beta</button><output id="selected">Alpha</output><output id="detail">Alpha</output></main>'
B=A.replace('</main>','<output id="result">No decision</output></main>')

def span(h,q):
    i=h.index(q);return {"start":i,"end":i+len(q),"quote":q}
def surface(kind,intent):return {"kind":kind,"intent":intent}
def measure(s,o):return {"action":"measure","surface":s,"observation":o,"read":"text","require_visible":True}
def click(s):return {"action":"click","surface":s}
def ref(o):return {"observation":o}
def relation(id,op,a,b,m=None):
    return {"id":id,"measurement":m or "Test "+id,"operator":op,"left":ref(a),"right":ref(b)}
def source_case(id="outcome-role"):
    return {"id":id,"kind":"SOURCE_ROLE","intent":"A visible decision outcome is needed","target_ids":[],
            "surfaces":{"outcome":surface("VIEW","Current decision outcome, not a claim selection")}}
def workflow():
    return {"id":"identity-link","kind":"RELATIONAL_WORKFLOW","intent":"Changing the selected record updates its detail, then restores",
      "target_ids":[],"surfaces":{"a":surface("CONTROL","First selectable record"),"b":surface("CONTROL","Second selectable record"),
                                "selected":surface("VIEW","Selected record identity"),"detail":surface("VIEW","Independent record detail identity")},
      "steps":[measure("selected","baseline"),measure("detail","before_detail"),click("b"),measure("selected","trigger"),measure("detail","detail"),
               click("a"),measure("detail","restored_detail"),measure("selected","positive_control")],
      "controls":[relation("changed","ne","baseline","trigger"),relation("restore","eq","baseline","positive_control")],
      "effects":[relation("matches","eq","trigger","detail"),relation("restores","eq","before_detail","restored_detail")]}
def mapping(t,*,missing=True,swap=False):
    h=t["html"];rows=[]
    for c in t["cases"]:
        roles={}
        names={"a":("left","button"),"b":("right","button"),"selected":("selected","output"),"detail":("detail","output"),"outcome":("result","output")}
        if swap:names["detail"]=("alternate","output")
        for role in c["surfaces"]:
            id,tag=names[role];q=f'<{tag} id="{id}">'
            if q in h:roles[role]={"status":"BOUND","selector":"#"+id,"span":span(h,q),"reason":"Synthetic independent semantic mapping fixture"}
            elif missing and role=="outcome":roles[role]={"status":"MISSING_IN_DECLARED_SOURCE","scope_span":span(h,h),"reason":"Complete synthetic authored source fixture; result view is absent"}
        rows.append({"case_id":c["id"],"roles":roles})
    return {**{k:t[k] for k in ("source_sha256","role_suite_sha256")},"bindings":rows}

def receipt(html,contract,steps,*,level="LOCAL_BROWSER_UI",status="EXECUTED",correct=False,controls=True):
    """Synthetic raw-observation packet standing in for the browser in tests only."""
    values={"baseline":"Alpha","before_detail":"Alpha","trigger":"Beta" if controls else "Alpha",
            "detail":"Beta" if correct else "Alpha","restored_detail":"Alpha","positive_control":"Alpha"}
    t=record_trial(contract,execution_level=level,execution_id="fixture",observations={k:{"value":v,"evidence":{"fixture":True}} for k,v in values.items()})
    return {"status":status,"trial":t}

def submit(s,h,**kw):
    req=ar.next_refinement_request(s)
    return ar.submit_refinement(s,h,request_sha256=req["request_sha256"],**kw)

def hypothesis(p,task="Approve expense claims"):
    u=sg.make_sparse_goal_task(p)["unparsed_units"][0]
    return {"plan_sha256":p["plan_sha256"],"hypotheses":[{"unit":u["unit"],"span":u["span"],"task":task,
        "reason":"Possible task hidden in the vague noun phrase","assumptions":["A claim reviewer and a mock outcome are represented"],
        "open_domain_questions":["Actual eligibility and authority are not supplied."]}]}

class SparseGoalTests(unittest.TestCase):
    def setUp(self):self.plan=complete_specification(BRIEF)
    def test_vague_original_not_rewritten(self):
        p=self.plan;r=sg.resolve_sparse_goals(p,hypothesis(p))
        self.assertEqual(p["brief"],BRIEF);self.assertFalse(p["applicability"]["decisions"])
        self.assertEqual(r["hypotheses"][0]["status"],"PROVISIONAL_MOCK_DESIGN")
        self.assertTrue(any(d["capability"]=="mutation_outcome" for d in r["hypotheses"][0]["derived_plan"]["applicability"]["decisions"]))
        self.assertIn("mutation_outcome",sg.sparse_goal_guidance(p,r))
        self.assertTrue(any(d["decision"]=="DOMAIN_CONTRACT_REQUIRED" for d in r["hypotheses"][0]["derived_plan"]["applicability"]["decisions"]))
    def test_unanchored_hypothesis_rejected(self):
        h=hypothesis(self.plan);h["hypotheses"][0]["span"]["quote"]="made up"
        with self.assertRaises(ValueError):sg.resolve_sparse_goals(self.plan,h)
    def test_foreign_plan_rejected(self):
        with self.assertRaises(ValueError):sg.resolve_sparse_goals(complete_specification("Run one job"),hypothesis(self.plan))
    def test_no_assumptions_rejected(self):
        h=hypothesis(self.plan);h["hypotheses"][0]["assumptions"]=[]
        with self.assertRaises(ValueError):sg.resolve_sparse_goals(self.plan,h)
    def test_parsed_unit_not_reinterpreted(self):
        p=complete_specification("Approve expense claims")
        h=hypothesis(self.plan);h["plan_sha256"]=p["plan_sha256"]
        with self.assertRaises(ValueError):sg.resolve_sparse_goals(p,h)
    def test_compound_hypothesis_not_modeled(self):
        h=hypothesis(self.plan,"Approve expense claims. Delete records.")
        r=sg.resolve_sparse_goals(self.plan,h)
        self.assertEqual(r["hypotheses"][0]["status"],"HYPOTHESIS_NOT_MODELED")
        self.assertNotIn("mutation_target",sg.sparse_goal_guidance(self.plan,r))
    def test_abstention_allowed(self):
        r=sg.resolve_sparse_goals(self.plan,{"plan_sha256":self.plan["plan_sha256"],"hypotheses":[]})
        self.assertEqual(r["uninterpreted_units"],[0])
    def test_tampered_report_rejected(self):
        r=sg.resolve_sparse_goals(self.plan,hypothesis(self.plan));r["hypotheses"][0]["status"]="APPROVED"
        with self.assertRaises(ValueError):sg.check_sparse_goals(self.plan,r)
    def test_goal_json_roundtrip(self):
        r=sg.resolve_sparse_goals(self.plan,hypothesis(self.plan))
        session=ar.prepare_refinement(plan=self.plan,goal_resolution=r)
        req=ar.next_refinement_request(session)
        restored=json.loads(json.dumps(session))
        self.assertEqual(ar.next_refinement_request(restored),req)
    def test_hypothesis_stays_pending(self):
        r=sg.resolve_sparse_goals(self.plan,hypothesis(self.plan))
        s=ar.prepare_refinement(plan=self.plan,goal_resolution=r)
        req=ar.next_refinement_request(s)
        self.assertEqual(req["original_brief"],BRIEF);self.assertIn("PROVISIONAL SPARSE",req["generation_prompt"])
        s=submit(s,A)
        self.assertEqual(s["attempts"][0]["review"]["pending"]["provisional_goal_interpretations"],1)
        self.assertEqual(s["stop_reason"],"AWAITING_EVIDENCE")

class RoleTests(unittest.TestCase):
    def setUp(self):self.plan=complete_specification(BRIEF)
    def suite(self,*cases):return ra.make_role_suite(self.plan,list(cases))
    def task(self,h,s):return ra.make_role_binding_task(h,s)
    def test_role_oracle_is_held_out(self):
        c=workflow();s=ar.prepare_refinement(plan=self.plan,role_cases=[c,source_case()])
        req=json.dumps(ar.next_refinement_request(s))
        for term in (c["id"],"First selectable record","before_detail","Current decision outcome","identity-link"):
            self.assertNotIn(term,req)
        self.assertEqual(ar.next_refinement_request(s)["binding_selectors"],[])
        t=json.dumps(self.task(A,s["role_suite"]))
        self.assertNotIn("before_detail",t);self.assertNotIn('"operator"',t)
        self.assertIn("First selectable record",t)
    def test_role_binding_arbitrary_identifiers(self):
        s=self.suite(source_case());t=self.task(B,s)
        r=ra.evaluate_role_suite(B,s,mapping(t))
        self.assertEqual(r["cases"][0]["status"],"PASS")
        self.assertEqual(r["cases"][0]["level"],"SOURCE_DIAGNOSTIC")
    def test_omitted_role_is_unknown(self):
        s=self.suite(source_case())
        self.assertEqual(ra.evaluate_role_suite(A,s,mapping(self.task(A,s),missing=False))["cases"][0]["status"],"UNOBSERVED")
    def test_declared_missing_not_runtime_violation(self):
        s=self.suite(source_case());r=ra.evaluate_role_suite(A,s,mapping(self.task(A,s)))
        self.assertEqual((r["cases"][0]["status"],r["cases"][0]["level"]),("FAIL","DECLARED_SOURCE_INTERPRETATION"))
        self.assertNotIn("quote",r["binding"]["rows"]["outcome-role"]["outcome"]["scope_span"])
    def test_malformed_missing_scope_rejected(self):
        s=self.suite(source_case());m=mapping(self.task(A,s));m["bindings"][0]["roles"]["outcome"]["scope_span"]=span(A,"<main>")
        with self.assertRaises(ValueError):ra.evaluate_role_suite(A,s,m)
    def test_foreign_binding_rejected(self):
        s=self.suite(source_case());m=mapping(self.task(A,s))
        with self.assertRaises(ValueError):ra.evaluate_role_suite(B,s,m)
    def test_spurious_anchor_rejected(self):
        s=self.suite(source_case());m=mapping(self.task(B,s));m["bindings"][0]["roles"]["outcome"]["span"]=span(B,'<output id="detail">')
        with self.assertRaises(ValueError):ra.evaluate_role_suite(B,s,m)
    def test_duplicate_selector_rejected(self):
        s=self.suite(workflow());m=mapping(self.task(A,s))
        m["bindings"][0]["roles"]["b"]=copy.deepcopy(m["bindings"][0]["roles"]["a"])
        with self.assertRaises(ValueError):ra.evaluate_role_suite(A,s,m)
    def test_wrong_role_kind_rejected(self):
        s=self.suite(workflow());m=mapping(self.task(A,s))
        m["bindings"][0]["roles"]["a"]={"status":"BOUND","selector":"#selected","span":span(A,'<output id="selected">'),"reason":"wrong kind"}
        with self.assertRaises(ValueError):ra.evaluate_role_suite(A,s,m)
    def test_hidden_markup_is_not_verified_presence(self):
        h=B.replace('<output id="result">','<div hidden><output id="result">').replace('No decision</output>','No decision</output></div>')
        s=self.suite(source_case())
        self.assertEqual(ra.evaluate_role_suite(h,s,mapping(self.task(h,s)))["cases"][0]["status"],"UNOBSERVED")
    def test_duplicate_id_rejected(self):
        h=B.replace('</main>','<output id="result">Other</output></main>')
        s=self.suite(source_case())
        with self.assertRaises(ValueError):ra.evaluate_role_suite(h,s,mapping(self.task(h,s)))
    def test_alias_selector_same_node_rejected(self):
        h=A.replace('id="left"','id="left" data-role="left"')
        s=self.suite(workflow());t=self.task(h,s)
        q='<button id="left" data-role="left">'
        m=mapping(t)
        m["bindings"][0]["roles"]["a"]={"status":"BOUND","selector":"#left","span":span(h,q),"reason":"fixture"}
        m["bindings"][0]["roles"]["b"]={"status":"BOUND","selector":'[data-role="left"]',"span":span(h,q),"reason":"alias"}
        with self.assertRaises(ValueError):ra.evaluate_role_suite(h,s,m)
    def test_script_is_not_view(self):
        h=B.replace('<output id="result">No decision</output>','<script id="result">/* no view */</script>')
        s=self.suite(source_case());m=mapping(self.task(h,s),missing=False)
        m["bindings"][0]["roles"]["outcome"]={"status":"BOUND","selector":"#result","span":span(h,'<script id="result">'),"reason":"not a view"}
        with self.assertRaises(ValueError):ra.evaluate_role_suite(h,s,m)
    def test_numeric_relation_independent_difference(self):
        r={"operator":"number_eq","left":ref("delta"),"right":{"difference":[ref("counted"),ref("recorded")]}}
        self.assertTrue(ra._relation(r,{"delta":"+3","counted":"28","recorded":"25"}))
        self.assertFalse(ra._relation(r,{"delta":"-3","counted":"28","recorded":"25"}))
        self.assertIsNone(ra._relation(r,{"delta":"—","counted":"invalid","recorded":"25"}))
        self.assertIsNone(ra._relation(r,{"delta":"3","counted":True,"recorded":"25"}))
    def test_number_sum_precision(self):
        r={"operator":"number_eq","left":ref("delta"),"right":{"sum":[ref("a"),ref("b")]}}
        self.assertTrue(ra._relation(r,{"delta":"99999999999999999999.12345678","a":"99999999999999999999.12345677","b":"0.00000001"}))
    def test_workflow_needs_independent_effect(self):
        c=workflow();next(s for s in c["steps"] if s.get("observation")=="detail")["surface"]="selected"
        with self.assertRaises(ValueError):self.suite(c)
    def test_workflow_needs_change_and_restore(self):
        for k in ("changed","restore"):
            c=workflow();c["controls"]=[r for r in c["controls"] if r["id"]!=k]
            with self.assertRaises(ValueError):self.suite(c)
    def test_workflow_measurement_requires_visibility(self):
        c=workflow();c["steps"][0].pop("require_visible")
        with self.assertRaises(ValueError):self.suite(c)
    def test_no_execution_without_authorization(self):
        s=self.suite(workflow());m=mapping(self.task(A,s))
        with patch.object(ra,"run_role_workflow",side_effect=AssertionError("must not execute")):
            r=ra.evaluate_role_suite(A,s,m)
        self.assertEqual(r["cases"][0]["status"],"UNOBSERVED")
    def test_runtime_fixture_relations_change_and_restore(self):
        s=self.suite(workflow());m=mapping(self.task(A,s))
        for correct in (False,True):
            with patch.object(ra,"run_role_workflow",side_effect=lambda h,c,b,**kw:receipt(h,c,b,correct=correct)):
                r=ra.evaluate_role_suite(A,s,m,authorized=True)
            self.assertEqual(r["cases"][0]["status"],"PASS" if correct else "FAIL")
    def test_incomplete_runtime_is_not_failure(self):
        s=self.suite(workflow());m=mapping(self.task(A,s))
        for kw in ({"status":"PARTIAL"},{"controls":False},{"level":"SIMULATED_EVENT"},{"level":"HOST_OBSERVATION"}):
            with patch.object(ra,"run_role_workflow",side_effect=lambda h,c,b,**opts:receipt(h,c,b,**kw)):
                r=ra.evaluate_role_suite(A,s,m,authorized=True)
            self.assertEqual(r["cases"][0]["status"],"UNOBSERVED")
    def test_browser_unavailable_unknown(self):
        s=self.suite(workflow());m=mapping(self.task(A,s))
        with patch.object(ra,"run_role_workflow",return_value={"status":"UNAVAILABLE","reason":"fixture","trial":None}):
            r=ra.evaluate_role_suite(A,s,m,authorized=True)
        self.assertEqual(r["cases"][0]["status"],"UNOBSERVED")
    def test_source_role_repair_no_oracle_values_exposed(self):
        s=ar.prepare_refinement(plan=self.plan,role_cases=[source_case(),workflow()])
        s=submit(s,A,role_binding_provider=mapping)
        req=ar.next_refinement_request(s)
        self.assertIn("missing_role_intent",req["findings"][0]["detail"])
        self.assertNotIn("scope_span",json.dumps(req["findings"]))
        s=submit(s,B,role_binding_provider=mapping)
        self.assertTrue(s["attempts"][-1]["accepted"])
        self.assertIn("ROLE_ACCEPTANCE:outcome-role",s["attempts"][-1]["comparison"]["resolved"])
        q=qualification_report(s)
        self.assertEqual(q["first"]["lanes"]["SOURCE_ROLE"]["FAIL"],1)
        self.assertEqual(q["accepted_final"]["lanes"]["SOURCE_ROLE"]["PASS"],1)
        self.assertEqual(q["qualification_gate"],"PENDING_RUNTIME_OR_BINDING_EVIDENCE")
        self.assertFalse(q["legacy_suite_selectors_exposed"])
    def test_role_runtime_fix_fixture(self):
        s=ar.prepare_refinement(plan=self.plan,role_cases=[workflow()])
        with patch.object(ra,"run_role_workflow",side_effect=lambda h,c,b,**kw:receipt(h,c,b,correct="fixed" in h)):
            s=submit(s,A,role_binding_provider=mapping,execution_authorizer=lambda h,s:True)
            s=submit(s,A+"<!-- fixed -->",role_binding_provider=mapping,execution_authorizer=lambda h,s:True)
        self.assertTrue(s["attempts"][-1]["accepted"])
        self.assertEqual(qualification_report(s)["qualification_gate"],"LOCAL_DECLARED_SCOPE_OBSERVED_PASS")
    def test_role_swapping_blocks_acceptance(self):
        h=A.replace("</main>",'<output id="alternate">Other</output></main>')
        s=ar.prepare_refinement(plan=self.plan,role_cases=[workflow()])
        with patch.object(ra,"run_role_workflow",side_effect=lambda h,c,b,**kw:receipt(h,c,b,correct="fixed" in h)):
            s=submit(s,h,role_binding_provider=mapping,execution_authorizer=lambda h,s:True)
            s=submit(s,h+"<!-- fixed -->",role_binding_provider=lambda t:mapping(t,swap=True),execution_authorizer=lambda h,s:True)
        self.assertFalse(s["attempts"][-1]["accepted"])
        self.assertIn("ROLE_ACCEPTANCE:identity-link:detail",s["attempts"][-1]["comparison"]["changed_expectations"])
    def test_lost_mapping_blocks_improvement(self):
        s=ar.prepare_refinement(plan=self.plan,role_cases=[source_case(),workflow()])
        with patch.object(ra,"run_role_workflow",side_effect=lambda h,c,b,**kw:receipt(h,c,b,correct=True)):
            s=submit(s,A,role_binding_provider=mapping,execution_authorizer=lambda h,s:True)
            def only_source(t):
                m=mapping(t);m["bindings"]=[r for r in m["bindings"] if r["case_id"]=="outcome-role"];return m
            s=submit(s,B,role_binding_provider=only_source,execution_authorizer=lambda h,s:True)
        self.assertFalse(s["attempts"][-1]["accepted"])
        self.assertIn("ROLE_ACCEPTANCE:identity-link",s["attempts"][-1]["comparison"]["lost_observations"])
    def test_roundtrip_session(self):
        s=ar.prepare_refinement(plan=self.plan,role_cases=[source_case()])
        s=submit(s,A,role_binding_provider=mapping)
        s=submit(json.loads(json.dumps(s)),B,role_binding_provider=mapping)
        self.assertEqual(ar.refinement_result(s)["html"],B)
    def test_qualification_no_runtime_not_pass(self):
        s=ar.prepare_refinement(plan=self.plan,role_cases=[source_case()])
        s=submit(s,B,role_binding_provider=mapping)
        self.assertEqual(qualification_report(s)["qualification_gate"],"PENDING_RUNTIME_OR_BINDING_EVIDENCE")
    def test_foreign_trial_rejected(self):
        s=self.suite(workflow());m=mapping(self.task(A,s))
        def bad(h,c,b,**kw):
            c=copy.deepcopy(c);c["source_sha256"]="incorrect";c=ra._seal({k:v for k,v in c.items() if k!="contract_sha256"},"contract_sha256")
            return receipt(h,c,b)
        with patch.object(ra,"run_role_workflow",side_effect=bad),self.assertRaises(ValueError):
            ra.evaluate_role_suite(A,s,m,authorized=True)

if __name__=="__main__":unittest.main()
