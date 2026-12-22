import unittest
from copy import deepcopy
from frontreviewer.standard_discovery import (
    make_discovery_task,plan_research,provider_requests,ingest_receipts,
    screen_candidates,attach_discovery,classify_url,canonical_url,
    discover,prepare_discovery_generation,make_interpretation_task,
)
from frontreviewer.specification_completion import complete_specification, generation_handoff,build_specification_prompt

BRIEF="Internal private project RAVEN: make a file import view"
QUOTE="file import view"
def scope(brief=BRIEF,quote=QUOTE,id="import"):
    a=brief.index(quote)
    return {"id":id,"start":a,"end":a+len(quote),"quote":quote,"public_topic":"file upload interface","public_topic_attested":True}
def plan():
    return plan_research(make_discovery_task(BRIEF),[scope()])
def source(id="ref",request="request-5",url="https://design-system.service.gov.uk/components/file-upload/",retrieval="OPENED_PAGE_EXCERPT",excerpt="Use specific error messages for each file upload state."):
    return {"id":id,"request_id":request,"url":url,"title":"Fixture guide","section":"Relevant section","excerpt":excerpt,
            "retrieval":retrieval,"provider_ref":"fixture:opened","retrieved_on":"2026-12-22"}
def candidate(**kw):
    c={"scope":"import","capability":"file_error_recovery","proposal":"Make specific failures recoverable.","claim":"RECOMMENDED","transfer":"WITHIN_SCOPE","impact":"REVERSIBLE_DRAFT","dependency":None,
        "acceptance_test":"Trigger a supported failure and verify a specific error.","evidence":[{"receipt_id":"ref","quote":"Use specific error messages for each file upload state."}]}
    return {**c,**kw}

