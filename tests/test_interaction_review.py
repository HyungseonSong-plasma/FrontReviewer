import unittest
from dataclasses import asdict
from principia import rule
from frontreviewer.interaction_review import generate_joint_checks,audit_joint_check

def c(id,terms,result):
    r=rule(id,[("review_domain","interface"),*terms],("requires:"+result[0],result[1]),"Scoped hypothesis")
    return dict(id=id,rule=asdict(r),state="REPORTED_HYPOTHESIS",scope="interface",activation="NOT_EXECUTED",sources=["x/y#1"])

class JointTests(unittest.TestCase):
    def test_joint(self):
        a=c("a",[("operation","open_menu")],("focus","visible"))
        b=c("b",[("operation","open_menu"),("input_event","held")],("activation","fresh"))
        r=generate_joint_checks([a,b],rules=())
        self.assertEqual(len(r["checks"]),1)
        check=r["checks"][0]
        self.assertEqual(check["activation"],"NOT_EXECUTED")
        self.assertEqual(audit_joint_check(check,check["conditions"],[("focus","visible")])["status"],"NEEDS_REVIEW")
        self.assertEqual(audit_joint_check(check,check["conditions"],[("focus","visible"),("activation","fresh")])["status"],"DECLARED_OBSERVATIONS_MATCH")
        self.assertEqual(audit_joint_check(check,[],[])["status"],"CONTEXT_NOT_ESTABLISHED")
    def test_conflict(self):
        a=c("a",[("operation","open_menu")],("focus","visible"))
        b=c("b",[("operation","open_menu")],("focus","hidden"))
        r=generate_joint_checks([a,b],rules=())
        self.assertEqual(r["checks"][0]["status"],"POTENTIAL_REQUIREMENT_CONFLICT")
        self.assertEqual(audit_joint_check(r["checks"][0],[],[])["status"],"CONFLICT_REVIEW")
    def test_distinct_ops_transition(self):
        a=c("a",[("operation","leave"),("draft_state","unsaved")],("exit","guarded"))
        b=c("b",[("operation","switch"),("draft_state","unsaved")],("draft","preserved"))
        r=generate_joint_checks([a,b],rules=())
        self.assertFalse(r["checks"])
        self.assertEqual(len(r["transition_checks"]),1)
        self.assertEqual(r["transition_checks"][0]["sequence_order"],"NOT_ESTABLISHED")
    def test_exclusive_draft_state(self):
        a=c("a",[("operation","leave"),("draft_state","unsaved")],("exit","guarded"))
        b=c("b",[("operation","leave"),("draft_state","clean")],("exit","unguarded"))
        r=generate_joint_checks([a,b],rules=())
        self.assertFalse(r["checks"]);self.assertFalse(r["transition_checks"])
    def test_no_meaningful_overlap(self):
        a=c("a",[("operation","save")],("result","saved"))
        b=c("b",[("surface","menu")],("focus","visible"))
        self.assertFalse(generate_joint_checks([a,b],rules=())["checks"])
    def test_active_composition(self):
        active=[rule("p",[("operation","save")],("principle","transaction"),"principle"),rule("r",[("principle","transaction")],("requires:result","saved"),"requirement")]
        a=c("a",[("operation","save"),("draft_state","unsaved")],("result_feedback","complete"))
        x=generate_joint_checks([a],rules=active)
        self.assertEqual(len(x["checks"]),1)
        self.assertEqual(x["exact_composition_count"],1)
        self.assertTrue(any(o["kind"]=="ACTIVE_COMPOSITION" for o in x["checks"][0]["origins"]))
    def test_different_properties_both_required(self):
        a=c("a",[("surface","menu")],("focus","visible"))
        b=c("b",[("surface","menu")],("alignment","consistent"))
        check=generate_joint_checks([a,b],rules=())["checks"][0]
        r=audit_joint_check(check,check["conditions"],[("focus","visible"),("alignment","misaligned")])
        self.assertIn("MISMATCH",[x["status"] for x in r["requirements"]])
    def test_candidate_not_active(self):
        a=c("a",[("operation","save")],("result","saved"));a["activation"]="ACTIVATED"
        with self.assertRaises(ValueError):generate_joint_checks([a],rules=())
    def test_budget(self):
        cs=[c(str(i),[("operation","save")],("p"+str(i),"yes")) for i in range(4)]
        x=generate_joint_checks(cs,rules=(),max_checks=1)
        self.assertEqual(x["status"],"BUDGET_REACHED")

if __name__=="__main__":unittest.main()
