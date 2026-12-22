import unittest
from copy import deepcopy
from frontreviewer.consequence_reasoning import (
    graph_from_mapping,graph_from_inventory,graph_from_specification,analyze_consequences,consequence_handoff,
)
from frontreviewer.specification_completion import complete_specification,build_specification_prompt,generation_handoff
from frontreviewer.html_extractor import extract_html
from frontreviewer.html_review import review_html
from test_functional_completion import model_html

SOURCE="Records form a collection; the selected record controls the draft, and approved drafts can create archived reports."
ANCHOR={"start":0,"end":len(SOURCE),"quote":SOURCE}
def node(id,owner=None,scope="a",caps=None):
    return {"id":id,"scope":scope,"owner":owner or id,"label":id,"capabilities":caps or {},"evidence":ANCHOR}
def edge(id,a,b,relation,dep=None):
    return {"id":id,"source":a,"target":b,"relation":relation,"evidence":ANCHOR,"conditional_dependency":dep}
def scenario(id,n,impact):
    return {"id":id,"node":n,"impact":impact,"description":"Potential relevant change","evidence":ANCHOR}
def graph(nodes,edges,scenarios):
    return graph_from_mapping(SOURCE,{"nodes":nodes,"edges":edges,"scenarios":scenarios})
def req(report,cap,target=None):
    return next(r for r in report["requirements"] if r["capability"]==cap and (target is None or r["target"]==target))

