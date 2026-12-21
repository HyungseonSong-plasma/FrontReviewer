import shutil
import unittest
from frontreviewer.runtime_probe import compare_probe_outputs, run_probes, same_json_value
from frontreviewer import audit

class ProbeTests(unittest.TestCase):
    def test_typed_comparison(self):
        self.assertTrue(same_json_value({"observed":100.0},{"observed":100}))
        self.assertFalse(same_json_value({"observed":True},{"observed":1}))
        self.assertFalse(same_json_value([],{}))
        out=compare_probe_outputs([{"name":"A"}],[True],[1])
        self.assertEqual(out["mismatch_count"],1)
        with self.assertRaises(ValueError):compare_probe_outputs([{"name":"A"}],[],[1])
    @unittest.skipUnless(shutil.which("node"),"Node required for differential execution")
    def test_real_runtimes_consistent_integer(self):
        cases=[{"name":"unsafe count","kind":"value","value":"9007199254740993","schema":{"kind":"number","integer":True}},
               {"name":"ordinary count","kind":"value","value":"3","schema":{"kind":"number","integer":True}}]
        self.assertEqual(run_probes(cases)["mismatch_count"],0)
    def test_generalized_review_rules(self):
        facts=[("grid","input","range_endpoints"),("grid","increment","discrete_step"),
               ("create","operation","create_and_select"),("create","collection","filtered_records"),
               ("delete","operation","delete_and_reselect"),("delete","collection","filtered_records"),
               ("editor","editor","selected_record"),("editor","collection","filtered_records"),("editor","operation","commit_configuration"),
               ("key","identity","user_text"),("key","storage","keyed_records"),
               ("error","input","editable_values"),("error","commit","explicit"),
               ("parity","contract","shared"),("parity","execution","multiple_runtimes"),
               ("guard","operation","guarded_mutation"),("guard","precondition","known_before_action")]
        requirements={(r["subject"],r["property"],r["expected"]) for r in audit(facts,[])["requirements"]}
        for x in [("grid","step_precision","grid_aligned_state_and_display"),
                  ("create","created_selection","visible_or_explained"),
                  ("delete","replacement_selection","visible_or_explained"),
                  ("editor","commit_target_visibility","visible_owner"),
                  ("key","key_policy","own_record_or_explicit_rejection"),
                  ("error","error_location","persistent_field_or_group"),
                  ("parity","validation_parity","same_issue_set"),
                  ("guard","blocked_action","disabled_or_explained_before_attempt")]:
            self.assertIn(x,requirements)
        self.assertNotIn(("delete","created_selection","visible_or_explained"),requirements)
