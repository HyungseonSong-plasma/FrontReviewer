import copy
import unittest
from principia.identity import digest
from frontreviewer.quality_score import WEIGHTS,SCHEMA,score_artifact,compare_scores,seal_rubric

ART="a"*64
OTHER="b"*64
def rubric():
    return {"schema":SCHEMA,"id":"test","weights":dict(WEIGHTS),"boundary":"Independent evaluation.",
            "checks":[{"id":k,"category":k,"relative_weight":1,"criterion":"Check "+k,"scope":"INDEPENDENT_JS_STATE","anchors":["fail","partial","pass"],"evaluators":["judge"],"critical":k=="requirements"} for k in WEIGHTS]}
def ratings(r,art=ART,levels=None):
    levels=levels if levels is not None else {k:2 for k in WEIGHTS}
    return [{"check_id":c["id"],"evaluator":e,"scope":c["scope"],"status":"observed","rating":levels[c["id"]],"evidence":{"artifact_sha256":art,"rubric_sha256":digest(r),"reference":"direct evidence"}} for c in r["checks"] if c["id"] in levels for e in c["evaluators"]]

class TestQualityScore(unittest.TestCase):
    def test_perfect(self):
        r=rubric();s=score_artifact(r,ART,ratings(r))
        self.assertEqual(s["overall"]["point_score"]["points"],100)
    def test_missing_not_normalized(self):
        r=rubric();s=score_artifact(r,ART,ratings(r,levels={"requirements":2,"function":1,"state":2,"usability":2}))
        self.assertEqual([s["overall"][x]["points"] for x in ("lower_bound","upper_bound","covered")],[60,90,70])
        self.assertIsNone(s["overall"]["point_score"])
    def test_missing_evaluator(self):
        r=rubric();r["checks"][0]["evaluators"].append("judge-2")
        rows=ratings(r);rows=[x for x in rows if x["evaluator"]!="judge-2"]
        s=score_artifact(r,ART,rows)
        self.assertEqual(s["overall"]["covered"]["points"],80)
        self.assertIn("requirements",s["critical_unobserved"])
    def test_disagreement(self):
        r=rubric();r["checks"][0]["evaluators"].append("judge-2")
        rows=ratings(r);next(x for x in rows if x["evaluator"]=="judge-2")["rating"]=0
        s=score_artifact(r,ART,rows)
        self.assertEqual(s["overall"]["point_score"]["points"],90)
        self.assertEqual(s["quality_gate"],"CRITICAL_FAILURE")
        self.assertEqual(s["rater_disagreement"],["requirements"])
    def test_bad_evidence(self):
        r=rubric()
        for field,value in [("artifact_sha256",OTHER),("rubric_sha256",OTHER),("reference","")]:
            rows=ratings(r);rows[0]["evidence"][field]=value
            with self.assertRaises(ValueError):score_artifact(r,ART,rows)
    def test_duplicate_scope_rating(self):
        r=rubric()
        for field,value in [("scope","INDEPENDENT_BROWSER"),("rating",3),("rating",True),("evaluator","unknown")]:
            rows=ratings(r);rows[0][field]=value
            with self.assertRaises(ValueError):score_artifact(r,ART,rows)
        rows=ratings(r)
        with self.assertRaises(ValueError):score_artifact(r,ART,rows+[rows[0]])
    def test_unobserved_reason(self):
        r=rubric();rows=ratings(r);rows[0].update(status="unobserved",rating=None)
        with self.assertRaises(ValueError):score_artifact(r,ART,rows)
        rows[0]["evidence"]["reason"]="not available"
        self.assertEqual(score_artifact(r,ART,rows)["overall"]["covered"]["points"],80)
    def test_fixed_weights(self):
        r=rubric();r["weights"]["code"]=0
        with self.assertRaises(ValueError):seal_rubric(r)
    def test_duplicate_criterion(self):
        r=rubric();c=copy.deepcopy(r["checks"][0]);c["id"]="new";r["checks"].append(c)
        with self.assertRaises(ValueError):seal_rubric(r)
    def test_different_rubric(self):
        r=rubric();a=score_artifact(r,ART,ratings(r));r["id"]="changed";b=score_artifact(r,OTHER,ratings(r,OTHER))
        with self.assertRaises(ValueError):compare_scores(a,b)
    def test_matched(self):
        r=rubric();a=score_artifact(r,ART,ratings(r,levels={"requirements":0,"function":2}));b=score_artifact(r,OTHER,ratings(r,OTHER,{"requirements":2,"state":2}))
        d=compare_scores(a,b)
        self.assertEqual(d["matched_delta_points"]["points"],20)
        self.assertEqual(d["matched_coverage"]["points"],20)
        self.assertEqual(d["full_delta_lower"]["points"],-45)
        self.assertEqual(d["full_delta_upper"]["points"],80)
    def test_alter_receipt(self):
        r=rubric();a=score_artifact(r,ART,ratings(r));a["overall"]["covered"]["points"]=0
        with self.assertRaises(ValueError):compare_scores(a,a)
