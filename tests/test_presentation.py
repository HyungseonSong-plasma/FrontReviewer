import json
import unittest
from pathlib import Path
from frontreviewer import derive, synthesize, verify, ModelError

class PresentationTests(unittest.TestCase):
    def setUp(self):
        self.model = json.loads((Path(__file__).parents[1]/"examples/synthetic.json").read_text())
        self.model["fields"]["item_catalog"]={"label":"Saved items","source":"record_store","kind":"collection","evidence":"Fictional product contract"}
        self.model["fields"]["duration"]={"label":"Duration","source":"record_store","kind":"number","unit":"min","evidence":"Fictional product contract"}
        self.model["presentation"]={
            "dialogs":{
                "rename":{"goal":"Name an item","content_profile":"compact"},
                "settings":{"goal":"Inspect an extensible property set","content_profile":"variable"},
                "confirm":{"goal":"Confirm changes","content_profile":"compact","user_resize":True},
            },
            "copy":{
                "instruction":{"text":"Choose a filename.","purpose":"instruction","audience":"user","context":"rename"},
                "debug":{"text":"Temporary helper string.","purpose":"scaffolding","audience":"developer","context":"rename"},
                "warning":{"text":"The file already exists.","purpose":"warning","audience":"user","context":"rename"},
            },
            "summaries":{"catalog":{"collection":"item_catalog","goal":"Choose item by duration","decision_fields":["duration"]}}
        }
        self.design=synthesize(self.model)

    def node(self, name):
        return self.design["presentation"]["nodes"][name]

    def report(self):
        return verify(self.model,self.design,{"single":{"weight_a":70,"weight_b":30}})

    def test_projection_passes(self):
        self.assertEqual(self.report()["gate"],"semantic_pass")

    def test_compact_dialog_not_forced_resize(self):
        self.assertFalse(self.node("dialog:rename")["resizable"])
        self.assertEqual(self.node("dialog:rename")["initial_size"],"content")

    def test_dynamic_dialog_is_resizable(self):
        self.assertTrue(self.node("dialog:settings")["resizable"])

    def test_resize_preference_overrides_compact(self):
        self.assertTrue(self.node("dialog:confirm")["resizable"])

    def test_fixed_large_dialog_fails(self):
        self.node("dialog:rename")["initial_size"]="fixed_large"
        self.assertEqual(self.report()["gate"],"blocked")

    def test_overflow_blocked(self):
        self.node("dialog:settings")["viewport_constrained"]=False
        self.assertEqual(self.report()["gate"],"blocked")

    def test_resize_omission_blocked(self):
        self.node("dialog:settings")["resizable"]=False
        self.assertEqual(self.report()["gate"],"blocked")

    def test_internal_copy_hidden_but_warning_retained(self):
        self.assertFalse(self.node("copy:debug")["visible"])
        self.assertTrue(self.node("copy:warning")["visible"])

    def test_scaffold_visible_fails(self):
        self.node("copy:debug")["visible"]=True
        self.assertEqual(self.report()["gate"],"blocked")

    def test_warning_hidden_fails(self):
        self.node("copy:warning")["visible"]=False
        self.assertEqual(self.report()["gate"],"blocked")

    def test_summary_bound_to_record_with_unit(self):
        self.assertEqual(self.node("summary:catalog")["decision_bindings"],
                         [{"ref":"duration","label":"Duration","unit":"min","binding":"record"}])

    def test_summary_not_bound_to_global_config(self):
        self.node("summary:catalog")["decision_bindings"][0]["binding"]="global"
        self.assertEqual(self.report()["gate"],"blocked")

    def test_summary_missing_fact_fails(self):
        self.node("summary:catalog")["decision_bindings"]=[]
        self.assertEqual(self.report()["gate"],"blocked")

    def test_unknown_policy_cannot_fabricate(self):
        self.node("summary:catalog")["unknown_policy"]="invent_default"
        self.assertEqual(self.report()["gate"],"blocked")

    def test_invalid_reference_fails(self):
        self.model["presentation"]["summaries"]["catalog"]["decision_fields"]=["absent"]
        with self.assertRaises(ModelError):
            derive(self.model)

    def test_unmodeled_copy_blocked(self):
        self.design["presentation"]["nodes"]["copy:extra"]={"visible":True}
        self.assertEqual(self.report()["gate"],"blocked")

if __name__=="__main__":
    unittest.main()
