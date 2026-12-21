import json
from pathlib import Path
import unittest
from frontreviewer import synthesize, verify, audit
from frontreviewer.value_validation import validate_context_values
F=json.loads((Path(__file__).parents[1]/"examples/value_contract_cases.json").read_text())

class ValueTests(unittest.TestCase):
    def test_shared_contract(self):
        for case in F["cases"]:
            with self.subTest(case=case["name"]):
                issues=validate_context_values(F["model"],case["context"],{**F["base"],**case["patch"]})
                self.assertEqual([i["code"] for i in issues],case["codes"])
    def test_core_live_collection(self):
        model=F["model"];design=synthesize(model)
        good=verify(model,design,{"single":F["base"]})
        self.assertEqual(next(x for x in good["checks"] if x["context"]=="single" and x["predicate"].startswith("collection_sum:"))["status"],"pass")
        bad=verify(model,design,{"single":{**F["base"],"parts":[{"name":"A","weight":20}]}})
        self.assertEqual(next(x for x in bad["checks"] if x["context"]=="single" and x["predicate"].startswith("collection_sum:"))["status"],"fail")
        self.assertEqual(next(x for x in bad["checks"] if x["context"]=="interval" and x["predicate"]=="values_valid")["status"],"unverified")
    def test_generalized_principles(self):
        facts=[("editor","selection","entity"),("editor","editable","yes"),("editor","commit","explicit"),("editor","navigation","switch_entity"),
               ("commit","operation","commit_configuration"),("commit","inputs","required_active_values"),("collection","collection","variable_records"),("collection","invariant","aggregate"),
               ("summary","summary","decision_fields"),("summary","value_modes","scalar_or_interval"),("summary","availability","conditional")]
        report=audit(facts,[])
        seen={(r["subject"],r["property"],r["expected"]) for r in report["requirements"]}
        for x in [("editor","draft_navigation","preserve_or_confirm"),("editor","draft_scope","entity"),("commit","value_gate","validate_before_commit"),("commit","inactive_policy","exclude_inactive"),("collection","aggregate_scope","all_live_members"),("summary","summary_value","active_representation"),("summary","summary_availability","mark_inactive")]:
            self.assertIn(x,seen)
