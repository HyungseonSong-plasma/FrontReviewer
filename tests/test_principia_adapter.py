import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
import principia
from principia.identity import canonical,digest,sha_bytes,ContractError
from frontreviewer import propose_review_principle,preview_review_principle,review_packet
from frontreviewer.reasoning import Rule,RULES

class PrincipiaAdapterTests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
    def src(self,id,value):
        raw=canonical({"v":value}).encode()
        path=id+".json";(self.root/path).write_bytes(raw)
        return principia.EvidenceRef(id,path,sha_bytes(raw),("v",),digest(value),id,"synthetic integration fixture")
    def test_rules_use_shared_type(self):
        self.assertIs(Rule,principia.Rule)
        self.assertTrue(all(isinstance(r,principia.Rule) for r in RULES))
    def fixture(self):
        # A synthetic new domain property, not any production application data.
        refs=[self.src("norm","a meaningful marker must survive"),self.src("condition","meaningful marker"),self.src("actual","missing marker")]
        review={"id":"marker-review","subject":"old","facts":[["old","marker","meaningful"]],
                "expected":["old","marker_visible","yes"],"observed":["old","marker_visible","no"],
                "scope":{"domain":["interface"]},"normative_evidence_id":"norm","observation_evidence_id":"actual",
                "fact_evidence_ids":["condition"],"rationale":"Retain meaningful marker"}
        def case(id,kind,subject,marker,expected=False):
            return {"id":id,"kind":kind,"context":{"domain":"interface"},"facts":[[subject,"marker",marker]],
                    "expected_new_requirements":[[subject,"requires:marker_visible","yes"]] if expected else []}
        cases=[case("o","origin","old","meaningful",True),case("t","transfer","new","meaningful",True),
               case("n","counterexample","decorative","decorative"),case("r","regression","other","none")]
        p,v=propose_review_principle(review,refs,self.root,cases)
        self.assertEqual(v["status"],"TECHNICALLY_CHECKED")
        from dataclasses import asdict
        facts_ref=self.src("target_facts","target marker meaningful")
        obs_ref=self.src("target_observations","target marker absent, target object usable")
        packet={"schema":principia.SCHEMA,"task":{"id":"synthetic","request":"Inspect; verify."},
                "clauses":[{"id":"g","kind":"goal","span":[0,8],"text":"Inspect;","intent":"inspect target","fact_ids":[],"requirement_ids":["r"]},
                           {"id":"c","kind":"constraint","span":[9,16],"text":"verify.","intent":"target usable",
                            "fact_ids":[],"requirement_ids":["r"]}],
                "facts":[{"id":"f","triple":["new","marker","meaningful"],"evidence_ids":[facts_ref.id],"interpretation":"mapped facts"}],
                "observations":[{"id":"o1","triple":["new","marker_visible","no"],"evidence_ids":[obs_ref.id],"interpretation":"mapped absent marker"},
                                {"id":"o2","triple":["new","usable","yes"],"evidence_ids":[obs_ref.id],"interpretation":"mapped usability"}],
                "requirements":[{"id":"r","triple":["new","usable","yes"],"strength":"hard","clause_ids":["g","c"],"interpretation":"declared check"}],
                "evidence":[{**asdict(ref),"pointer":list(ref.pointer)} for ref in (facts_ref,obs_ref)]}
        return packet,p,v
    def test_new_issue_verified_preview(self):
        packet,p,v=self.fixture()
        self.assertEqual(review_packet(packet,self.root)["findings"],[])
        r=preview_review_principle(packet,p,v,{"domain":"interface"},self.root)
        self.assertEqual(r["status"],"VERIFIED_CANDIDATE_PREVIEW")
        self.assertEqual([(f["subject"],f["property"],f["status"]) for f in r["new_findings"]],
                         [("new","marker_visible","mismatch")])
        self.assertEqual(r["activation"],"NOT_EXECUTED")
        self.assertEqual(review_packet(packet,self.root)["findings"],[])
    def test_tampered_target_evidence_rejected(self):
        packet,p,v=self.fixture()
        (self.root/"target_observations.json").write_text('{"v":"modified"}')
        with self.assertRaises(ContractError):
            preview_review_principle(packet,p,v,{"domain":"interface"},self.root)
    def test_changed_active_rules_rejected(self):
        packet,p,v=self.fixture()
        with self.assertRaisesRegex(ContractError,"roster differs"):
            preview_review_principle(packet,p,v,{"domain":"interface"},self.root,rules=reversed(RULES))
if __name__=="__main__":unittest.main()
