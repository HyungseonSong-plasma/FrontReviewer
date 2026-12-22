import copy,json,unittest
from principia.identity import digest
from frontreviewer.quality_experiment import (CONTROLLED_ABC,freeze_protocol,prepare_blind_pair,
    evaluate_blind_pair,unblind_pair,aggregate_pairs)
from test_quality_score import rubric,ratings

def protocol():
    return freeze_protocol({"schema":"frontreviewer.fqs-protocol/0.1","id":"abc","mode":CONTROLLED_ABC,
      "pairs":[{"id":"t1","task_id":"task","trial":1,"brief_sha256":"a"*64,"rubric_sha256":digest(rubric()),
                "preventive_plan_sha256":"b"*64,"preventive_prompt_sha256":"c"*64}],
      "controls":{"model":"fixed","settings_sha256":"d"*64,"budget":{"output_tokens":1000,"elapsed_ms":30000,"tool_calls":10}}})

def submissions(p):
    return [{"arm":arm,"artifact_sha256":h*64,"brief_sha256":"a"*64,**p["controls"],"first_delivery":True,"user_reviews":0,
             "usage":{"output_tokens":None,"elapsed_ms":None,"tool_calls":None},
             "preventive_plan_sha256":None if arm=="GPT_ONLY" else "b"*64,
             "preventive_prompt_sha256":None if arm=="GPT_ONLY" else "c"*64,
             "review_receipts":["9"*64] if arm=="INTEGRATED" else []}
            for arm,h in zip(("GPT_ONLY","PREVENTIVE","INTEGRATED"),("1","2","3"))]

class ThreeArmTests(unittest.TestCase):
    def test_blind_and_contrasts(self):
        p=protocol();packet,key=prepare_blind_pair(p,"t1",rubric(),submissions(p))
        for label in ("GPT_ONLY","PREVENTIVE","INTEGRATED","preventive_plan_sha256","review_receipts"):
            self.assertNotIn(label,json.dumps(packet))
        rows={c["alias"]:ratings(rubric(),c["artifact_sha256"],{"requirements":int(c["artifact_sha256"][0])-1}) for c in packet["candidates"]}
        ev=evaluate_blind_pair(packet,rows);r=unblind_pair(p,packet,key,ev)
        for key,value in [("preventive_gain",10),("corrective_gain",10),("total_gain",20)]:
            self.assertEqual(r["comparisons"][key]["matched_delta_points"]["points"],value)
        summary=aggregate_pairs(p,[r])
        self.assertEqual(summary["contrasts"]["total_gain"]["task_equal_mean"]["matched_delta_points"]["points"],20)

    def test_treatment_separation(self):
        p=protocol()
        for index,field,value in [(0,"preventive_plan_sha256","b"*64),(1,"preventive_prompt_sha256","f"*64),
                                  (1,"review_receipts",["9"*64]),(2,"review_receipts",[]),(2,"review_receipts",["9"*64,"9"*64]),
                                  (2,"preventive_plan_sha256",None),(2,"user_reviews",1),(1,"model","other")]:
            s=copy.deepcopy(submissions(p));s[index][field]=value
            with self.assertRaises(ValueError):prepare_blind_pair(p,"t1",rubric(),s)

    def test_missing_arm(self):
        p=protocol()
        with self.assertRaises(ValueError):prepare_blind_pair(p,"t1",rubric(),submissions(p)[:2])

    def test_protocol_requires_plan(self):
        p=protocol();p.pop("protocol_sha256");p["pairs"][0].pop("preventive_prompt_sha256")
        with self.assertRaises(ValueError):freeze_protocol(p)

    def test_repeated_trial_plan_fixed(self):
        p=protocol();p.pop("protocol_sha256");p["pairs"].append({**p["pairs"][0],"id":"t2","trial":2,"preventive_plan_sha256":"f"*64})
        with self.assertRaises(ValueError):freeze_protocol(p)
