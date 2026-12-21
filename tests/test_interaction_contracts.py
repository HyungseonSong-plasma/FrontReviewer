import json
import unittest
from pathlib import Path
from frontreviewer import derive, synthesize, verify, ModelError

class InteractionContracts(unittest.TestCase):
    def setUp(self):
        self.model=json.loads((Path(__file__).parents[1]/"examples/synthetic.json").read_text())
        self.model["presentation"]={
            "dialogs":{"editor":{"goal":"Confirm record update","content_profile":"variable",
                                "actions":[{"id":"commit","intent":"commit"},{"id":"cancel","intent":"dismiss"}]}},
            "tables":{"records":{"goal":"Edit records","columns":[
                {"id":"name","label":"Name","identity":True},
                {"id":"weight","label":"Weight","editable":True},
                {"id":"origin","label":"Origin","decision_relevant":False},
                {"id":"warning","label":"Warning","decision_relevant":True}]}},
            "forms":{"measure":{"goal":"Set comparable measurements","fields":["window","weight_a"]}},
            "configurations":{"advanced":{"goal":"Edit advanced engine settings","evidence_status":"missing","fields":["window"]}}
        }
        self.design=synthesize(self.model)
    def node(self,id):
        return self.design["presentation"]["nodes"][id]
    def report(self):
        return verify(self.model,self.design,{"single":{"weight_a":70,"weight_b":30}})
    def test_all_direction_edges(self):
        self.assertEqual(self.node("dialog:editor")["resize_edges"],["n","ne","e","se","s","sw","w","nw"])
    def test_one_corner_resize_fails(self):
        self.node("dialog:editor")["resize_edges"]=["se"]
        self.assertEqual(self.report()["gate"],"blocked")
    def test_primary_commit_in_dialog(self):
        self.assertEqual(self.node("dialog:editor")["action_tokens"],[{"id":"commit","token":"primary"},{"id":"cancel","token":"secondary"}])
    def test_wrong_dialog_action_token_fails(self):
        self.node("dialog:editor")["action_tokens"][0]["token"]="secondary"
        self.assertEqual(self.report()["gate"],"blocked")
    def test_two_primary_commits_invalid(self):
        self.model["presentation"]["dialogs"]["editor"]["actions"][1]["intent"]="commit"
        with self.assertRaises(ModelError):derive(self.model)
    def test_only_useful_columns(self):
        self.assertEqual(self.node("table:records")["visible_columns"],["name","weight","warning"])
    def test_redundant_column_fails(self):
        self.node("table:records")["visible_columns"].append("origin")
        self.assertEqual(self.report()["gate"],"blocked")
    def test_provenance_retained_when_decision_relevant(self):
        self.model["presentation"]["tables"]["records"]["columns"][2]["decision_relevant"]=True
        self.assertIn("origin",synthesize(self.model)["presentation"]["nodes"]["table:records"]["visible_columns"])
    def test_form_uses_leading_shared_anchor(self):
        self.assertEqual(self.node("form:measure")["input_anchor"],"leading")
        self.assertEqual(self.node("form:measure")["columns"],"shared")
    def test_trailing_alignment_fails(self):
        self.node("form:measure")["input_anchor"]="trailing"
        self.assertEqual(self.report()["gate"],"blocked")
    def test_missing_evidence_prevents_apply(self):
        self.assertEqual(self.node("configuration:advanced")["editable_fields"],[])
        self.assertFalse(self.node("configuration:advanced")["may_apply"])
        self.assertEqual(self.report()["gate"],"conditional")
    def test_unverified_configuration_enabled_fails(self):
        self.node("configuration:advanced")["may_apply"]=True
        self.assertEqual(self.report()["gate"],"blocked")
    def test_verified_source_allows_fields(self):
        spec=self.model["presentation"]["configurations"]["advanced"]
        spec.update(evidence_status="verified",source="Fictional implementation spec")
        self.design=synthesize(self.model)
        self.assertEqual(self.node("configuration:advanced")["editable_fields"],["window"])
        self.assertTrue(self.node("configuration:advanced")["may_apply"])
        self.assertEqual(self.report()["gate"],"semantic_pass")
    def test_missing_source_not_verified(self):
        self.model["presentation"]["configurations"]["advanced"]["evidence_status"]="verified"
        with self.assertRaises(ModelError):derive(self.model)

if __name__=="__main__":unittest.main()
