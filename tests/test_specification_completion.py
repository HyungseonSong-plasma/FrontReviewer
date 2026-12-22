import unittest
from copy import deepcopy
from frontreviewer.specification_completion import complete_specification,make_specification_task,generation_handoff,build_specification_prompt
from frontreviewer.html_extractor import extract_html
from frontreviewer.html_review import review_html
from frontreviewer.standard_catalog import SOURCES,ROWS

def decision(plan,id):return next(d for d in plan["decisions"] if d["capability"]==id)

class SpecificationCompletionTests(unittest.TestCase):
    def test_sparse_batch_prompt_derives_consequence(self):
        p=complete_specification("Sweep 실행 화면 만들어줘")
        self.assertEqual(decision(p,"workset_identity")["disposition"],"PRACTICE_DEFAULT")
        self.assertEqual(decision(p,"resource_planning_hypothesis")["disposition"],"CONDITIONAL_OPTION")
        self.assertEqual(decision(p,"scheduler_contract")["disposition"],"DOMAIN_UNDETERMINED")
        self.assertTrue(decision(p,"scheduler_contract")["proof"])
    def test_sparse_record_prompt_no_mutation_permission(self):
        p=complete_specification("프로젝트 관리 화면 만들어줘")
        self.assertEqual(decision(p,"discover_records")["disposition"],"PRACTICE_DEFAULT")
        self.assertEqual(decision(p,"mutation_permissions")["disposition"],"DOMAIN_UNDETERMINED")
        self.assertEqual(decision(p,"collection_navigation")["disposition"],"CONDITIONAL_OPTION")
    def test_form_defaults_and_hard_boundary(self):
        p=complete_specification("설정 화면 만들어줘")
        self.assertEqual(decision(p,"validation_feedback")["disposition"],"STANDARD_BASELINE")
        self.assertEqual(decision(p,"recoverable_draft")["disposition"],"PRACTICE_DEFAULT")
        self.assertEqual(decision(p,"field_semantics")["disposition"],"DOMAIN_UNDETERMINED")
    def test_vague_no_invention(self):
        p=complete_specification("front-end 시안 만들어줘")
        self.assertTrue(p["unknown_goal"])
        self.assertEqual(p["counts"],{"STANDARD_BASELINE":2})
    def test_reference_distinct_from_normative(self):
        p=complete_specification("batch run interface")
        for s in decision(p,"execution_policy")["sources"]:
            self.assertEqual(p["sources"][s]["class"],"PLATFORM_REFERENCE")
        self.assertEqual(p["sources"]["wcag22"]["class"],"NORMATIVE_WEB_STANDARD")
    def test_custom_interpretation_exact_span(self):
        b="Create something for managing lab specimens"
        q="managing lab specimens"
        start=b.index(q)
        s={"id":"specimens","kind":"record_collection","start":start,"end":start+len(q),"quote":q}
        p=complete_specification(b,semantic_scopes=[s])
        self.assertFalse(p["unknown_goal"])
        self.assertEqual(decision(p,"discover_records")["scope"],"specimens")
        self.assertEqual(decision(p,"discover_records")["action"],"DRAFT_PROVISIONALLY_IF_SCOPE_APPLIES")
        with self.assertRaises(ValueError):complete_specification(b,semantic_scopes=[{**s,"quote":"invented"}])
    def test_semantic_abstain_does_not_use_lexical(self):
        self.assertTrue(complete_specification("batch run",semantic_scopes=[])["unknown_goal"])
    def test_source_form_and_explicit_modal_separate(self):
        p=review_html('<form><input name="x"></form><dialog aria-modal="true"></dialog>')["specification_completion"]
        self.assertTrue(decision(p,"dialog_navigation")["scope"].startswith("modal:"))
        self.assertTrue(decision(p,"input_labels")["scope"].startswith("form:"))
        q=complete_specification(inventory=extract_html("<dialog></dialog>"))
        self.assertFalse(any(d["capability"]=="dialog_navigation" for d in q["decisions"]))
    def test_explicit_read_only_preserved(self):
        b="Read-only project management; no create or edit."
        p=complete_specification(b);h=generation_handoff(p)
        self.assertEqual(h["original_brief"],b)
        self.assertTrue(any(d["capability"]=="mutation_permissions" for d in h["domain_blockers"]))
        self.assertFalse(any(d["capability"]=="draft_commit" for d in h["draft_requirements"]))
    def test_blockers_not_in_draft(self):
        p=complete_specification("resource allocation")
        h=generation_handoff(p)
        self.assertTrue(h["domain_blockers"])
        self.assertTrue(all(d["disposition"]!="DOMAIN_UNDETERMINED" for d in h["draft_requirements"]))
        self.assertEqual(p["release_gate"],"INCOMPLETE_VERIFICATION")
    def test_research_queue_does_not_assert_domain_values(self):
        p=complete_specification("Sweep 실행 화면 만들어줘")
        q=next(q for q in p["research_queue"] if q["capability"]=="scheduler_contract")
        self.assertEqual(q["status"],"NEEDS_AUTHORITATIVE_CONTEXT")
        self.assertIn("contract",q["question"])
        self.assertEqual(complete_specification("front-end 시안 만들어줘")["research_queue"][-1]["status"],"NEEDS_TASK_CONTEXT")
    def test_changed_plan_rejected(self):
        p=complete_specification("batch run");p["decisions"][0]["proposal"]="invent"
        with self.assertRaises(ValueError):generation_handoff(p)
    def test_generation_prompt_contains_evidence_and_separate_blockers(self):
        b="Make a sweep page"
        p=complete_specification(b);out=build_specification_prompt(p)
        self.assertIn(b,out["prompt"])
        self.assertIn("Domain decisions — leave unresolved",out["prompt"])
        self.assertIn("PLATFORM_REFERENCE",out["prompt"])
    def test_catalog_references_valid_and_unique(self):
        ids=set()
        for _,id,disposition,_,sources,_,dependency in ROWS:
            self.assertNotIn(id,ids);ids.add(id)
            self.assertTrue(all(s in SOURCES for s in sources))
            if disposition=="STANDARD_BASELINE":self.assertTrue(all(SOURCES[s]["class"]=="NORMATIVE_WEB_STANDARD" for s in sources))
            if disposition=="DOMAIN_UNDETERMINED":self.assertTrue(dependency)
    def test_task_declares_bounded_scope_vocabulary(self):
        t=make_specification_task("build me something")
        self.assertIn("batch_workset",t["kinds"])
        self.assertIn("task_sha256",t)
