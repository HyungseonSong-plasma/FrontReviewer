import unittest
from pathlib import Path
from frontreviewer.html_extractor import extract_html,sha
from frontreviewer.html_review import review_html
from frontreviewer.browser_capture import capture_html,SCHEMA

def check(report,prop):
    return [r for r in report["selected_audit"]["requirements"] if r["property"]==prop]

def capture(source,dom,**extra):
    return {"schema":SCHEMA,"status":"CAPTURED","input_sha256":sha(source),"dom_sha256":sha(dom),"dom":dom,
            "measurements":{},"runtime_facts":[],"runtime_probes":[],"capture_origin":"SYNTHETIC_TEST",**extra}

class HTMLReviewTests(unittest.TestCase):
    def test_name_candidates_and_identity(self):
        html='<section><h2>Settings</h2><label for="x">Name</label><input id="x"><button><img alt="Add"></button><button></button><a id="dupe" href="#">Help</a><i id="dupe"></i><button aria-controls="missing">Open</button><template><i id="x"></i></template></section>'
        r=review_html(html)
        self.assertEqual([x["status"] for x in check(r,"source_name")].count("mismatch"),1)
        self.assertEqual([x["status"] for x in check(r,"id_integrity")].count("mismatch"),2)
        self.assertEqual([x["status"] for x in check(r,"reference_integrity")].count("mismatch"),1)
        self.assertEqual(r["source_inventory"]["regions"][0]["name_candidate"],"Settings")
        self.assertEqual(r["release_gate"],"INCOMPLETE_COVERAGE")
    def test_dynamic_source_diagnostics_provisional(self):
        r=review_html('<button aria-controls="later">Open</button><script>document.body.innerHTML="<button id= later>Added</button>"</script>')
        self.assertTrue(r["source_only_dynamic"])
        self.assertEqual(r["source_mismatch_classification"],"SOURCE_DIAGNOSTIC_NOT_RUNTIME_VERDICT")
        self.assertEqual(r["source_inventory"]["summary"]["controls"],1)
        self.assertEqual(r["source_inventory"]["summary"]["script_html_like_tokens"],1)
    def test_form_not_commit_by_name(self):
        r=review_html('<form><label>Query<input required></label><button>Search</button></form><form hidden><input aria-label="Value"><button>Save</button></form>')
        self.assertEqual(len(r["source_inventory"]["forms"]),2)
        self.assertEqual(len(check(r,"commit")),0)
        self.assertEqual(r["source_inventory"]["forms"][0]["commit_intent_candidates"],[])
        self.assertTrue(r["source_inventory"]["forms"][1]["hidden_by_markup"])
    def test_form_attribute_ownership(self):
        x=extract_html('<form id="f"><button form="g">Other</button></form><form id="g"></form><input form="f" required aria-label="X">')
        f,g=x["forms"]
        self.assertEqual(len(f["required_fields"]),1)
        self.assertEqual(len(f["submit_controls"]),0)
        self.assertEqual(len(g["submit_controls"]),1)
    def test_selected_rows_not_plain_table(self):
        r=review_html('<table><tr><td>normal</td></tr><tr aria-selected="false"><td>selectable</td></tr></table>')
        self.assertEqual(len(r["source_inventory"]["selectable_rows"]),1)
        self.assertEqual(check(r,"selection_target")[0]["status"],"unobserved")
        self.assertEqual(check(r,"keyboard_selection")[0]["status"],"unobserved")
        self.assertEqual(len(r["probe_plan"]),2)
    def test_complex_icon_abstains(self):
        r=review_html('<button><svg><use href="#a"></use></svg></button><button>+</button><input type="hidden">')
        self.assertEqual(len(check(r,"source_name")),1)
        self.assertEqual(len(r["source_inventory"]["diagnostics"]),2)
    def test_capture_binding_and_inventory(self):
        src='<script>/* render */</script>'
        dom='<html><body><button>Created</button></body></html>'
        packet=capture(src,dom)
        r=review_html(src,capture=packet)
        self.assertEqual(r["source_inventory"]["summary"]["controls"],0)
        self.assertEqual(r["rendered_inventory"]["summary"]["controls"],1)
        self.assertEqual(r["status"],"RENDERED_SNAPSHOT")
        self.assertEqual(r["capture_metadata"]["capture_origin"],"SYNTHETIC_TEST")
        for modified in (dict(packet,input_sha256="x"),dict(packet,dom=dom+" ")):
            with self.assertRaises(ValueError):review_html(src,capture=modified)
    def test_runtime_probes_bound_and_mapped(self):
        src='<script></script>';dom='<table><tr aria-selected="false"><td>One</td><td>Two</td></tr></table>'
        row=extract_html(dom,source_kind="RENDERED_DOM")["selectable_rows"][0]
        p={"id":"test","subject":row["subject"],"property":"selection_target","status":"observed","observed":"not_all_tested_noninteractive_cells_select",
           "evidence":{"source_sha256":sha(dom),"selector":row["selector"],"synthetic":True}}
        c=capture(src,dom,runtime_probes=[p])
        r=review_html(src,capture=c)
        self.assertEqual(check(r,"selection_target")[0]["status"],"mismatch")
        self.assertEqual(check(r,"keyboard_selection")[0]["status"],"unobserved")
        p["evidence"]["selector"]="wrong"
        with self.assertRaises(ValueError):review_html(src,capture=c)
    def test_no_browser_no_evidence(self):
        src='<button>Open</button>'
        c=capture_html(src,executable_path=Path("/nonexistent/test-browser"))
        self.assertEqual(c["status"],"UNAVAILABLE")
        r=review_html(src,capture=c)
        self.assertEqual(r["status"],"SOURCE_ONLY")
        self.assertEqual(r["summary"]["runtime_observed_probes"],0)
        with self.assertRaises(ValueError):review_html(src,capture=dict(c,dom=src))
    def test_interaction_opt_in(self):
        with self.assertRaises(ValueError):capture_html('<button>Open</button>',interactive=True)
    def test_no_partial_id_audit(self):
        with self.assertRaises(ValueError):extract_html('<div><p>Text</p></div>',max_nodes=1)
    def test_input_constraints_are_declared_only(self):
        x=extract_html('<label>Amount<input type="number" min="1" max="10" required disabled></label>')
        c=x["controls"][0]
        self.assertEqual(c["input_constraints"]["min"],"1")
        self.assertTrue(c["disabled_declared"])
        self.assertTrue(c["required_declared"])
    def test_embedded_json_not_executed(self):
        x=extract_html('<script type="application/json">{"not":"a model"}</script>')
        self.assertEqual(x["summary"]["declared_models"],0)
        self.assertEqual(x["summary"]["script_blocks"],0)
    def test_static_dom_capture_mismatch_is_markup_only(self):
        r=review_html('<button></button>')
        self.assertEqual(check(r,"source_name")[0]["status"],"mismatch")
        self.assertEqual(r["source_mismatch_classification"],"MARKUP_DIAGNOSTIC")
        self.assertEqual(r["release_gate"],"INCOMPLETE_COVERAGE")

if __name__=="__main__":unittest.main()

class ModelLinkTests(unittest.TestCase):
    def test_exact_links_not_domain_truth(self):
        from frontreviewer.html_review import match_model_markers
        m={"source":{"source_sha256":"test"},"operation_ids":["store"],"field_ids":["size"],
           "contexts":[{"id":"editor","required_actions":["store"],"required_fields":["size","other"]}]}
        inv=extract_html('<button data-action="store">Save</button><input data-field="size" aria-label="Size"><button data-action="other">Other</button>')
        result=match_model_markers([m],inv)[0]
        self.assertEqual(len(result["links"]),2)
        self.assertEqual(result["context_candidates"][0]["matched_count"],2)
        self.assertEqual(result["context_candidates"][0]["unmatched_identifiers_not_defects"],["other"])
        self.assertEqual(result["status"],"EXACT_MARKER_LINKS_CONTEXT_NOT_CONFIRMED")
