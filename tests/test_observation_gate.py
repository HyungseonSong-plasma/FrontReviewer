import unittest
import principia
from frontreviewer.observation_gate import evaluate_observations
from frontreviewer.reasoning import rule

RULES=(rule("R.test", [("mode","editable")], ("requires:feedback","persistent"), "Test"),)
FACTS=[("field","mode","editable")]

def probe(id="probe", value="persistent"):
    return {"id":id,"subject":"field","property":"feedback","status":"observed","observed":value,"evidence":{"trace":"test-run"}}

class ObservationGateTests(unittest.TestCase):
    def run_gate(self, probes, facts=FACTS):
        return evaluate_observations(facts, probes, rules=RULES)
    def test_release_candidate_pin(self):
        self.assertEqual(principia.__version__, "1.0.0rc1")
    def test_pass_and_mapping(self):
        r=self.run_gate([probe()])
        self.assertEqual(r["gate"],"semantic_pass")
        self.assertEqual(r["requirements"][0]["probe_ids"],["probe"])
    def test_missing_is_conditional(self):
        self.assertEqual(self.run_gate([])["gate"],"conditional")
        self.assertEqual(self.run_gate([], [])["gate"],"conditional")
    def test_mismatch_and_conflict_block(self):
        self.assertEqual(self.run_gate([probe(value="transient")])["gate"],"blocked")
        r=self.run_gate([probe(),probe("other","transient")])
        self.assertEqual(r["counts"],{"observation_conflict":1})
    def test_execution_unavailable_is_not_failure(self):
        p=probe(); del p["observed"]; p["status"]="unobserved"
        r=self.run_gate([p])
        self.assertEqual(r["counts"],{"unobserved":1})
        self.assertEqual(r["unavailable_probes"],[p])
    def test_duplicate_ids_and_missing_evidence_rejected(self):
        with self.assertRaises(ValueError): self.run_gate([probe(),probe()])
        p=probe(); p["evidence"]={}
        with self.assertRaises(ValueError): self.run_gate([p])
    def test_unmapped_never_grants_pass(self):
        p=probe(); p["subject"]="other"
        r=self.run_gate([p]); self.assertEqual(r["gate"],"conditional")
        self.assertEqual(r["unmapped_probe_ids"],["probe"])
