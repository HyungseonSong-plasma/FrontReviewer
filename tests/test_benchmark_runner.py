import unittest
from dataclasses import asdict
from principia import rule,seal_manifest,score
from principia.reasoning import rule_roster_digest
from frontreviewer.benchmark_runner import run_benchmark,preview_roster

class BenchmarkRunnerTests(unittest.TestCase):
    def setUp(self):
        self.active=(rule("a",[("operation","edit")],("requires:visibility","visible"),"test"),)
        self.hyp=rule("h",[("review_domain","interface"),("operation","edit")],("requires:feedback","clear"),"hypothesis")
        self.screen={"schema":"frontreviewer.report-screen/0.1","activation":"NOT_EXECUTED","roster_sha256":rule_roster_digest(self.active),
                     "candidates":[dict(id="h",state="REPORTED_HYPOTHESIS",scope="interface",activation="NOT_EXECUTED",rule=asdict(self.hyp))]}
        checks=[dict(id=i,domain="test",case="x",subject="s",property=p,expected=v)
                for i,p,v in [("a","visibility","visible"),("h","feedback","clear"),("u","layout","aligned")]]
        self.labels=[dict(id=i,truth="defect") for i in ("a","h","u")]
        self.manifest=seal_manifest("test",checks,self.labels,"synthetic")
        self.cases=[dict(domain="test",case="x",facts=[["s","operation","edit"],["s","review_domain","interface"]],
                         probes=[dict(id="p"+str(i),subject="s",property=p,status="observed",observed="bad",evidence={"test":True}) for i,p in enumerate(("visibility","feedback","layout"))])]
    def test_baseline_preview_separate(self):
        a=run_benchmark(self.manifest,self.cases,rules=self.active)
        b=run_benchmark(self.manifest,self.cases,rules=self.active,screened=self.screen)
        self.assertEqual(score(self.manifest,self.labels,a["prediction"])["overall"]["true_positive"],1)
        self.assertEqual(score(self.manifest,self.labels,b["prediction"])["overall"]["true_positive"],2)
        self.assertEqual(a["request_counts"],{"ACTIVE":1})
        self.assertEqual(b["request_counts"],{"ACTIVE":1,"INACTIVE_PREVIEW":1})
        self.assertEqual(b["activation"],"NOT_EXECUTED")
    def test_extra_case_field_rejected(self):
        self.cases[0]["truth"]="defect"
        with self.assertRaises(ValueError):run_benchmark(self.manifest,self.cases,rules=self.active)
    def test_missing_cases_rejected(self):
        with self.assertRaises(ValueError):run_benchmark(self.manifest,[],rules=self.active)
    def test_wrong_roster(self):
        self.screen["roster_sha256"]="0"*64
        with self.assertRaises(ValueError):preview_roster(self.screen,rules=self.active)
    def test_unobserved_does_not_repair(self):
        self.cases[0]["probes"][0].pop("observed")
        self.cases[0]["probes"][0]["status"]="unobserved"
        a=run_benchmark(self.manifest,self.cases,rules=self.active)
        self.assertEqual(a["repair_requests"],[])
    def test_preview_scope(self):
        self.cases[0]["facts"].pop()
        a=run_benchmark(self.manifest,self.cases,rules=self.active,screened=self.screen)
        self.assertEqual(a["request_counts"],{"ACTIVE":1})

if __name__=="__main__":unittest.main()
