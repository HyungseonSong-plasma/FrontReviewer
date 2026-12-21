import json, unittest
from pathlib import Path
from frontreviewer import synthesize, verify, compare_action_affordances
from frontreviewer.core import ModelError
class AffordanceTests(unittest.TestCase):
    def test_model_icon_is_obligation(self):
        m=json.loads((Path(__file__).parents[1]/"examples/synthetic.json").read_text())
        key=next(iter(m["operations"]))
        m["operations"][key]["icon"]={"name":"add","position":"leading"}
        d=synthesize(m)
        checks=[x for x in verify(m,d)["checks"] if x["subject"]=="action:"+key and x["predicate"]=="icon"]
        self.assertTrue(checks and all(x["status"]=="pass" for x in checks))
        for ctx in d["contexts"].values():
            if "action:"+key in ctx["nodes"]:ctx["nodes"]["action:"+key].pop("icon",None)
        self.assertTrue(any(x.get("predicate")=="icon" and x.get("status")=="fail" for x in verify(m,d)["findings"]))
        m["operations"][key]["icon"]["position"]="wrong"
        with self.assertRaises(ModelError):synthesize(m)
    def test_label_alone_does_not_satisfy_symbol(self):
        expected={"create":{"name":"add","position":"leading","accessible_name":"Create"}}
        observed={"create":{"name":"add","position":"leading","accessible_name":"Create","glyph_present":False}}
        self.assertEqual([x["property"] for x in compare_action_affordances(expected,observed)["findings"]],["glyph_present"])
        observed["create"]["glyph_present"]=True
        observed["create"]["position"]="trailing"
        self.assertEqual([x["property"] for x in compare_action_affordances(expected,observed)["findings"]],["position"])
        self.assertFalse(compare_action_affordances(expected,{},{"create":None})["findings"])
