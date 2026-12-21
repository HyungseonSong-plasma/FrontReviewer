import unittest
from frontreviewer import audit

class HierarchyInferenceTests(unittest.TestCase):
    def test_composition_and_provenance(self):
        facts=[("graph",k,v) for k,v in [
            ("source","upstream_decided"),("collection","derived_records"),("relation_model","hierarchy"),
            ("root_set","variable"),("reference","provided"),("source_modes","catalog_or_manual")]]
        req={q["property"]:q["expected"] for q in audit(facts,[])["requirements"]}
        self.assertEqual(req["hierarchy_renderer"],"single_graph")
        self.assertEqual(req["layout_stability"],"preserve_unaffected_anchors")
        self.assertEqual(req["collision_policy"],"disambiguate_or_reject")
        self.assertEqual(req["metadata_source"],"origin_aware")
        self.assertEqual(req["node_coverage"],"all_reachable_once")
    def test_provenance_expands_to_other_view(self):
        facts=[("list",k,v) for k,v in [("source","upstream_decided"),("collection","derived_records"),("source_modes","catalog_or_manual")]]
        req={q["property"]:q["expected"] for q in audit(facts,[])["requirements"]}
        self.assertEqual(req["metadata_source"],"origin_aware")
        self.assertNotIn("hierarchy_renderer",req)
    def test_in_place_input(self):
        facts=[("input", "input_identity","same_field"),("input","input_variants","choice_or_custom_text")]
        req={q["property"]:q["expected"] for q in audit(facts,[])["requirements"]}
        self.assertEqual(req,{"editor_slot":"same_cell","editor_count":"one_active","editor_focus":"focus_replacement","mode_return":"available"})
    def test_table_feedback(self):
        facts=[("table","selection","multiple"),("table","operation","batch"),("table","summary","selection_count"),("table","surface","table")]
        req={q["property"]:q["expected"] for q in audit(facts,[])["requirements"]}
        self.assertEqual(req["summary_placement"],"table_footer")
        self.assertEqual(req["toolbar_stability"],"actions_only")
