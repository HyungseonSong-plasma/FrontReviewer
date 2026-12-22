import unittest
from principia import rule
from frontreviewer.observation_gate import evaluate_observations

class ProbePreconditions(unittest.TestCase):
    def setUp(self):
        self.rules=(rule("r",[("operation","edit")],("requires:draft","preserved"),"keep draft"),)
        self.facts=[("s","operation","edit")]
        self.p={"id":"q","subject":"s","property":"draft","status":"observed","observed":"lost","evidence":{"actual":"old"}}
    def test_failed_precondition_abstains(self):
        self.p["preconditions"]=[{"id":"edit_succeeded","status":"not_satisfied","evidence":{"edit_returned":False}}]
        r=evaluate_observations(self.facts,[self.p],rules=self.rules)
        self.assertEqual(r["requirements"][0]["status"],"unobserved")
        self.assertEqual(r["unavailable_probes"][0]["blocked_by_preconditions"],["edit_succeeded"])
        self.assertNotIn("observed",r["probes"][0]);self.assertEqual(self.p["observed"],"lost")
    def test_satisfied_precondition(self):
        self.p["preconditions"]=[{"id":"edit_succeeded","status":"satisfied","evidence":{"edit_returned":True}}]
        self.assertEqual(evaluate_observations(self.facts,[self.p],rules=self.rules)["requirements"][0]["status"],"mismatch")
    def test_missing_precondition_evidence(self):
        self.p["preconditions"]=[{"id":"test","status":"satisfied"}]
        with self.assertRaises(ValueError):evaluate_observations(self.facts,[self.p],rules=self.rules)

if __name__=="__main__":unittest.main()
