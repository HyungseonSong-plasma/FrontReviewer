import copy,json,unittest,shutil
from frontreviewer.adapter_binding import compile_state_adapter,state_driver,run_bound_workflow,discover_dom_bindings
from frontreviewer.html_extractor import sha,extract_html
from frontreviewer.native_validity import candidates,sample_native_trials
from frontreviewer.html_review import review_html

HTML="""<script id="core">
const Core={make:()=>{const rows=[{key:'a',n:2},{key:'b',n:7}];let selected='a',draft={n:2};
 return {view(){return {rows,selected,draft}},choose(k){selected=k;draft={...rows.find(r=>r.key===k)}},
 edit(k,v){draft[k]=v},save(){if(Number.isInteger(draft.n)&&draft.n>=1)Object.assign(rows.find(r=>r.key===selected),draft)},
 cancel(){draft={...rows.find(r=>r.key===selected)}}};
}};
</script>"""
REQ={"schema":"frontreviewer.state-adapter/0.1","script_ids":["core"],"factory":{"path":["Core","make"],"args":[]},"reader":"view",
     "actions":{"select":{"method":"choose","args":[{"step":"record"}]},"edit":{"method":"edit","args":[{"step":"field"},{"step":"value"}]},
                "commit":{"method":"save","args":[]},"discard":{"method":"cancel","args":[]}},
     "projection":{"selected":["selected"],"records":{"path":["rows"],"key":["key"]},"draft":["draft"]}}
DECL={"scope":"EXECUTED_JS_STATE_HANDLER","source_sha256":sha(HTML),"intent_source":"Independent test fixture declaration","entity_scoped":True,
      "explicit_commit":True,"discard_available":True,"switch_entity":True,"independent_permissions":False,"validate_before_commit":True,
      "fields":{"n":{"kind":"number","min":1,"integer":True}}}

class Bindings(unittest.TestCase):
    def test_script_exact_binding(self):
        r=compile_state_adapter(HTML,REQ)
        self.assertEqual(r["status"],"COMPILED_NOT_EXECUTED")
        self.assertEqual(r["input_sha256"],sha(HTML))
        with self.assertRaises(ValueError):compile_state_adapter(HTML+HTML,REQ)
        with self.assertRaises(ValueError):compile_state_adapter('<script id="core" src="external.js"></script>',REQ)
        with self.assertRaises(ValueError):compile_state_adapter('<template>'+HTML+'</template>',REQ)
    def test_explicit_trust(self):
        compiled=compile_state_adapter(HTML,REQ)
        with self.assertRaises(ValueError):state_driver(HTML,compiled)
        with self.assertRaises(ValueError):state_driver(HTML+" ",compiled,trusted=True)
    def test_invalid_bindings(self):
        for change in ("unsafe","duplicate_state","missing_args"):
            r=copy.deepcopy(REQ)
            if change=="unsafe":r["factory"]["path"]=["constructor"]
            elif change=="duplicate_state":r["projection"]["draft"]=["rows"]
            else:r["actions"]["edit"]["args"]=[{"step":"field"}]
            with self.assertRaises(ValueError):compile_state_adapter(HTML,r)
    @unittest.skipUnless(shutil.which("node"),"Node required")
    def test_generic_runtime_fresh_trace(self):
        d=state_driver(HTML,compile_state_adapter(HTML,REQ),trusted=True)
        trace=d([{"op":"edit","field":"n","value":4},{"op":"commit"}])
        self.assertEqual(trace[0]["records"]["a"]["n"],2)
        self.assertEqual(trace[1]["records"]["a"]["n"],2)
        self.assertEqual(trace[1]["draft"]["n"],4)
        self.assertEqual(trace[2]["records"]["a"]["n"],4)
        self.assertEqual(d([]),[trace[0]])
    @unittest.skipUnless(shutil.which("node"),"Node required")
    def test_actual_generic_workflow(self):
        r=run_bound_workflow(HTML,REQ,DECL,trusted=True,limit=6)
        self.assertEqual(len(r["workflow_report"]["results"]),6)
        self.assertEqual(r["workflow_report"]["counts"],{"pass":5,"mismatch":1})
        self.assertEqual([x["property"] for x in r["workflow_report"]["results"] if x["status"]=="mismatch"],["draft_navigation"])
    def test_declared_scope(self):
        with self.assertRaises(ValueError):run_bound_workflow(HTML,REQ,dict(DECL,scope="EXECUTED_BROWSER_UI"),trusted=True)
    def test_dom_binding_conflict_and_no_intent(self):
        r=review_html('<section><input data-field="n" aria-label="N"><input data-field="n" aria-label="N2"><input data-field="m" aria-label="M"><button>Save</button></section>')
        a=r["adapter_candidates"]["regions"][0]
        self.assertEqual(a["ambiguous_field_ids"],["n"]);self.assertEqual(set(a["fields"]),{"m"})
        self.assertIn("independent committed record read",a["missing"]);self.assertEqual(a["status"],"CANDIDATES_ONLY")

