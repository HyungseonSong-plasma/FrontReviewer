import unittest
from frontreviewer import infer, audit, compose_rules

class ReasoningTests(unittest.TestCase):
    def test_chain_and_scope(self):
        facts = [(s,p,v) for s in ("profile","document") for p,v in
                 [("editable","yes"),("commit","explicit"),("dismiss","available")]]
        facts += [("viewer","dismiss","available")]
        result = audit(facts, [("profile","draft","shared")])
        self.assertEqual(len(result["requirements"]), 6)
        f = next(r for r in result["findings"] if r["subject"] == "profile" and r["property"] == "draft")
        self.assertEqual(f["status"], "mismatch")
        self.assertEqual(f["proof"]["premises"][0]["rule"], "P.transaction")
        self.assertNotIn("viewer", {r["subject"] for r in result["requirements"]})
    def test_new_principle_from_prior_conclusion(self):
        facts = [("selector",p,v) for p,v in [("selection","exclusive"),("operation","interval"),
                 ("unselected","scalar"),("availability","conditional"),("bounds","unverified")]]
        known, _ = infer(facts)
        self.assertIn(("selector","principle","selection_validity"),known)
        self.assertIn(("selector","requires:unavailable_selection","clear"),known)
        self.assertIn(("selector","requires:bounds_disclosure","trial_only"),known)
    def test_variables_and_unknown(self):
        r = audit([("empty","visual","placeholder"),("empty","entity_type","document")], [])
        self.assertEqual(r["findings"][0]["expected"],"document")
        self.assertEqual(r["findings"][0]["status"],"unobserved")
    def test_conflicts(self):
        f = [("row","selection","entity"),("row","editable","yes")]
        r = audit(f,[("row","state_scope","entity"),("row","state_scope","global")])
        self.assertIn("observation_conflict", [x["status"] for x in r["findings"]])
    def test_no_self_certification(self):
        with self.assertRaises(ValueError):
            infer([("a","requires:a","b")])
    def test_pass_and_missing(self):
        f = [("row","selection","entity"),("row","editable","yes")]
        r = audit(f,[("row","state_scope","entity")])
        self.assertEqual([x["status"] for x in r["requirements"]],["unobserved","pass"])
    def test_composed_generalized_candidates(self):
        candidates = compose_rules()
        c = next(r for r in candidates if r["id"] == "P.transaction+R.isolate")
        self.assertEqual(c["status"],"candidate")
        self.assertEqual(len(c["premises"]),3)
        self.assertEqual(c["conclusion"],("?subject","requires:draft","isolated"))
    def test_interaction_between_principles(self):
        facts = [("editor",p,v) for p,v in [("editable","yes"),("commit","explicit"),("dismiss","available"),("selection","entity")]]
        r = audit(facts,[("editor","commit_target","current_selection")])
        finding = next(x for x in r["findings"] if x["property"]=="commit_target")
        self.assertEqual(finding["status"],"mismatch")
        self.assertEqual(finding["proof"]["premises"][0]["rule"],"P.entity_transaction")
        self.assertEqual(len(finding["proof"]["premises"][0]["premises"]),2)
