import copy,json,unittest
from frontreviewer.browser_workflow import validate_binding,page_driver,run_browser_workflow,SCHEMA
from frontreviewer.html_extractor import sha
from frontreviewer.adapter_binding import read_embedded_adapter
from frontreviewer.html_review import review_html
from test_adapter_binding import HTML,REQ,DECL

SRC="""<div id="edit"></div><script id="state" type="application/json">{}</script>"""
DECL_B={**DECL,"scope":"EXECUTED_BROWSER_UI","source_sha256":sha(SRC)}
BIND={"schema":SCHEMA,"source_sha256":sha(SRC),"state_script_id":"state","editor_id":"edit",
      "row_attribute":"data-row","field_attribute":"data-field","action_attribute":"data-action","commit":"save","discard":"cancel","synchronous":True}

class FakePage:
    url="about:blank"
    def __init__(self):
        self.records={"a":{"n":2},"b":{"n":7}};self.active="a";self.draft=2
    def locator(self,s):return FakeLocator(self,s)
class FakeLocator:
    def __init__(self,p,s):self.p=p;self.s=s
    def count(self):return 1
    def text_content(self):return json.dumps({"records":self.p.records,"selected":self.p.active})
    def get_attribute(self,k):
        if k=="aria-selected":return "false"
        return self.p.active
    def locator(self,s):return FakeLocator(self.p,s)
    def is_visible(self):return True
    def evaluate(self,expr):
        if "querySelector" in expr:return False
        return {"tag":"input","type":"number","multiple":False,"value":str(self.p.draft),"checked":False}
    def fill(self,x):self.p.draft=int(x)
    def click(self):
        if self.s=='[data-action="save"]':self.p.records[self.p.active]["n"]=self.p.draft
        elif self.s=='[data-action="cancel"]':self.p.draft=self.p.records[self.p.active]["n"]
        elif self.s=='[data-row="b"]':self.p.active="b";self.p.draft=self.p.records["b"]["n"]
        else:raise ValueError("Unexpected click")
class FakeContext:
    def close(self):pass
class BrowserProtocolTests(unittest.TestCase):
    def test_fake_browser_trace(self):
        # Test double exercises protocol only; never report as real browser.
        d=page_driver(SRC,BIND,DECL_B,lambda:(FakeContext(),FakePage()),trusted=True)
        trace=d([{"op":"edit","field":"n","value":4},{"op":"commit"},{"op":"select","record":"b"}])
        self.assertEqual(trace[0]["records"]["a"]["n"],2)
        self.assertEqual(trace[1]["records"]["a"]["n"],2)
        self.assertEqual(trace[1]["draft"]["n"],4)
        self.assertEqual(trace[2]["records"]["a"]["n"],4)
        self.assertEqual(trace[3]["selected"],"b")
        self.assertEqual(d([]),[trace[0]])
    def test_explicit_scope_and_binding(self):
        with self.assertRaises(ValueError):validate_binding(SRC,dict(BIND,source_sha256="x"),DECL_B)
        with self.assertRaises(ValueError):validate_binding(SRC,dict(BIND,commit='a"]'),DECL_B)
        with self.assertRaises(ValueError):validate_binding(SRC,BIND,dict(DECL_B,independent_permissions=True))
        with self.assertRaises(ValueError):page_driver(SRC,BIND,DECL_B,lambda:None)
    def test_missing_browser_abstains(self):
        r=run_browser_workflow(SRC,BIND,DECL_B,trusted=True,executable_path="/nonexistent/frontreviewer-browser")
        self.assertEqual(r["status"],"UNAVAILABLE")
        self.assertIsNone(r["workflow_report"])
    def test_embedded_declaration_no_execution(self):
        w=copy.deepcopy(DECL);w.pop("source_sha256")
        payload=json.dumps({"binding":REQ,"workflow":w})
        html=HTML+'<script type="application/json" data-frontreviewer-adapter>'+payload+'</script>'
        e=read_embedded_adapter(html)
        self.assertEqual(e["status"],"AUTHORED_BINDINGS_NOT_EXECUTED")
        self.assertEqual(e["workflow"]["source_sha256"],sha(html))
        self.assertEqual(review_html(html)["embedded_adapter"]["status"],e["status"])
        self.assertIsNone(read_embedded_adapter(HTML))
        with self.assertRaises(ValueError):read_embedded_adapter(html+html)
    def test_unscoped_action_not_joined(self):
        r=review_html('<section><input data-field="n" aria-label="N"></section><button data-action="save">Save</button>')
        a=r["adapter_candidates"]
        self.assertEqual(a["summary"]["declared_action_markers"],1)
        self.assertEqual(a["summary"]["unscoped_candidates"],1)
        self.assertEqual(a["regions"][0]["actions"]["commit"],[])
if __name__=="__main__":unittest.main()
