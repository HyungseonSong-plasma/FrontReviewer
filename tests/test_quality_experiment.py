import copy,json,unittest
from principia.identity import digest
from frontreviewer.quality_experiment import *
from test_quality_score import rubric,ratings,ART,OTHER

def protocol(mode=CONTROLLED):
    return freeze_protocol({"schema":"frontreviewer.fqs-protocol/0.1","id":"test","mode":mode,
       "pairs":[{"id":"p1","task_id":"t1","trial":1,"brief_sha256":"c"*64,"rubric_sha256":digest(rubric())}],
       "controls":{"model":"gpt-fixed","settings_sha256":"d"*64,"budget":{"output_tokens":1000,"elapsed_ms":30000,"tool_calls":10}} if mode==CONTROLLED else None})
def submits(p):
    return [{"arm":arm,"artifact_sha256":h,"brief_sha256":"c"*64,"model":p["controls"]["model"] if p["controls"] else None,"settings_sha256":p["controls"]["settings_sha256"] if p["controls"] else None,"budget":p["controls"]["budget"] if p["controls"] else None,"first_delivery":True if p["controls"] else None,"user_reviews":0 if p["controls"] else None,"usage":{"output_tokens":None,"elapsed_ms":None,"tool_calls":None}} for arm,h in zip(ARMS[p["mode"]],(ART,OTHER))]
def exercise(p):
    packet,key=prepare_blind_pair(p,"p1",rubric(),submits(p))
    rows={c["alias"]:ratings(rubric(),c["artifact_sha256"],{"requirements":0} if c["artifact_sha256"]==ART else {"requirements":2}) for c in packet["candidates"]}
    evaluation=evaluate_blind_pair(packet,rows)
    return packet,key,evaluation

class TestExperiment(unittest.TestCase):
    def test_blind_and_unblind(self):
        p=protocol();packet,key,e=exercise(p)
        self.assertNotIn("GPT_ONLY",json.dumps(packet));self.assertNotIn("FRONTREVIEWER",json.dumps(packet))
        r=unblind_pair(p,packet,key,e)
        self.assertEqual(r["comparison"]["matched_delta_points"]["points"],20)
        self.assertEqual(r["boundary"],"CONTROLLED_PROTOCOL_DECLARED_NOT_CAUSAL_PROOF")
        self.assertIsNone(r["usage"]["elapsed_ms"]["delta"])
        self.assertEqual(aggregate_pairs(p,[r])["task_equal_mean"]["matched_delta_points"]["points"],20)
    def test_retrospective(self):
        p=protocol(RETROSPECTIVE);r=unblind_pair(p,*exercise(p))
        self.assertEqual(r["boundary"],"RETROSPECTIVE_NOT_GPT_AB")
        self.assertEqual(r["arms"],["INITIAL","REPAIRED"])
    def test_equal_controls(self):
        p=protocol()
        for field,value in [("model","other"),("budget",{}),("first_delivery",False),("user_reviews",1),("brief_sha256",OTHER),("arm","GPT_ONLY"),("usage",{"output_tokens":1001,"elapsed_ms":None,"tool_calls":None})]:
            s=copy.deepcopy(submits(p));s[1][field]=value
            with self.assertRaises(ValueError):prepare_blind_pair(p,"p1",rubric(),s)
    def test_no_posthoc_rubric(self):
        p=protocol();r=rubric();r["id"]="posthoc"
        with self.assertRaises(ValueError):prepare_blind_pair(p,"p1",r,submits(p))
    def test_incomplete_blind(self):
        p=protocol();packet,key,e=exercise(p)
        with self.assertRaises(ValueError):evaluate_blind_pair(packet,{})
    def test_altered_evaluation(self):
        p=protocol();packet,key,e=exercise(p);e["scores"]={}
        with self.assertRaises(ValueError):unblind_pair(p,packet,key,e)
    def test_key_swap(self):
        p=protocol();packet,key,e=exercise(p);_,key2,_=exercise(p)
        with self.assertRaises(ValueError):unblind_pair(p,packet,key2,e)
    def test_incomplete_roster(self):
        p=protocol()
        with self.assertRaises(ValueError):aggregate_pairs(p,[])
    def test_repeat_contract(self):
        p=protocol();p.pop("protocol_sha256")
        p["pairs"].append({**p["pairs"][0],"id":"p2","trial":2,"brief_sha256":OTHER})
        with self.assertRaises(ValueError):freeze_protocol(p)