class ConsequenceTests(unittest.TestCase):
    def test_generic_three_screen_closure(self):
        g=graph([node("records"),node("selection"),node("draft"),node("publish")],
                [edge("a","records","selection","identity_reference"),edge("b","selection","draft","derived_value"),edge("c","draft","publish","requires_valid_state")],
                [scenario("change","records","identity_may_change")])
        r=analyze_consequences(g)
        self.assertEqual(r["max_depth"],3)
        self.assertEqual(r["closure_status"],"FIXED_POINT")
        self.assertEqual(req(r,"revalidate_prerequisite")["owner"],"publish")
        path=next(x["traces"][0]["path"] for x in r["scenarios"][0]["requirements"] if x["capability"]=="revalidate_prerequisite")
        self.assertEqual(path,["a","b","c"])
    def test_draft_change_stops_at_boundary(self):
        r=analyze_consequences(graph([node("draft"),node("published")],[edge("a","draft","published","derived_value")],[scenario("cancel","draft","draft_only_change")]))
        self.assertEqual(r["requirements"],[])
        self.assertEqual(r["max_depth"],0)
    def test_value_change_does_not_invalidate_identity_reference(self):
        r=analyze_consequences(graph([node("record"),node("selection")],[edge("a","record","selection","identity_reference")],[scenario("change","record","value_may_change")]))
        self.assertEqual(r["requirements"],[])
    def test_result_history_provenance_not_destructive(self):
        r=analyze_consequences(graph([node("input"),node("result"),node("history")],[edge("a","input","result","result_provenance"),edge("b","result","history","state_projection")],[scenario("change","input","value_may_change")]))
        self.assertIn("prior results",req(r,"bind_result_revision")["proposal"].lower())
        self.assertEqual(r["max_depth"],2)
    def test_no_navigation_relation(self):
        with self.assertRaises(ValueError):graph([node("a"),node("b")],[edge("nav","a","b","navigation")],[scenario("change","a","value_may_change")])
    def test_projection_does_not_mutate_authoritative_state(self):
        r=analyze_consequences(graph([node("record"),node("display"),node("published")],[edge("view","record","display","state_projection"),edge("bad","display","published","derived_value")],[scenario("change","record","value_may_change")]))
        self.assertEqual(r["max_depth"],1)
        self.assertEqual({r["capability"] for r in r["requirements"]},{"refresh_or_label_projection"})
    def test_independent_scopes_not_pooled(self):
        with self.assertRaises(ValueError):graph([node("a"),node("b",scope="b")],[edge("bad","a","b","derived_value")],[scenario("change","a","value_may_change")])
    def test_cycle_terminates(self):
        r=analyze_consequences(graph([node("a"),node("b")],[edge("ab","a","b","derived_value"),edge("ba","b","a","derived_value")],[scenario("change","a","value_may_change")]))
        self.assertEqual(len(r["scenarios"][0]["impacts"]),2)
        self.assertTrue(any(t["revisited_state"] for t in r["scenarios"][0]["transitions"]))
        self.assertEqual(r["closure_status"],"FIXED_POINT")
    def test_diamond_preserves_conditional_alternatives(self):
        g=graph([node(x) for x in ("a","b","c","d","gate")],
                [edge("ab","a","b","derived_value","Contract one"),edge("ac","a","c","derived_value"),
                 edge("bd","b","d","derived_value"),edge("cd","c","d","derived_value"),edge("gate","d","gate","requires_valid_state")],
                [scenario("change","a","value_may_change")])
        r=analyze_consequences(g);d=req(r,"revalidate_prerequisite")
        self.assertTrue(d["has_unconditional_path"])
        self.assertIn([],d["dependency_alternatives"])
        self.assertIn(["Contract one"],d["dependency_alternatives"])
    def test_two_conditional_branches_not_collapsed(self):
        g=graph([node(x) for x in ("a","b","c","d","gate")],
                [edge("ab","a","b","derived_value","Contract one"),edge("ac","a","c","derived_value","Contract two"),
                 edge("bd","b","d","derived_value"),edge("cd","c","d","derived_value"),edge("gate","d","gate","requires_valid_state")],
                [scenario("change","a","value_may_change")])
        d=req(analyze_consequences(g),"revalidate_prerequisite")
        self.assertFalse(d["has_unconditional_path"])
        self.assertIn(["Contract one"],d["dependency_alternatives"])
        self.assertIn(["Contract two"],d["dependency_alternatives"])
    def test_capacity_change_gate(self):
        r=analyze_consequences(graph([node("pool"),node("plan"),node("commit")],
          [edge("a","pool","plan","capacity_allocation","Actual capacity policy"),edge("b","plan","commit","requires_valid_state")],[scenario("resize","pool","capacity_may_change")]))
        self.assertEqual(req(r,"revalidate_shared_allocation")["conditional_dependencies"],["Actual capacity policy"])
        self.assertIn("Actual capacity policy",req(r,"explain_prerequisite")["conditional_dependencies"])
    def test_permission_changed_not_claimed_authorized(self):
        r=analyze_consequences(graph([node("rights"),node("action")],[edge("perm","rights","action","permission_scope","Actual role policy")],[scenario("change","rights","permission_may_change")]))
        self.assertIn("not an authorization boundary",req(r,"recheck_authority")["proposal"])
    def test_declared_capability_not_duplicate(self):
        r=analyze_consequences(graph([node("a"),node("b",caps={"reconcile_identity":"Uses record key."})],[edge("a","a","b","identity_reference")],[scenario("change","a","identity_may_change")]))
        self.assertEqual(req(r,"reconcile_identity")["status"],"DECLARED_NEEDS_RUNTIME_VERIFICATION")
    def test_invalid_source_anchor(self):
        n=node("a");n["evidence"]={**ANCHOR,"quote":"invented"}
        with self.assertRaises(ValueError):graph([n],[],[])
    def test_modified_graph_rejected(self):
        g=graph([node("a")],[],[]);g["nodes"][0]["owner"]="unrelated"
        with self.assertRaises(ValueError):analyze_consequences(g)
    def test_duplicate_scenarios_rejected(self):
        with self.assertRaises(ValueError):graph([node("a")],[],[scenario("same","a","value_may_change"),scenario("same","a","identity_may_change")])
    def test_graph_binding_to_brief(self):
        g=graph([node("a"),node("b")],[edge("e","a","b","derived_value")],[scenario("s","a","value_may_change")])
        with self.assertRaises(ValueError):complete_specification("Different brief",consequence_graph=g)
        p=complete_specification(SOURCE,consequence_graph=g)
        self.assertIn("CROSS-STATE CONSEQUENCES",build_specification_prompt(p)["prompt"])
        self.assertTrue(generation_handoff(p)["consequence_requirements"])
    def test_sparse_batch_automatically_adds_two_hops(self):
        p=complete_specification("Sweep 실행 화면 만들어줘")
        r=p["consequence_reasoning"]
        self.assertEqual(r["source_kind"],"PROVISIONAL_SPECIFICATION_ADAPTER")
        self.assertEqual(r["max_depth"],2)
        self.assertEqual(req(r,"explain_prerequisite")["status"],"PROVISIONAL_CAPABILITY")
        self.assertTrue(req(r,"explain_prerequisite")["conditional_dependencies"])
    def test_sparse_collection_consequences_not_resource(self):
        r=complete_specification("재고 관리 화면 만들어줘")["consequence_reasoning"]
        self.assertEqual(r["max_depth"],2)
        self.assertEqual({r["capability"] for r in r["requirements"]},{"reconcile_identity","refresh_or_label_projection"})
    def test_no_goal_no_supported_dependency(self):
        r=complete_specification("front-end 시안 만들어줘")["consequence_reasoning"]
        self.assertEqual(r["status"],"NO_SUPPORTED_DEPENDENCY_EVIDENCE")
        self.assertEqual(r["release_gate"],"INCOMPLETE_RUNTIME_VERIFICATION")
    def test_existing_declared_workflow_no_navigation_dependency(self):
        r=review_html(model_html())["consequence_reasoning"]
        self.assertEqual(r["source_kind"],"DECLARED_WORKFLOW_ADAPTER")
        self.assertTrue(any(d["capability"]=="reconcile_identity" for d in r["requirements"]))
        self.assertFalse(any(d["capability"]=="revalidate_prerequisite" for d in r["requirements"]))
    def test_unlinked_single_no_inference(self):
        for kw in ({"linked":False},{"collection":False}):
            inv=extract_html(model_html(**kw))
            r=analyze_consequences(graph_from_inventory(inv))
            self.assertEqual(r["status"],"NO_SUPPORTED_DEPENDENCY_EVIDENCE")
    def test_actual_same_owner_multiple_requirements_not_merged(self):
        g=graph([node("a"),node("b",owner="screen"),node("c",owner="screen")],
                [edge("b","a","b","identity_reference"),edge("c","a","c","identity_reference")],[scenario("change","a","identity_may_change")])
        r=analyze_consequences(g)
        self.assertEqual(len(r["requirements"]),2)
        self.assertEqual({d["target"] for d in r["requirements"]},{"b","c"})
    def test_handoff_has_no_runtime_claim(self):
        r=complete_specification("Sweep execution page")["consequence_reasoning"]
        self.assertEqual(r["release_gate"],"INCOMPLETE_RUNTIME_VERIFICATION")
        self.assertIn("never guess",consequence_handoff(r)["instruction"])
