import copy
import unittest
from unittest.mock import patch
from frontreviewer.dependency_discovery import discover_dependencies
from frontreviewer.html_review import review_html
from frontreviewer.automatic_functional_binding import discover_functional_bindings,snapshot,run_automatic_bindings
from frontreviewer.functional_gap_verification import record_trial,verify_functional_gaps
from frontreviewer.functional_probe_runner import _walk

MODE="node_internal"
PROBE=discover_dependencies("<script>let x=1</script>",parser_mode=MODE)
AVAILABLE=PROBE["parser_status"]=="PARSED_BATCH"
def h(*,marker=True,listener=True,duplicate=False,maximum=True,initial="2"):
    markup='<input id="n" type="number" min="1" '+('max="10" ' if maximum else '')+'value="'+initial+'">'
    if duplicate:markup+=markup
    markup+='<output id="v" for="n" '+('data-projection="identity"' if marker else '')+'>2</output>'
    return markup+'<script>function draw(){document.getElementById("v").textContent=document.getElementById("n").value}'+('document.getElementById("n").addEventListener("input",draw)' if listener else '')+'</script>'
def review(html,**kwargs):return review_html(html,dependency_parser=MODE,**kwargs)
def source_report(r):return r["automatic_functional_binding"]
def states(r):return source_report(r)["counts"]

