import unittest
from frontreviewer import compare_reference, audit

class ReferenceTests(unittest.TestCase):
    def test_structure_and_authorized_change(self):
        result=compare_reference({"a":{"parent":"root","kind":"tree"},"b":{"parent":"root","role":"read"}},
                                 {"a":{"parent":"root","kind":"list"},"b":{"parent":"root","role":"edit"}},
                                 {"b":{"role":"edit"}})
        self.assertEqual(len(result["findings"]),1)
        self.assertEqual(result["findings"][0]["element"],"a")
    def test_missing_vs_unobserved(self):
        r=compare_reference({"a":{"kind":"list"},"b":{"kind":"plot"},"c":{"kind":"field"}},{"a":None}, {"c":None})
        self.assertEqual([x["status"] for x in r["findings"]],["unobserved","missing"])
    def test_redundancy_preserves_warning(self):
        facts=[(s,k,v) for s,warning in [("a","no"),("b","yes")] for k,v in [("message","helper"),("coverage","complete"),("unique_action_or_warning",warning)]]
        r=audit(facts,[])
        self.assertEqual([x["subject"] for x in r["requirements"]],["a"])
    def test_expression_propagation(self):
        facts=[(s,k,v) for s in ["editor1","editor2"] for k,v in [("input","expression"),("vocabulary","known_tokens"),("execution","unverified")]]
        r=audit(facts,[])
        self.assertEqual(len(r["requirements"]),4)
    def test_entity_variant_composition(self):
        facts=[("editor",k,v) for k,v in [("selection","entity"),("selection","mode"),("editable","yes"),("editor","mode_dependent")]]
        r=audit(facts,[("editor","mode_state","global")])
        f=next(x for x in r["findings"] if x["property"]=="mode_state")
        self.assertEqual(f["status"],"mismatch")
        self.assertEqual(f["proof"]["premises"][0]["rule"],"P.entity_variant")
    def test_stale_record(self):
        f=[("table","selection","entity"),("table","collection","related_records"),("table","editor","selected_record")]
        r=audit(f,[("table","record_selection","hidden")])
        self.assertIn("mismatch",[x["status"] for x in r["findings"]])
    def test_spatial_representation(self):
        f=[("preview","visual","placeholder"),("preview","dimensionality","3d"),("preview","representation_goal","spatial_structure")]
        r=audit(f,[("preview","representation","flat_symbol")])
        self.assertEqual(r["findings"][0]["expected"],"spatial_geometry")
