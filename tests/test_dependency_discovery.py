import json
import unittest
from frontreviewer.dependency_discovery import discover_dependencies,build_dependency_graph
from frontreviewer.consequence_reasoning import analyze_consequences
from frontreviewer.html_review import review_html
from frontreviewer.specification_completion import build_specification_prompt

def source(js):return '<div id="out"></div><script>'+js+'</script>'
PROBE=discover_dependencies(source("let x=0;"),parser_mode="node_internal")
AVAILABLE=PROBE["parser_status"]=="PARSED_BATCH"

@unittest.skipUnless(AVAILABLE,"optional Acorn adapter unavailable")
class DependencyTests(unittest.TestCase):
    def scan(self,js):
        h=source(js);r=discover_dependencies(h,parser_mode="node_internal")
        s=r["scripts"][0]
        self.assertEqual(s["status"],"PARSED")
        return h,r,s
    def edges(self,s):
        return {(e["kind"],s["symbols"].get(e["source"],{}).get("name",e["source"]),s["symbols"].get(e["target"],{}).get("name",e["target"])) for e in s["edges"]}
    def test_direct_flow(self):
        _,_,s=self.scan("let rows=[];let count=0;function update(){count=rows.length;}")
        self.assertIn(("DATA_FLOW_MAY","rows","count"),self.edges(s))
    def test_shadow(self):
        _,_,s=self.scan("let rows=[];let count=0;function update(rows){count=rows.length;}")
        self.assertNotIn(("DATA_FLOW_MAY","rows","count"),self.edges(s))
    def test_property_key(self):
        _,_,s=self.scan("let name='a';let state={};let target=0;function x(){target=state.name;}")
        self.assertIn(("DATA_FLOW_MAY","state","target"),self.edges(s))
        self.assertNotIn(("DATA_FLOW_MAY","name","target"),self.edges(s))
    def test_parameter_substitution(self):
        _,_,s=self.scan("let a=1,b=2,c=0;function derive(x){return x+b;}function update(){c=derive(a);}")
        self.assertIn(("DATA_FLOW_MAY","a","c"),self.edges(s))
        self.assertIn(("DATA_FLOW_MAY","b","c"),self.edges(s))
    def test_dom_alias(self):
        _,_,s=self.scan("let x=1;const el=id=>document.getElementById(id); function draw(){let out=el('out');out.textContent=x;}")
        self.assertIn(("STATE_PROJECTION_MAY","x","dom:out"),self.edges(s))
    def test_ambiguous_alias(self):
        _,_,s=self.scan("let x=1;function draw(q){let out=document.getElementById('out');out=q;out.textContent=x;}")
        self.assertFalse(any(e[0]=="STATE_PROJECTION_MAY" for e in self.edges(s)))
    def test_dynamic_id(self):
        _,_,s=self.scan("let x=1;function draw(id){document.getElementById(id).textContent=x;}")
        self.assertFalse(any(e[0]=="STATE_PROJECTION_MAY" for e in self.edges(s)))
    def test_dom_input(self):
        _,_,s=self.scan("let state=0;function read(){state=document.getElementById('out').value;}")
        self.assertIn(("DATA_FLOW_MAY","dominput:out","state"),self.edges(s))
    def test_boolean_guard(self):
        h,r,s=self.scan("let items=[],saved=[];function valid(){if(!items.length)return false;return true;}function commit(){saved=items;}function save(){if(!valid())return;commit();}")
        self.assertTrue(any(e["kind"]=="CONTROL_GUARD_MAY" and e["predicate_call"]["quote"]=="valid()" for e in s["edges"]))
        g=build_dependency_graph(h,r);c=analyze_consequences(g)
        self.assertTrue(any(e["capability"]=="revalidate_prerequisite" for e in c["requirements"]))
        self.assertTrue(all(e["status"]=="PROVISIONAL_CAPABILITY" and not e["has_unconditional_path"] for e in c["requirements"]))
    def test_no_boolean_no_guard(self):
        _,_,s=self.scan("let a=1,b=0;function valid(){return a;}function commit(){b=a;}function save(){if(!valid())return;commit();}")
        self.assertFalse(any(e["kind"]=="CONTROL_GUARD_MAY" for e in s["edges"]))
    def test_unicode_anchors(self):
        h,r,s=self.scan("let emoji='🙂';let a=1,b=0;function f(){b=a;}")
        for e in s["edges"]:
            a=e["sink"];self.assertEqual(h[a["start"]:a["end"]],a["quote"])
        build_dependency_graph(h,r)
    def test_reassignment(self):
        _,_,s=self.scan("let a=1,b=2,c=0;function get(){return a}get=()=>b;function f(){c=get()}")
        self.assertNotIn(("DATA_FLOW_MAY","a","c"),self.edges(s))
    def test_readonly_no_scenario(self):
        h,r,s=self.scan("const config=1;let count=0;function f(){count=config;}")
        self.assertEqual(build_dependency_graph(h,r)["scenarios"],[])
    def test_no_execution(self):
        _,_,s=self.scan("throw new Error('never executed');let a=1,b=0;function f(){b=a;}")
        self.assertIn(("DATA_FLOW_MAY","a","b"),self.edges(s))
    def test_no_cross_script_pooling(self):
        h=source("let a=1;")+"<script>let b=a;</script>"
        r=discover_dependencies(h,parser_mode="node_internal")
        self.assertEqual(build_dependency_graph(h,r)["edges"],[])
    def test_parse_error(self):
        r=discover_dependencies(source("let ="),parser_mode="node_internal")
        self.assertTrue(r["coverage"]["partial"])
        self.assertEqual(r["scripts"][0]["status"],"PARSE_OR_BUDGET_ERROR")
    def test_tamper_and_scope_budget(self):
        h,r,s=self.scan("let a=1,b=0,c=0;function f(){b=a;c=a;}")
        self.assertEqual(build_dependency_graph(h,r,max_edges=1)["adapter_status"],"INCOMPLETE_SCOPE_BUDGET")
        with self.assertRaises(ValueError):build_dependency_graph(h+" ",r)
        r["scripts"][0]["edges"].clear()
        with self.assertRaises(ValueError):build_dependency_graph(h,r)
    def test_review_integration(self):
        h=source("let a=1,b=0;function f(){b=a;}")
        report=review_html(h,dependency_parser="node_internal")
        self.assertEqual(report["static_consequence_reasoning"]["source_kind"],"STATIC_DEPENDENCY_HYPOTHESIS")
        self.assertIn("STATIC DEPENDENCY HYPOTHESES",build_specification_prompt(report["specification_completion"])["prompt"])
        self.assertNotEqual(report["consequence_reasoning"]["source_kind"],"STATIC_DEPENDENCY_HYPOTHESIS")

class CoverageTests(unittest.TestCase):
    def test_skip_non_executable_external(self):
        h='<script type="application/json">{"x":1}</script><script src="external.js"></script><template><script>let a=1;</script></template>'
        r=discover_dependencies(h)
        self.assertEqual(r["parser_status"],"NO_ELIGIBLE_INLINE_SCRIPT")
        self.assertTrue(r["coverage"]["partial"])
        self.assertEqual(r["coverage"]["statuses"]["EXTERNAL_NOT_FETCHED"],1)
    def test_parser_off(self):
        r=discover_dependencies(source("let a=1;"),parser_mode="off")
        self.assertEqual(r["parser_status"],"PARSER_DISABLED")
        self.assertTrue(r["coverage"]["partial"])
