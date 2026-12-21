import copy
import json
import unittest
from pathlib import Path
from frontreviewer import derive, synthesize, verify, ModelError

MODEL = Path(__file__).resolve().parents[1] / "examples/synthetic.json"

class CoreTests(unittest.TestCase):
    def setUp(self):
        self.model=json.loads(MODEL.read_text())
        self.design=synthesize(self.model)
        self.samples={"single":{"weight_a":70,"weight_b":30}}

    def verify(self):
        return verify(self.model,self.design,self.samples)

    def test_baseline(self):
        self.assertEqual(self.verify()["gate"],"semantic_pass")

    def test_unavailable_feature_enabled(self):
        self.design["contexts"]["home"]["nodes"]["action:publish"]["enabled"]=True
        self.assertEqual(self.verify()["gate"],"blocked")

    def test_missing_required_action(self):
        del self.design["contexts"]["home"]["nodes"]["action:open"]
        self.assertEqual(self.verify()["gate"],"blocked")

    def test_inconsistent_style(self):
        self.design["contexts"]["home"]["nodes"]["action:open"]["token"]="custom"
        self.assertEqual(self.verify()["gate"],"blocked")

    def test_sweep_shape_is_derived(self):
        self.assertEqual(self.design["contexts"]["batch"]["nodes"]["field:window"]["parts"],["enabled","start","end","count"])
        self.design["contexts"]["batch"]["nodes"]["field:window"]["parts"]=["value"]
        self.assertEqual(self.verify()["gate"],"blocked")

    def test_context_leak(self):
        self.design["contexts"]["file_mode"]["nodes"]["field:expression"]=self.design["contexts"]["expression_mode"]["nodes"]["field:expression"]
        self.assertEqual(self.verify()["gate"],"blocked")

    def test_wrong_source(self):
        self.design["contexts"]["file_mode"]["nodes"]["field:file"]["source"]="generated"
        self.assertEqual(self.verify()["gate"],"blocked")

    def test_wrong_effect(self):
        self.design["contexts"]["home"]["nodes"]["action:open"]["effect"]="delete"
        self.assertEqual(self.verify()["gate"],"blocked")

    def test_wrong_unit(self):
        self.design["contexts"]["single"]["nodes"]["field:window"]["unit"]="ms"
        self.assertEqual(self.verify()["gate"],"blocked")

    def test_incorrect_sum(self):
        self.samples["single"]["weight_b"]=40
        self.assertEqual(self.verify()["gate"],"blocked")

    def test_absent_sample_not_verified(self):
        self.assertEqual(verify(self.model,self.design)["gate"],"conditional")

    def test_required_unknown_is_blocked(self):
        self.model["operations"]["open"]["availability"]="unknown"
        self.design=synthesize(self.model)
        self.assertEqual(self.verify()["gate"],"blocked")

    def test_optional_unknown_is_conditional(self):
        self.model["operations"]["publish"]["availability"]="unknown"
        self.design=synthesize(self.model)
        self.assertEqual(self.verify()["gate"],"conditional")

    def test_unknown_bounds_not_invented(self):
        del self.model["fields"]["window"]["bounds"]
        self.design=synthesize(self.model)
        self.assertEqual(self.verify()["gate"],"conditional")
        self.assertNotIn("bounds",self.design["contexts"]["batch"]["nodes"]["field:window"])

    def test_invalid_reference(self):
        self.model["contexts"]["single"]["fields"].append("not_declared")
        with self.assertRaises(ModelError): derive(self.model)

    def test_inference_invariant_under_domain_rename(self):
        # A generic principle should survive a complete operation-identity rename.
        self.model["operations"]["archive"]=self.model["operations"].pop("publish")
        self.model["contexts"]["home"]["optional_actions"]=["archive"]
        self.design=synthesize(self.model)
        self.assertFalse(self.design["contexts"]["home"]["nodes"]["action:archive"]["enabled"])
        self.assertEqual(self.verify()["gate"],"semantic_pass")

    def test_trace(self):
        self.assertTrue(all(o.premise and o.principle for o in derive(self.model)))

if __name__ == "__main__": unittest.main()
