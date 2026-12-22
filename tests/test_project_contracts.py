import unittest
from frontreviewer.project_contracts import compile_project_contracts,audit_project_contracts
class ProjectContractsTests(unittest.TestCase):
    def setUp(self):
        self.c=[{"id":"policy_duration","conditions":[["operation","reserve"],["duration","over_limit"]],"requirement":["booking_policy","rejected"],"source":"Declared product requirement","rationale":"Contract specifies limit."}]
        self.f=[["x","project_scope","desk"],["x","operation","reserve"],["x","duration","over_limit"]]
        self.p=[{"id":"p","subject":"x","property":"booking_policy","status":"observed","observed":"accepted","evidence":{"test":True}}]
    def test_local_mismatch(self):
        x=audit_project_contracts("desk",self.c,self.f,self.p)
        self.assertEqual(x["report"]["requirements"][0]["status"],"mismatch")
        self.assertEqual(x["global_activation"],"NOT_EXECUTED")
    def test_scope_isolation(self):
        self.f[0]=["x","project_scope","other"]
        self.assertFalse(audit_project_contracts("desk",self.c,self.f,self.p)["report"]["requirements"])
    def test_no_circularity(self):
        self.c[0]["conditions"].append(["booking_policy","rejected"])
        with self.assertRaises(ValueError):compile_project_contracts("desk",self.c)
    def test_missing_source(self):
        self.c[0]["source"]=""
        with self.assertRaises(ValueError):compile_project_contracts("desk",self.c)
if __name__=="__main__":unittest.main()
