import json
import unittest
from frontreviewer.functional_completion import infer_functional_gaps
from frontreviewer.html_extractor import extract_html
from frontreviewer.html_review import review_html

def model_html(*,collection=True,linked=True,capacity=True,declared=None,explicit=False):
    # A different domain and opaque names: the result cannot depend on QPX.
    def f(label,source="user",unit="pages"):
        return dict(kind="number",label=label,source=source,unit=unit,evidence="fixture")
    op=dict(label="Configure",role="navigate",availability="available",effect="open_b" if linked and not explicit else "custom",evidence="fixture")
    if explicit:op["target_context"]="b"
    m={"schema_version":1,"operations":{"z":op},"fields":{"x":f("Image size"),"y":f("Worker memory","resource_capacity" if capacity else "user","GB")},
       "contexts":{"a":{"goal":"Generate render variants","actions":["z"],"fields":["x"],"sweep_fields":["x"] if collection else []},
                   "b":{"goal":"Configure workers","actions":[],"fields":["y"],"functional_capabilities":declared or {}}}}
    return '<script type="application/json">'+json.dumps({"model":m})+'</script>'

class FunctionalCompletionTests(unittest.TestCase):
    def check(self,**kw):
        return infer_functional_gaps(extract_html(model_html(**kw)))
    def test_inference_transfers_to_image_rendering(self):
        r=self.check()
        self.assertEqual(r["contract_gap_count"],6)
        self.assertEqual(r["workflows"][0]["parallel_backend"],"UNVERIFIED")
        self.assertTrue(all(c["proof"] and c["verification"] for c in r["workflows"][0]["capabilities"]))
    def test_single_not_flagged(self):
        self.assertEqual(self.check(collection=False)["workflows"],[])
    def test_unlinked_not_pooled(self):
        self.assertEqual(self.check(linked=False)["workflows"],[])
    def test_numeric_noncapacity_not_inferred(self):
        self.assertEqual(self.check(capacity=False)["workflows"],[])
    def test_declared_fixed_policy_is_not_control_gap(self):
        r=self.check(declared={"execution_policy":{"policy":"Always serial; no operator decision"}})
        c=next(c for c in r["workflows"][0]["capabilities"] if c["capability"]=="execution_policy")
        self.assertEqual(c["status"],"DECLARED_NEEDS_RUNTIME_VERIFICATION")
        self.assertIsNone(c["proposal"])
        self.assertEqual(r["contract_gap_count"],5)
    def test_blank_declaration_does_not_satisfy(self):
        self.assertEqual(self.check(declared={"execution_policy":{"policy":" "}})["contract_gap_count"],6)
    def test_explicit_link(self):
        self.assertEqual(self.check(explicit=True)["contract_gap_count"],6)
    def test_unstructured_html_is_not_pass(self):
        r=infer_functional_gaps(extract_html("<h1>Batch</h1><button>Run</button>"))
        self.assertEqual(r["status"],"NO_SUPPORTED_WORKFLOW_EVIDENCE")
    def test_review_integration(self):
        self.assertEqual(review_html(model_html())["functional_completion"]["contract_gap_count"],6)

if __name__=="__main__":unittest.main()
