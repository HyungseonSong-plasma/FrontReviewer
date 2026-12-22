import unittest, hashlib,json
from copy import deepcopy
from frontreviewer.semantic_feedback import make_task,validate_response,interpret_batch
from frontreviewer.report_interpretation import parse_sections,interpret_report

T="Closing an unsaved document loses edits"
B="### Description\nUnsaved document closed without warning and edits are lost.\n### Expected behavior\nAsk to save or discard before closing.\n"
def fixture(title=T,body=B):
    digest=hashlib.sha256(json.dumps([title,body],ensure_ascii=False,separators=(",",":")).encode()).hexdigest()
    return dict(title=title,body=body,html_url="https://github.com/example/app/issues/1"),dict(
        id="example/app#1",url="https://github.com/example/app/issues/1",content_sha256=digest,status="REPORTED_NOT_REPRODUCED",screening_flags=[])
def response(task):
    return dict(source_id=task["source_id"],content_sha256=task["content_sha256"],status="MAPPED",
                mapping=dict(conditions=[("operation","leave_editor"),("draft_state","unsaved")],
                observed=["exit_guard","silent_loss"],expected=["exit_guard","preserve_or_confirm"],
                summary="Closing loses edits",rationale="Preserve or confirm before loss."),
                anchors=[dict(role="context",field="title",quote="Closing an unsaved document",condition=["operation","leave_editor"]),
                         dict(role="context",field="title",quote="unsaved document",condition=["draft_state","unsaved"]),
                         dict(role="actual",field="body",quote="closed without warning and edits are lost"),
                         dict(role="expected",field="body",quote="Ask to save or discard before closing.")])

class SemanticTests(unittest.TestCase):
    def setUp(self):
        self.item,self.receipt=fixture()
        self.task=make_task(self.item,self.receipt)

    def test_provisional_grammar(self):
        x=interpret_report(self.item,self.receipt)
        self.assertEqual(x["status"],"PROVISIONAL_MAPPING")
        self.assertEqual(x["mapping"]["pattern"],"edit.exit_guard")
    def test_no_actual(self):
        item,receipt=fixture(body="### Expected behavior\nAsk to save before closing.")
        self.assertEqual(interpret_report(item,receipt)["reason"],"MISSING_SEPARATE_ACTUAL_EXPECTED")
    def test_reversal_abstain(self):
        item,receipt=fixture(body="### Actual\nUnsaved document closed without warning and edits are lost.\n### Expected\nClose without warning.")
        self.assertEqual(interpret_report(item,receipt)["status"],"NEEDS_INTERPRETATION")
    def test_code_fence_not_heading(self):
        s,reason=parse_sections("```\n### Expected behavior\nFake.\n```\n### Actual\nReal.")
        self.assertEqual(reason,"MISSING_SEPARATE_ACTUAL_EXPECTED")
    def test_repeated_actual_abstain(self):
        self.assertEqual(parse_sections("### Actual\nA\n### Actual\nB\n### Expected\nC")[1],"AMBIGUOUS_REPEATED_SECTION")
    def test_source_digest(self):
        self.item["body"]+="x"
        with self.assertRaises(ValueError):interpret_report(self.item,self.receipt)
    def test_adapter_anchors(self):
        r=validate_response(self.task,response(self.task))
        self.assertEqual(r["status"],"ANCHORED_PROVISIONAL_MAPPING")
        self.assertEqual(r["semantic_validity"],"NOT_EVALUATED")
        self.assertTrue(all("quote" not in a for a in r["anchors"]))
    def test_unknown_quote(self):
        r=response(self.task);r["anchors"][2]["quote"]="invented quote"
        with self.assertRaises(ValueError):validate_response(self.task,r)
    def test_same_actual_expected_anchor(self):
        r=response(self.task);r["anchors"][3].update(field="body",quote=r["anchors"][2]["quote"])
        with self.assertRaises(ValueError):validate_response(self.task,r)
    def test_missing_condition_anchor(self):
        r=response(self.task);del r["anchors"][1]
        with self.assertRaises(ValueError):validate_response(self.task,r)
    def test_flagged_not_task(self):
        self.receipt["screening_flags"]=["possibly_invalid"]
        with self.assertRaises(ValueError):make_task(self.item,self.receipt)
    def test_ref_mismatch(self):
        r=response(self.task);r["source_id"]="other/repo#2"
        with self.assertRaises(ValueError):validate_response(self.task,r)
    def test_abstention(self):
        x=interpret_batch([self.task],lambda t:dict(source_id=t["source_id"],content_sha256=t["content_sha256"],status="ABSTAIN",reason="No UI report"))
        self.assertEqual(x[0]["status"],"ABSTAIN")
    def test_adapter_rejection(self):
        self.assertEqual(interpret_batch([self.task],lambda t:{})[0]["status"],"REJECTED_ADAPTER_RESPONSE")
    def test_task_url_mismatch(self):
        self.item["html_url"]="https://github.com/elsewhere/app/issues/1"
        with self.assertRaises(ValueError):make_task(self.item,self.receipt)

if __name__=="__main__":unittest.main()