class DiscoveryTests(unittest.TestCase):
    def screen(self,p=None,src=None,c=None):
        p=p or plan();src=[source()] if src is None else src;c=[candidate()] if c is None else c
        return screen_candidates(p,ingest_receipts(p,src),c)
    def test_provider_only_sees_public_abstraction(self):
        p=plan();requests=provider_requests(p)
        self.assertEqual(len(requests),6)
        self.assertTrue(all(set(r)=={"id","query"} for r in requests))
        self.assertNotIn("RAVEN",str(requests))
        self.assertNotIn("file import view",str(requests))
    def test_abstention_no_search(self):
        self.assertEqual(provider_requests(plan_research(make_discovery_task(BRIEF),[])),[])
    def test_scope_requires_exact_anchor_and_attestation(self):
        for s in ({**scope(),"quote":"made up"},{**scope(),"public_topic_attested":False},{**scope(),"public_topic":"https://private.example/path"}):
            with self.assertRaises(ValueError):plan_research(make_discovery_task(BRIEF),[s])
    def test_no_scope_id_forwarded(self):
        p=plan_research(make_discovery_task(BRIEF),[scope(id="private-raven-token")])
        self.assertNotIn("private-raven-token",str(provider_requests(p)))
    def test_known_practice_provisional(self):
        r=self.screen()
        self.assertEqual(r["decisions"][0]["disposition"],"PRACTICE_DEFAULT")
        self.assertEqual(r["catalog_activation"],"NOT_EXECUTED")
        self.assertTrue(r["decisions"][0]["proof"])
    def test_source_snippet_held(self):
        self.assertEqual(self.screen(src=[source(retrieval="SEARCH_SNIPPET")])["counts"],{"INSUFFICIENT_EVIDENCE":1})
    def test_lookalike_domain_rejected(self):
        r=self.screen(src=[source(url="https://design-system.service.gov.uk.evil.example/components/file-upload/")])
        self.assertEqual(r["counts"],{"INSUFFICIENT_EVIDENCE":1})
        self.assertTrue(r["authority_review_queue"])
    def test_unknown_authority_is_not_auto_qualified(self):
        r=self.screen(src=[source(url="https://unknown.example/official-standard")])
        self.assertEqual(r["counts"],{"INSUFFICIENT_EVIDENCE":1})
    def test_normative_requires_imperative_and_scope(self):
        text="A web control must provide a visible focus indicator."
        s=source(url="https://html.spec.whatwg.org/multipage/test.html",excerpt=text)
        c=candidate(claim="REQUIRED",evidence=[{"receipt_id":"ref","quote":text}])
        self.assertEqual(self.screen(src=[s],c=[c])["counts"],{"STANDARD_BASELINE":1})
        c["transfer"]="TRANSFERABLE"
        self.assertEqual(self.screen(src=[s],c=[c])["counts"],{"CONDITIONAL_OPTION":1})
    def test_optional_normative_wording_not_mandatory(self):
        text="The accept attribute may be specified to give a hint."
        s=source(url="https://html.spec.whatwg.org/multipage/input.html",excerpt=text)
        c=candidate(claim="REQUIRED",evidence=[{"receipt_id":"ref","quote":text}])
        self.assertEqual(self.screen(src=[s],c=[c])["counts"],{"CONDITIONAL_OPTION":1})
    def test_platform_reference_not_universal_requirement(self):
        s=source(url="https://kubernetes.io/docs/example/")
        self.assertEqual(self.screen(src=[s])["counts"],{"CONDITIONAL_OPTION":1})
    def test_domain_gate_required(self):
        c=candidate(impact="DOMAIN_DEPENDENT",dependency="Actual product policy")
        self.assertEqual(self.screen(c=[c])["counts"],{"DOMAIN_UNDETERMINED":1})
        c["dependency"]=None
        with self.assertRaises(ValueError):self.screen(c=[c])
    def test_security_source_forces_domain_gate(self):
        s=source(url="https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html")
        r=self.screen(src=[s])
        self.assertEqual(r["counts"],{"DOMAIN_UNDETERMINED":1})
        self.assertTrue(r["decisions"][0]["dependency"])
    def test_unknown_receipt_or_wrong_quote_rejected(self):
        for e in ({"receipt_id":"missing","quote":"Use specific error messages for each file upload state."},{"receipt_id":"ref","quote":"Some unsupported policy"}):
            with self.assertRaises(ValueError):self.screen(c=[candidate(evidence=[e])])
    def test_cross_scope_evidence_does_not_leak(self):
        p=plan_research(make_discovery_task(BRIEF),[scope(),scope(id="other")])
        with self.assertRaises(ValueError):self.screen(p,c=[candidate(scope="other")])
    def test_conflicting_proposals_held(self):
        r=self.screen(c=[candidate(),candidate(proposal="Use a single generic failure.")])
        self.assertEqual(r["counts"],{"CONFLICT_UNRESOLVED":2})
        a=attach_discovery(complete_specification(BRIEF),r)
        self.assertEqual(a["discovery_overlay"]["applied_count"],0)
    def test_duplicate_receipts_not_multiple_votes(self):
        p=plan();s=source();s2={**s,"id":"second","url":s["url"]+"?utm_source=duplicate"}
        evidence=ingest_receipts(p,[s,s2])
        self.assertEqual(len(evidence["receipts"]),1)
    def test_invalid_url_and_unbound_query(self):
        for u in ("http://design-system.service.gov.uk/x","https://design-system.service.gov.uk@evil.example/x","https://127.0.0.1/doc","https://design-system.service.gov.uk/%2e%2e/test"):
            with self.assertRaises(ValueError):canonical_url(u)
        with self.assertRaises(ValueError):ingest_receipts(plan(),[source(request="fake")])
    def test_excerpt_length_limit(self):
        with self.assertRaises(ValueError):ingest_receipts(plan(),[source(excerpt=" ".join(["word"]*26))])
    def test_modified_receipts_rejected(self):
        p=plan();packet=ingest_receipts(p,[source()]);packet["receipts"][0]["excerpt"]="changed"
        with self.assertRaises(ValueError):screen_candidates(p,packet,[candidate()])
    def test_overlay_integrated_into_generation(self):
        r=self.screen()
        p=complete_specification(BRIEF,discovery_report=r)
        h=generation_handoff(p)
        self.assertEqual(p["discovery_overlay"]["applied_count"],1)
        self.assertTrue(any(d["capability"]=="file_error_recovery" for d in h["draft_requirements"]))
        self.assertIn("Make specific failures recoverable",build_specification_prompt(p)["prompt"])
        self.assertEqual(p["release_gate"],"INCOMPLETE_VERIFICATION")
        self.assertNotEqual(p["plan_sha256"],complete_specification(BRIEF)["plan_sha256"])
    def test_no_override_existing_standard(self):
        r=self.screen(c=[candidate(capability="keyboard")])
        p=complete_specification(BRIEF,discovery_report=r)
        self.assertEqual(p["discovery_overlay"]["applied_count"],0)
    def test_brief_binding(self):
        with self.assertRaises(ValueError):attach_discovery(complete_specification("Different task"),self.screen())
    def test_end_to_end_provider_and_partial_failure(self):
        calls=[]
        def provider(req):
            calls.append(req)
            if req["id"]=="request-1":raise RuntimeError("temporary failure")
            return [source()] if req["id"]=="request-5" else []
        r=prepare_discovery_generation(BRIEF,lambda t:[scope()],provider,lambda t:[candidate()])
        self.assertEqual(len(calls),6)
        self.assertEqual(r["retrieval_status"],"PARTIAL_OR_FAILED")
        self.assertEqual(r["specification"]["discovery_overlay"]["applied_count"],1)
        self.assertNotIn("RAVEN",str(calls))
    def test_provider_empty_does_not_fabricate(self):
        r=discover(BRIEF,lambda t:[scope()],lambda req:[],lambda t:self.fail("no evidence"))
        self.assertEqual(r["report"]["decisions"],[])
    def test_known_registry_not_mutated(self):
        from frontreviewer.standard_catalog import CATALOG_VERSION,ROWS
        before=tuple(ROWS)
        self.screen()
        self.assertEqual(tuple(ROWS),before)
