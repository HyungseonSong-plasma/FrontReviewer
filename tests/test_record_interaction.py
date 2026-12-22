import unittest
from frontreviewer import infer, audit

def requirements(facts):
    known,_=infer(facts)
    return {(s,p,v) for s,p,v in known if p.startswith("requires:")}

class RecordInteractionTests(unittest.TestCase):
    def test_row_selection_generalizes_to_multiple_products(self):
        facts=[(s,p,v) for s in ("inventory","appointment") for p,v in
               [("interaction","select_record"),("surface","table_row"),
                ("nested_controls","independent"),("availability","conditional")]]
        for s in ("inventory","appointment"):
            for prop,value in [("selection_target","full_noninteractive_row"),
                               ("keyboard_selection","native_or_equivalent"),
                               ("nested_action_isolation","independent_controls"),
                               ("selection_guard","respect_availability")]:
                self.assertIn((s,"requires:"+prop,value),requirements(facts))
    def test_nonselectable_table_and_other_surface_do_not_trigger(self):
        self.assertEqual(requirements([("report","surface","table_row"),
            ("card","interaction","select_record"),("card","surface","card")]),set())
    def test_nested_guard_are_conditional(self):
        r=requirements([("r","interaction","select_record"),("r","surface","table_row")])
        self.assertEqual({p for _,p,_ in r},{"requires:selection_target","requires:keyboard_selection"})
    def test_cancellation_effect_and_derived_duplicate(self):
        facts=[("editor","operation","cancel_uncommitted"),("editor","effect","lifecycle_dependent"),
               ("editor","availability","conditional"),("editor","action_equivalence","same_pending_effect")]
        self.assertEqual(requirements(facts),{
            ("editor","requires:action_label","effect_specific"),
            ("editor","requires:cancel_effect","restore_saved_or_abandon_new"),
            ("editor","requires:cancel_availability","only_applicable"),
            ("editor","requires:duplicate_action","one_clear_action")})
    def test_cancel_without_equivalence_does_not_omit_independent_action(self):
        r=requirements([("editor","operation","cancel_uncommitted"),("editor","effect","lifecycle_dependent"),
                        ("editor","action_equivalence","distinct")])
        self.assertNotIn(("editor","requires:duplicate_action","one_clear_action"),r)
    def test_missing_probe_unobserved_not_certified(self):
        r=audit([("r","interaction","select_record"),("r","surface","table_row")],
                [("r","selection_target","label_only")])
        self.assertEqual({x["status"] for x in r["findings"]},{"mismatch","unobserved"})
