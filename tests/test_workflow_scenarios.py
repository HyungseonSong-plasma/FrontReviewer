import copy,unittest
from frontreviewer.workflow_scenarios import value_vectors,generate_scenarios,execute_scenarios,declaration_from_model
from frontreviewer.html_review import review_html

DECL={"scope":"TEST_FIXTURE_STATE","source_sha256":"a"*64,"intent_source":"Fixture record editor contract",
      "entity_scoped":True,"explicit_commit":True,"discard_available":True,"switch_entity":True,
      "independent_permissions":True,"validate_before_commit":True,
      "fields":{"count":{"kind":"number","min":1,"integer":True}}}

def drive(steps,*,fault=None):
    records={"a":{"count":2},"b":{"count":7}}
    drafts={};active="a"
    perms={"a":{"origin":"catalog","edit":True,"delete":False},"b":{"origin":"local","edit":True,"delete":True}}
    def read():
        return copy.deepcopy({"records":records,"selected":active,"draft":drafts.get(active,records[active]),"permissions":perms,
                              "edit_available":not(fault=="permission" and active=="a"),"independent_edit_precondition":True})
    trace=[read()]
    for step in steps:
        op=step["op"]
        if op=="select":
            if fault=="lost_draft":drafts.pop(active,None)
            active=step["record"]
        elif op=="edit":
            if fault!="blocked_edit":
                drafts[active]={**records[active],step["field"]:step["value"]}
                if fault=="leak":records[active].update(drafts[active])
        elif op=="commit":
            d=drafts.get(active,records[active])
            if fault=="invalid" or isinstance(d["count"],(int,float)) and d["count"]>=1 and d["count"]==int(d["count"]):
                records[active].update(d);drafts.pop(active,None)
                if fault=="scope":records["b" if active=="a" else "a"]["count"]=99
        elif op=="discard":
            if fault=="dismiss":records[active].update(drafts.get(active,{}))
            drafts.pop(active,None)
        trace.append(read())
    return trace

class WorkflowScenarios(unittest.TestCase):
    def run_fault(self,fault=None):
        return execute_scenarios(DECL,lambda steps:drive(steps,fault=fault))
    def test_good_state(self):
        r=self.run_fault()
        self.assertGreater(r["counts"]["pass"],15)
        self.assertNotIn("mismatch",r["counts"])
    def test_value_gate_counterexamples(self):
        r=self.run_fault("invalid")
        self.assertEqual({x["property"] for x in r["results"] if x["status"]=="mismatch"},{"value_gate"})
    def test_permission_without_origin_inference(self):
        r=self.run_fault("permission")
        self.assertEqual({x["property"] for x in r["results"] if x["status"]=="mismatch"},{"edit_availability"})
    def test_dismiss_counterexample(self):
        r=self.run_fault("dismiss")
        self.assertEqual({x["property"] for x in r["results"] if x["status"]=="mismatch"},{"dismiss"})
    def test_draft_navigation_counterexample(self):
        r=self.run_fault("lost_draft")
        self.assertIn("draft_navigation",{x["property"] for x in r["results"] if x["status"]=="mismatch"})
    def test_upstream_leak_blocks_other_attribution(self):
        r=self.run_fault("leak")
        self.assertEqual({x["property"] for x in r["results"] if x["status"]=="mismatch"},{"draft"})
        self.assertGreater(r["counts"]["unobserved"],0)
    def test_blocked_edit_abstains(self):
        r=self.run_fault("blocked_edit")
        self.assertNotIn("mismatch",r["counts"])
        self.assertGreater(r["counts"]["unobserved"],0)
    def test_driver_never_receives_expected_answer(self):
        def driver(steps):
            for x in steps:self.assertNotIn("expected",x);self.assertNotIn("property",x)
            return drive(steps)
        execute_scenarios(DECL,driver)
    def test_limit_deterministic(self):
        a=generate_scenarios(DECL,drive([])[0],limit=3);b=generate_scenarios(DECL,drive([])[0],limit=3)
        self.assertEqual(a,b);self.assertEqual(len(a["scenarios"]),3);self.assertGreater(len(a["deferred"]),0)
    def test_value_vectors_validated(self):
        v,invalid=value_vectors({"kind":"number","min":1,"integer":True},3)
        self.assertEqual(v,4);self.assertIn("below_min",{x["case"] for x in invalid})
    def test_model_excludes_conditional_and_sweep_fields(self):
        model={"source":{"source_sha256":"b"*64},"contexts":[{"id":"c","required_fields":["x","y","z"],"validate_values":True,"field_conditions":{"y":{}},"sweep_fields":["z"]}],
               "field_schemas":{k:{"kind":"number"} for k in ("x","y","z")}}
        d=declaration_from_model(model,"c",supported_fields=["x","y","z"],capabilities=DECL)
        self.assertEqual(set(d["fields"]),{"x"});self.assertEqual(d["source_sha256"],"b"*64)
    def test_missing_intent_rejected(self):
        with self.assertRaises(ValueError):generate_scenarios(dict(DECL,intent_source=""),drive([])[0])
    def test_no_false_workflow_inference(self):
        r=review_html('<section><label>Count<input type="number" min="1"></label><button>Save</button><button>Discard</button></section>')
        statuses=r["scenario_plan"]["counts"]
        self.assertEqual(statuses["NEEDS_INTENT"],2)
        self.assertEqual(statuses["NEEDS_BROWSER_ADAPTER"],1)
        self.assertNotIn("draft", {x["property"] for x in r["selected_audit"]["requirements"]})
    def test_table_plan_scoped(self):
        r=review_html('<table><tr aria-selected="false"><td>A</td></tr><tr><td>B</td></tr></table>')
        p=r["scenario_plan"]
        self.assertEqual(p["counts"]["BROWSER_PROBE_CANDIDATE"],2)
        self.assertEqual({x["property"] for x in p["scenarios"]},{"selection_target","keyboard_selection"})
    def test_hidden_native_constraint_is_conditional(self):
        r=review_html('<form hidden><label>Person<input required></label></form>')
        c=r["scenario_plan"]["scenarios"][0]
        self.assertTrue(c["hidden_by_markup"]);self.assertEqual(c["status"],"NEEDS_BROWSER_ADAPTER")

if __name__=="__main__":unittest.main()