@unittest.skipUnless(AVAILABLE,"optional Acorn parser unavailable")
class AutomaticTests(unittest.TestCase):
    def test_auto_contract_binds_source_oracle(self):
        r=review(h());self.assertEqual(states(r),{"AUTO_BOUND":1})
        a=source_report(r)["automatic_bindings"][0]
        self.assertEqual(a["binding"]["steps"][1]["value"],"3")
        self.assertEqual(a["contract"]["checks"]["projection_current_or_stale"]["expected"],"3")
        self.assertEqual(next(x["value"] for x in reversed(a["binding"]["steps"]) if x["action"]=="fill"),"2")
        self.assertEqual(r["functional_gap_verification"]["repair_candidates"],[])
    def test_independent_oracle_even_without_listener(self):
        r=review(h(listener=False))
        self.assertEqual(states(r),{"AUTO_BOUND":1})
        self.assertEqual(source_report(r)["cases"][0]["root_action_candidates"],[])
    def test_no_inferred_expectation_from_existing_code(self):
        r=review(h(marker=False))
        self.assertEqual(states(r),{"CANDIDATE_PAIR_REQUIRES_ORACLE":1})
        self.assertEqual(source_report(r)["automatic_bindings"],[])
    def test_duplicate_source_id_withholds(self):
        r=review(h(duplicate=True));self.assertFalse(source_report(r)["automatic_bindings"])
        self.assertTrue(any(x["selector"] is None for x in source_report(r)["cases"][0]["root_action_candidates"]))
    def test_missing_bounds_withholds(self):
        r=review(h(maximum=False));self.assertFalse(source_report(r)["automatic_bindings"])
        self.assertEqual(source_report(r)["cases"][0]["oracle_status"],"STIMULUS_UNDETERMINED")
    def test_select_authored_options(self):
        html='<select id="n"><option value="b" selected>B</option><option value="a">A</option></select><output id="v" for="n" data-projection="identity">b</output><script>function draw(){document.getElementById("v").textContent=document.getElementById("n").value}document.getElementById("n").addEventListener("change",draw)</script>'
        r=review(html);b=source_report(r)["automatic_bindings"][0]["binding"]
        self.assertEqual(b["steps"][1]["action"],"select")
        self.assertEqual(b["steps"][1]["value"],"a")
    def test_domain_never_auto_bound(self):
        # Non-identity target even if adjacent to source.
        html=h().replace('for="n"','for="other"')
        self.assertFalse(source_report(review(html))["automatic_bindings"])
    def test_event_guard_scoped(self):
        html='<input data-field="x" type="number" value="2"><input data-field="y"><div id="v"></div><script>let x=0,y=0;document.addEventListener("input",e=>{const t=e.target;if(t.dataset.field==="x"){x=t.value;document.getElementById("v").textContent=x}if(t.dataset.field==="y"){y=t.value}})</script>'
        r=review(html);case=next(c for c in source_report(r)["cases"] if c["root"]=="x" and c["owner"]=="DOM #v")
        self.assertEqual([c["selector"] for c in case["root_action_candidates"]],['[data-field="x"]'])
    def test_shadowed_alias_not_matched(self):
        html='<input data-field="x"><div id="v"></div><script>let x=0;document.addEventListener("input",e=>{let t=e.target;t={dataset:{field:"x"},value:1};if(t.dataset.field==="x"){x=t.value;document.getElementById("v").textContent=x}})</script>'
        r=review(html);self.assertFalse(any(x["root_action_candidates"] for x in source_report(r)["cases"]))
    def test_switch_operation_route_specific(self):
        html='<button data-action="save">Save</button><button data-action="delete">Delete</button><script>let rows=1,saved=0;function valid(){if(rows>0)return true;return false}function commit(){saved=rows}function save(){if(!valid())return;commit()}function clear(){rows=0}function dispatch(a){switch(a){case "save":save();break;case "delete":clear();break}}document.addEventListener("click",e=>{let t=e.target.closest("button");if(t.dataset.action)dispatch(t.dataset.action)})</script>'
        r=review(html);case=next(c for c in source_report(r)["cases"] if c["owner"]=="Operation commit")
        self.assertIn('[data-action="save"]',[x["selector"] for x in case["operation_candidates"]])
        self.assertNotIn('[data-action="delete"]',[x["selector"] for x in case["operation_candidates"]])
    def test_template_hint_not_concrete(self):
        html='<div id="v"></div><script>let x=0;function markup(id){return \'<input data-field="\'+id+\'" data-part="count">\'}document.addEventListener("input",e=>{let t=e.target;if(t.dataset.field){x=t.value;document.getElementById("v").textContent=x}})</script>'
        r=review(html);c=next(c for c in source_report(r)["cases"] if c["root"]=="x")
        self.assertTrue(c["template_candidates"]);self.assertEqual(c["root_action_candidates"],[])
        self.assertTrue(any("data-field" in x["template"]["dynamic_markers"] for x in c["template_candidates"]))
    def test_snapshot_instantiates_exact_selector(self):
        html='<div id="v"></div><script>let x=0;document.addEventListener("input",e=>{let t=e.target;if(t.dataset.field){x=t.value;document.getElementById("v").textContent=x}})</script>'
        dom='<input data-field="x" data-part="start"><input data-field="x" data-part="count"><div id="v"></div>'
        r=review(html,functional_binding_snapshots=[snapshot(html,dom,name="sim",origin="SIMULATED_EVENT")])
        c=next(c for c in source_report(r)["cases"] if c["root"]=="x")
        sels={x["selector"] for x in c["root_action_candidates"]}
        self.assertEqual(sels,{'[data-field="x"][data-part="start"]','[data-field="x"][data-part="count"]'})
        self.assertEqual(c["same_surface_pairs"],["sim"])
        self.assertFalse(source_report(r)["automatic_bindings"])
    def test_no_cross_snapshot_pair(self):
        html='<script>let x=0;document.addEventListener("input",e=>{let t=e.target;if(t.dataset.field){x=t.value;document.getElementById("v").textContent=x}})</script>'
        ss=[snapshot(html,'<input data-field="x">',name="one",origin="SIMULATED_EVENT"),snapshot(html,'<div id="v"></div>',name="two",origin="SIMULATED_EVENT")]
        r=review(html,functional_binding_snapshots=ss)
        self.assertFalse(source_report(r)["cases"][0]["same_surface_pairs"])
    def test_no_background_modal_pair(self):
        html='<script>let x=0;document.addEventListener("input",e=>{let t=e.target;if(t.dataset.field){x=t.value;document.getElementById("v").textContent=x}})</script>'
        s=snapshot(html,'<input data-field="x"><dialog open><div id="v"></div></dialog>',name="dialog",origin="SIMULATED_EVENT")
        c=source_report(review(html,functional_binding_snapshots=[s]))["cases"][0]
        self.assertFalse(c["same_surface_pairs"])
    def test_foreign_snapshots_rejected(self):
        html=h();s=snapshot(html+" ","<input>",name="x",origin="SIMULATED_EVENT")
        r=review(html)
        with self.assertRaises(ValueError):discover_functional_bindings(html,r["functional_verification_plan"],r["dependency_discovery"],snapshots=[s])
    def test_tampered_snapshot_rejected(self):
        html=h();s=snapshot(html,"<input>",name="x",origin="SIMULATED_EVENT");s["dom"]="<div>"
        r=review(html)
        with self.assertRaises(ValueError):discover_functional_bindings(html,r["functional_verification_plan"],r["dependency_discovery"],snapshots=[s])
    def test_auto_execution_opt_in_recompile(self):
        html=h();r=review(html);p=r["functional_verification_plan"];d=r["dependency_discovery"];b=source_report(r)
        with self.assertRaises(ValueError):run_automatic_bindings(html,p,d,b)
        with patch("frontreviewer.functional_probe_runner.run_probe",return_value={"status":"UNAVAILABLE","trial":None}) as f:
            result=run_automatic_bindings(html,p,d,b,trusted_html=True)
            self.assertEqual(result["status"],"EXECUTION_UNAVAILABLE")
            self.assertEqual(result["trials"],[]);self.assertEqual(f.call_count,1)
    def test_missing_projection_simulated_counterexample(self):
        html=h(listener=False);r=review(html);a=source_report(r)["automatic_bindings"][0]
        # Stub locators emulate the source with an unwired listener. Not a browser.
        class Page:
            value="2";text="2"
            def locator(self,s):
                page=self
                class L:
                    def count(self):return 1
                    def is_visible(self):return True
                    def inner_text(self,timeout):return page.text
                    def input_value(self,timeout):return page.value
                    def fill(self,v):page.value=v
                    def blur(self):pass
                return L()
        obs,steps,error=_walk(Page(),a["binding"],a["contract"])
        self.assertIsNone(error)
        t=record_trial(a["contract"],execution_level="SIMULATED_EVENT",execution_id="synthetic-stub",observations=obs)
        result=verify_functional_gaps(r["functional_verification_plan"],[a["contract"]],[t])
        self.assertEqual(result["case_counts"],{"SIMULATED_GAP_CANDIDATE":1})
        self.assertFalse(result["repair_candidates"])
    def test_failed_baseline_stops_before_mutation(self):
        r=review(h());a=source_report(r)["automatic_bindings"][0]
        class Page:
            def locator(self,s):
                class L:
                    def count(self):return 1
                    def is_visible(self):return True
                    def inner_text(self,timeout):return "wrong"
                    def input_value(self,timeout):return "2"
                    def fill(self,v):raise AssertionError("must not fill")
                return L()
        obs,steps,error=_walk(Page(),a["binding"],a["contract"])
        self.assertEqual(steps,[0]);self.assertEqual(error["reason"],"PRECONDITION_FAILED")
    def test_invisible_observation_withheld(self):
        r=review(h());a=source_report(r)["automatic_bindings"][0]
        class Page:
            def locator(self,s):
                class L:
                    def count(self):return 1
                    def is_visible(self):return False
                return L()
        obs,steps,error=_walk(Page(),a["binding"],a["contract"])
        self.assertEqual(obs,{});self.assertIsNotNone(error)
    def test_handoff_no_unexecuted_repair(self):
        from frontreviewer.specification_completion import generation_handoff
        r=review(h());handoff=generation_handoff(r["specification_completion"])
        self.assertEqual(len(handoff["automatic_functional_binding"]["automatic_case_ids"]),1)
        self.assertEqual(handoff["functional_gap_repairs"],[])

class ParserOff(unittest.TestCase):
    def test_no_parser_does_not_claim_full_coverage(self):
        r=review_html(h(),dependency_parser="off")
        self.assertEqual(r["automatic_functional_binding"]["release_gate"],"NOT_EXECUTED")
        self.assertFalse(r["automatic_functional_binding"]["automatic_bindings"])
