import unittest
from frontreviewer.reasoning import audit

def expect(facts,property):
    return {r["expected"] for r in audit([("subject",p,v) for p,v in facts],[])["requirements"] if r["property"]==property}

class GeneralizedPrinciplesTests(unittest.TestCase):
    def test_exact_calendar_strict_scope(self):
        f=[("value_kind","calendar_date"),("operation","commit_configuration"),("input","editable_values")]
        self.assertEqual(expect(f,"calendar_validation"),{"exact_existing_date"})
        for i in range(len(f)):
            self.assertFalse(expect(f[:i]+f[i+1:],"calendar_validation"))
        self.assertFalse(expect([("value_kind","timestamp"),*f[1:]],"calendar_validation"))

    def test_independent_transaction_error_scope(self):
        f=[("transactions","independent_forms"),("feedback","validation_errors")]
        self.assertEqual(expect(f,"error_scope"),{"responsible_transaction"})
        for i in range(len(f)):self.assertFalse(expect(f[:i]+f[i+1:],"error_scope"))
        self.assertFalse(expect([("transactions","single_form"),f[1]],"error_scope"))

    def test_filtered_commit_composition(self):
        f=[("editor","selected_record"),("collection","filtered_records"),("operation","commit_configuration"),("mutation","can_change_filter_membership")]
        self.assertEqual(expect(f,"post_commit_selection"),{"visible_or_explained"})
        for i in range(len(f)):self.assertFalse(expect(f[:i]+f[i+1:],"post_commit_selection"))
        self.assertFalse(expect([*f[:3],("mutation","does_not_change_membership")],"post_commit_selection"))
