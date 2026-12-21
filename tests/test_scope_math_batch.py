import unittest
from frontreviewer.reasoning import audit
class ScopeMathBatchTests(unittest.TestCase):
    def test_origin_composition(self):
        f=[("form",k,v) for k,v in [("source","upstream_decided"),("editor","downstream_record"),("source_modes","catalog_or_manual"),("selection","entity"),("editable","yes")]]
        r=audit(f, [("form","source_selector","present"),("form","record_key","name_only")])
        self.assertEqual({x["property"] for x in r["findings"] if x["status"]=="mismatch"},{"source_selector","record_key"})
        self.assertIn("catalog_readonly_manual_blank",[x["expected"] for x in r["requirements"]])
    def test_upstream_collection(self):
        r=audit([("list","source","upstream_decided"),("list","collection","derived_records")],[])
        self.assertIn("upstream_derived",[x["expected"] for x in r["requirements"]])
    def test_workspace_boundary(self):
        r=audit([("editor","selection","entity"),("editor","editable","yes"),("editor","container","workspace")],[])
        self.assertIn("workspace",[x["expected"] for x in r["requirements"]])
    def test_visual_semantics(self):
        f=[("formula",k,v) for k,v in [("input","expression"),("vocabulary","known_tokens"),("notation","mathematical"),("execution","unverified")]]
        r=audit(f,[("formula","expression_display","plain_text")])
        self.assertIn("rendered_math",[x["expected"] for x in r["requirements"]])
        self.assertIn("separate_draft_and_display",[x["expected"] for x in r["requirements"]])
    def test_batch_independence_and_scope(self):
        f=[("rows",k,v) for k,v in [("selection","multiple"),("operation","batch"),("editor","selected_record"),("collection","related_records"),("record_mutability","mixed")]]
        r=audit(f,[("rows","selector","single_choice")])
        self.assertEqual({x["expected"] for x in r["requirements"]},{"checkbox","active_record_independent","visible_records_only","all_eligible"})
    def test_no_checkboxes_in_exclusive_case(self):
        f=[("range",k,v) for k,v in [("selection","exclusive"),("operation","interval"),("unselected","scalar")]]
        r=audit(f,[])
        self.assertIn("single_choice",[x["expected"] for x in r["requirements"]])
        self.assertNotIn("checkbox",[x["expected"] for x in r["requirements"]])