class FakeHandle:
    def __init__(self,case,mode):
        self.case=case;self.mode=mode;self.value="0";self.filled=False
    def evaluate(self,js,arg=None):
        if js.startswith("el=>el.isConnected"):return self.mode!="replaced"
        if js.startswith("(el,selector)"):return True
        if js=="el=>el.value":return self.value
        a=self.case["vector"];flag=a["expected_validity_flag"]
        return {"tag":self.case["tag"],"type":self.case["type"],"willValidate":self.mode!="unvalidated",
                "disabled":False,"readOnly":False,"multiple":False,"required":True,"min":a["attribute_value"],"max":a["attribute_value"],
                flag:self.filled and self.mode!="bad_flag","valid":not self.filled or self.mode=="bad_flag"}
    def fill(self,v):
        self.filled=True
        if self.mode!="normalized":self.value=v
class FakeLocator:
    def __init__(self,h):self.h=h
    def count(self):return 1
    def is_visible(self):return True
    def is_enabled(self):return True
    def element_handle(self):return self.h
class FakePage:
    def __init__(self,h):self.h=h
    def locator(self,s):return FakeLocator(self.h)
    def evaluate(self,js,arg):return True
class FakeContext:
    def close(self):pass

class NativeTests(unittest.TestCase):
    def setUp(self):
        self.inv=extract_html('<input id="v" type="number" min="1" required aria-label="N">')
        self.cases=candidates(self.inv)
    def test_candidates_shared(self):
        self.assertEqual({c["vector"]["case"] for c in self.cases},{"min","empty"})
        self.assertEqual(candidates(extract_html('<input aria-required="true">')),[])
        self.assertEqual(candidates(extract_html('<input type="checkbox" required>')),[])
    def run_mode(self,mode,budget=1):
        order=iter(self.cases)
        def new_page():
            h=FakeHandle(next(order),mode);return FakeContext(),FakePage(h)
        return sample_native_trials(self.inv,new_page,budget=budget)
    def test_mock_pass_and_budget(self):
        r=self.run_mode("good")
        self.assertEqual(r["counts"],{"pass":1,"unobserved":1})
        self.assertEqual(r["used"],1)
    def test_mock_counterexample(self):
        self.assertEqual(self.run_mode("bad_flag")["counts"]["mismatch"],1)
    def test_mock_abstention(self):
        for mode in ("normalized","replaced","unvalidated"):
            self.assertEqual(self.run_mode(mode)["counts"],{"unobserved":2})
    def test_hidden_not_executed(self):
        r=sample_native_trials(extract_html('<form hidden><input required></form>'),lambda: self.fail("hidden control executed"),budget=1)
        self.assertEqual(r["used"],0);self.assertEqual(r["counts"],{"unobserved":1})
    def test_capture_binding(self):
        from frontreviewer.browser_capture import SCHEMA
        html='<input id="v" type="number" min="1" required aria-label="N">'
        cap={"schema":SCHEMA,"input_sha256":sha(html),"dom_sha256":sha(html),"dom":html,"status":"CAPTURED",
             "runtime_facts":[],"runtime_probes":[],"capture_origin":"SYNTHETIC_TEST","native_validity":self.run_mode("good")}
        r=review_html(html,capture=cap)
        self.assertEqual(r["native_validity"]["counts"]["pass"],1)
        self.assertEqual(r["summary"]["native_validity_counts"],{"pass":1,"unobserved":1})
        cap["native_validity"]["trials"][0]["evidence"]["selector"]="wrong"
        with self.assertRaises(ValueError):review_html(html,capture=cap)
if __name__=="__main__":unittest.main()
