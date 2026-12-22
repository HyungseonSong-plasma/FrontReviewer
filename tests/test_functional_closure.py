import unittest
from copy import deepcopy
from hashlib import sha256
import json

from frontreviewer.functional_closure import (
    derive_functional_closure, check_functional_closure, DESIGN, GUARDS, MATRIX, RULES
)
from frontreviewer.task_semantics import extract_task_semantics
from frontreviewer.specification_completion import complete_specification, generation_handoff, build_specification_prompt
from frontreviewer.html_review import review_html
from frontreviewer.functional_invariant_engine import CATALOG
from frontreviewer.standard_catalog import SOURCES

def caps(report):
    return {r["capability"] for r in report["requirements"]}

def req(report,cap,ctx=None):
    return next(r for r in report["requirements"] if r["capability"]==cap and (ctx is None or r["context_id"]==ctx))

def guards(r):
    return {g["id"] for g in r["open_guards"]}

def proof_facts(p):
    if "rule" not in p:return [p["fact"]]
    return [f for parent in p["premises"] for f in proof_facts(parent)]

def reseal(x,key):
    x[key]=sha256(json.dumps({k:v for k,v in x.items() if k!=key},sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode()).hexdigest()

def anchor(b,q):
    a=b.index(q);return {"start":a,"end":a+len(q),"quote":q}

def host_frame(b,identifier,scope,op,q,predicate,roles,modality="REQUESTED",polarity="AFFIRMED"):
    return {"id":identifier,"scope":scope,"operator":op,"span":anchor(b,q),"predicate":anchor(b,predicate),
            "roles":{k:anchor(b,v) for k,v in roles.items()},"modality":modality,"polarity":polarity}

def host(b,frames,links=()):
    return extract_task_semantics(b,mapping={"source_sha256":sha256(b.encode()).hexdigest(),"frames":frames,"links":list(links)})

def bridge(b,q="Sweep run",basis="LEXICAL_HYPOTHESIS"):
    return {"id":"hyp","kind":"batch_workset","basis":basis,"evidence":anchor(b,q)}

class FunctionalClosureTests(unittest.TestCase):
    def test_recursive_workset_closure(self):
        r=derive_functional_closure("Run each generated specimen")
        self.assertTrue({"workset_membership","work_item_binding","execution_arrangement","scheduler_contract",
                         "execution_mode_choice","concurrency_configuration","resource_plan","budget_and_demand",
                         "allocation_editor","allocation_feasibility"}<=caps(r))
        self.assertGreaterEqual(req(r,"allocation_editor")["derivation_depth"],5)
        self.assertGreaterEqual(r["counts"]["max_derivation_depth"],5)
        self.assertEqual(req(r,"execution_arrangement")["disposition"],"PRINCIPLE_REQUIRED")

    def test_workset_guards_survive_recursive_chain(self):
        r=derive_functional_closure("Run each generated specimen")
        self.assertEqual(guards(req(r,"allocation_editor")),{"shared_finite_resource","operator_allocation"})
        self.assertEqual(guards(req(r,"allocation_feasibility")),{"shared_finite_resource","allocation_accounting"})
        self.assertEqual(guards(req(r,"concurrency_configuration")),{"scheduling_choice","parallel_support"})
        self.assertEqual(req(r,"allocation_editor")["disposition"],"CONDITIONAL_OPTION")

    def test_guard_leaf_is_hypothetical_not_observed(self):
        r=derive_functional_closure("Execute multiple samples")
        q=req(r,"allocation_feasibility")
        leaves=proof_facts(q["proof"])
        self.assertIn(("context","guard:shared_finite_resource","hypothetical"),leaves)
        self.assertIn(("context","guard:allocation_accounting","hypothetical"),leaves)
        self.assertFalse(any(x[1].startswith("requires:") for x in leaves))

    def test_strict_proofs_never_use_hypothetical_guards(self):
        for brief in ("Execute multiple samples","Compare A with B","Allocate memory to jobs",
                      "Track when Y reaches X","Reserve a room for a group"):
            for q in derive_functional_closure(brief)["requirements"]:
                if q["derivation_lane"]=="STRUCTURAL_ONLY":
                    self.assertFalse(guards(q))
                    self.assertFalse(any(x[1].startswith("guard:") for x in proof_facts(q["proof"])))

    def test_no_single_run_scheduler_options(self):
        r=derive_functional_closure("Run one job")
        self.assertTrue({"execution_contract","execution_feedback"}<=caps(r))
        self.assertFalse({"workset_membership","execution_mode_choice","allocation_editor"}&caps(r))

    def test_plain_plural_not_count_semantics(self):
        r=derive_functional_closure("Run specimens")
        self.assertNotIn("workset_membership",caps(r))

    def test_all_quantifier_preserves_scope_not_parallel(self):
        r=derive_functional_closure("Run all jobs")
        self.assertEqual(req(r,"workset_membership")["disposition"],"PRINCIPLE_REQUIRED")
        self.assertEqual(req(r,"execution_mode_choice")["disposition"],"CONDITIONAL_OPTION")
        self.assertEqual(r["contexts"][0]["quantifiers"]["subject"]["kind"],"ALL")

    def test_async_not_assumed(self):
        r=derive_functional_closure("Run one job")
        self.assertEqual(guards(req(r,"job_lifecycle_view")),{"asynchronous_execution"})
        self.assertEqual(req(r,"job_lifecycle_contract")["disposition"],"DOMAIN_UNDETERMINED")

    def test_sparse_archetype_entire_chain_guarded(self):
        b="Sweep run 화면 만들어줘"
        r=derive_functional_closure(b,archetype_hypotheses=[bridge(b)])
        self.assertIn("allocation_editor",caps(r))
        self.assertTrue(all("workset_fans_out" in guards(x) for x in r["requirements"]))
        self.assertFalse(any(x["disposition"]=="PRINCIPLE_REQUIRED" for x in r["requirements"]))
        self.assertEqual(req(r,"allocation_editor")["context_kind"],"archetype")

    def test_legacy_scope_integration(self):
        p=complete_specification("Sweep run 화면 만들어줘")
        h=generation_handoff(p)
        self.assertIn("execution_mode_choice",{x["capability"] for x in h["closure_options"]})
        self.assertIn("allocation_contract",{x["capability"] for x in h["closure_domain_blockers"]})
        self.assertFalse(h["closure_requirements"])

    def test_no_archetype_guess_from_product_name(self):
        p=complete_specification("Zorble front-end 만들어줘")
        self.assertEqual(p["functional_closure"]["status"],"NO_SUPPORTED_CONTEXT")
        self.assertFalse(p["functional_closure"]["requirements"])

    def test_direct_frame_precedes_overlapping_archetype(self):
        b="Run each batch execution"
        semantics=extract_task_semantics(b)
        r=derive_functional_closure(b,semantics=semantics,archetype_hypotheses=[bridge(b,"batch execution")])
        self.assertEqual(req(r,"workset_membership")["context_kind"],"frame")
        self.assertEqual(r["skipped_contexts"][0]["reason"],"OVERLAPPING_FRAME_TAKES_PRECEDENCE")
        self.assertEqual(len(r["contexts"]),1)

    def test_host_empty_mapping_overrides_lexical_bridge(self):
        b="Sweep run"
        s=host(b,[])
        r=derive_functional_closure(b,semantics=s,archetype_hypotheses=[bridge(b)])
        self.assertFalse(r["requirements"])
        self.assertEqual(r["skipped_contexts"][0]["reason"],"HOST_INTERPRETATION_TAKES_PRECEDENCE")

    def test_foreign_archetype_anchor_rejected(self):
        b="Sweep run"
        h=bridge(b);h["evidence"]["quote"]="invented"
        with self.assertRaises(ValueError):derive_functional_closure(b,archetype_hypotheses=[h])

    def test_non_batch_archetype_not_bridge(self):
        b="Sweep run"
        h=bridge(b);h["kind"]="modal_dialog"
        with self.assertRaises(ValueError):derive_functional_closure(b,archetype_hypotheses=[h])

    def test_allocate_direct_contract_does_not_assume_shared_resource(self):
        r=derive_functional_closure("Allocate memory to workers")
        self.assertEqual(req(r,"recipient_resource_binding")["disposition"],"PRINCIPLE_REQUIRED")
        self.assertEqual(req(r,"assignment_contract")["disposition"],"DOMAIN_UNDETERMINED")
        self.assertFalse(guards(req(r,"assignment_contract")))
        self.assertEqual(guards(req(r,"allocation_contract")),{"shared_finite_resource"})
        self.assertNotIn("execution_mode_choice",caps(r))

    def test_temporal_analysis_recursive_requirements(self):
        r=derive_functional_closure("Track when measured flux reaches the threshold")
        self.assertTrue({"comparison_operands","comparison_contract","temporal_window","temporal_contract",
                         "occurrence_selection_contract","occurrence_result","no_match_vs_unknown","result_provenance"}<=caps(r))
        self.assertEqual(req(r,"no_match_vs_unknown")["disposition"],"PRINCIPLE_REQUIRED")
        self.assertEqual(req(r,"first_occurrence")["disposition"],"CONDITIONAL_OPTION")
        self.assertEqual(guards(req(r,"first_occurrence")),{"first_occurrence"})

    def test_first_invariant_keeps_domain_guard(self):
        r=derive_functional_closure("Track when X reaches Y")
        q=next(x for x in r["invariant_templates"] if x["kind"]=="first_qualifying_event")
        self.assertTrue(q["domain_contract_required"])
        self.assertEqual(guards(q),{"first_occurrence"})
        self.assertEqual(q["status"],"PROVISIONAL_INVARIANT")

    def test_comparison_not_implicitly_temporal(self):
        r=derive_functional_closure("Compare measured load with planned load")
        self.assertTrue({"comparison_result","comparison_contract"}<=caps(r))
        self.assertNotIn("first_occurrence",caps(r))

    def test_reservation_does_not_assume_capacity_or_time(self):
        r=derive_functional_closure("Reserve equipment for a lab")
        self.assertEqual(req(r,"reservation_binding")["disposition"],"PRINCIPLE_REQUIRED")
        self.assertEqual(guards(req(r,"reservation_availability")),{"scarce_reservation"})
        self.assertEqual(guards(req(r,"reservation_rejection_feedback")),{"scarce_reservation"})
        self.assertEqual(req(r,"reservation_conflict_policy")["disposition"],"DOMAIN_UNDETERMINED")

    def test_manage_does_not_invent_crud(self):
        r=derive_functional_closure("Manage records")
        self.assertNotIn("mutation_target",caps(r))
        self.assertNotIn("mutation_outcome",caps(r))
        self.assertEqual(req(r,"management_operation_contract")["disposition"],"DOMAIN_UNDETERMINED")

    def test_mutation_policy_and_guarded_refusal(self):
        r=derive_functional_closure("Update calibration")
        self.assertEqual(req(r,"mutation_contract")["disposition"],"DOMAIN_UNDETERMINED")
        self.assertFalse(req(r,"mutation_contract")["domain_decision_allowed"])
        self.assertEqual(guards(req(r,"invalid_commit_safety")),{"rejected_mutation"})
        self.assertIn("independent_authority",{x["kind"] for x in r["invariant_templates"]})

    def test_transfer_direction_and_policy(self):
        r=derive_functional_closure("Transfer parcels from intake to dispatch")
        self.assertTrue({"transfer_binding","transfer_contract","transfer_outcome"}<=caps(r))
        self.assertEqual(req(r,"transfer_contract")["disposition"],"DOMAIN_UNDETERMINED")
        self.assertEqual(r["contexts"][0]["participants"]["destination"]["quote"],"dispatch")
        self.assertNotIn("resource_plan",caps(r))

    def test_filter_needs_subset_census_not_mutation(self):
        r=derive_functional_closure("Filter specimens by collection date")
        self.assertIn("subset_result",caps(r))
        self.assertNotIn("mutation_target",caps(r))
        self.assertIn("collection_completeness",{x["kind"] for x in r["invariant_templates"]})

    def test_transform_result_revision_is_conditioned(self):
        r=derive_functional_closure("Convert raw images into previews")
        self.assertEqual(guards(req(r,"revision_handling")),{"mutable_source"})
        self.assertEqual(req(r,"input_output_binding")["disposition"],"PRINCIPLE_REQUIRED")

    def test_independent_frames_no_cross_scope_combination(self):
        r=derive_functional_closure("Select a device. View its readings.")
        self.assertNotIn("input_result_binding",caps(r))
        self.assertNotIn("identity_partition",caps(r))
        self.assertEqual(len({x["scope"] for x in r["contexts"]}),2)
        self.assertIn("operand_reference_contract",caps(r))

    def test_explicit_condition_does_not_prove_data_dependency(self):
        r=derive_functional_closure("When the user selects a specimen, view its readings")
        self.assertEqual(guards(req(r,"input_result_binding")),{"data_dependency"})
        self.assertEqual(guards(req(r,"identity_partition")),{"data_dependency","identity_dependency"})
        self.assertEqual(req(r,"input_result_binding")["context_kind"],"link")
        self.assertTrue(req(r,"input_result_binding")["activation"])
        self.assertEqual(req(r,"representation_source")["applicability_status"],"SCOPED_TASK_CONDITION")

    def test_condition_without_representational_target_does_not_invent_result_binding(self):
        r=derive_functional_closure("When the user selects a specimen, run analysis")
        self.assertIn("conditional_activation",caps(r))
        self.assertNotIn("input_result_binding",caps(r))

    def test_unresolved_conditional_activation_retained(self):
        b="View readings"
        s=host(b,[host_frame(b,"a","s","view",b,"View",{"subject":"readings"},"CONDITIONAL")])
        r=derive_functional_closure(b,semantics=s)
        self.assertEqual(req(r,"representation_source")["applicability_status"],"TASK_ACTIVATION_UNRESOLVED")

    def test_explicit_sequence_not_data_dependency(self):
        b="Select X then view Y"
        a=host_frame(b,"a","s","select","Select X","Select",{"subject":"X"})
        z=host_frame(b,"b","s","view","view Y","view",{"subject":"Y"})
        s=host(b,[a,z],[{"id":"l","source":"a","target":"b","kind":"explicit_sequence","span":anchor(b,b)}])
        r=derive_functional_closure(b,semantics=s)
        self.assertIn("ordered_workflow",caps(r))
        self.assertNotIn("input_result_binding",caps(r))

    def test_no_cross_frame_pool_even_same_scope(self):
        b="Select X then view Y"
        a=host_frame(b,"a","s","select","Select X","Select",{"subject":"X"})
        z=host_frame(b,"b","s","view","view Y","view",{"subject":"Y"})
        s=host(b,[a,z])
        r=derive_functional_closure(b,semantics=s)
        self.assertNotIn("input_result_binding",caps(r))

    def test_prohibition_no_positive_closure(self):
        r=derive_functional_closure("Do not delete records")
        self.assertEqual(r["requirements"],[])
        self.assertEqual(r["skipped_contexts"][0]["reason"],"PROHIBITION")

    def test_potential_conflict_abstains(self):
        r=derive_functional_closure("Delete records. Do not delete records.")
        self.assertNotIn("mutation_target",caps(r))
        self.assertIn("POTENTIAL_PROHIBITION_CONFLICT",{s["reason"] for s in r["skipped_contexts"]})

    def test_partial_host_frame_cannot_seed(self):
        b="Compare X"
        s=host(b,[host_frame(b,"a","s","compare",b,"Compare",{"left":"X"})])
        r=derive_functional_closure(b,semantics=s)
        self.assertFalse(r["requirements"])

    def test_resealed_semantic_facet_forgery_rejected(self):
        b="View X"
        s=extract_task_semantics(b)
        s["frames"][0]["facets"][0]["facet"]="execution"
        reseal(s,"semantics_sha256")
        with self.assertRaises(ValueError):derive_functional_closure(b,semantics=s)

    def test_foreign_source_rejected(self):
        s=extract_task_semantics("View X")
        with self.assertRaises(ValueError):derive_functional_closure("View Y",semantics=s)

    def test_integrity_and_guard_cache_isolation(self):
        b="Run each task"
        s=extract_task_semantics(b)
        r=derive_functional_closure(b,semantics=s)
        req(r,"allocation_editor")["proof"]["rule"]="tampered"
        with self.assertRaises(ValueError):check_functional_closure(b,s,r)
        r2=derive_functional_closure(b,semantics=s)
        self.assertNotEqual(req(r2,"allocation_editor")["proof"]["rule"],"tampered")
        check_functional_closure(b,s,r2)

    def test_bridge_receipt_not_interchangeable(self):
        b="Sweep run"
        s=extract_task_semantics(b);h=bridge(b)
        r=derive_functional_closure(b,semantics=s,archetype_hypotheses=[h])
        with self.assertRaises(ValueError):check_functional_closure(b,s,r)
        check_functional_closure(b,s,r,archetype_hypotheses=[h])

    def test_budget_omission_visible(self):
        r=derive_functional_closure("; ".join(["View X"]*196))
        self.assertEqual(r["status"],"PARTIAL_BUDGET")
        self.assertEqual(r["counts"]["omitted_contexts"],4)
        self.assertEqual(r["counts"]["contexts"],192)
        self.assertEqual(r["release_gate"],"INCOMPLETE_SPECIFICATION_AND_VERIFICATION")

    def test_partial_parse_not_full_coverage(self):
        r=derive_functional_closure("View X. Something unspecified.")
        self.assertEqual(r["task_coverage"]["unparsed_units"],1)
        self.assertIn("representation_source",caps(r))

    def test_research_queue_deduplicates_guard_per_context(self):
        r=derive_functional_closure("Run each task")
        q=[x for x in r["research_queue"] if x.get("guard_id")=="shared_finite_resource"]
        self.assertEqual(len(q),1)
        self.assertIn(req(r,"allocation_editor")["id"],q[0]["affected_requirements"])
        self.assertTrue(any(x.get("capability")=="allocation_contract" for x in r["research_queue"]))

    def test_catalog_references_and_invariants_valid(self):
        for _,_,target,gs in MATRIX:
            self.assertIn(target,DESIGN)
            self.assertTrue(set(gs)<=set(GUARDS))
        self.assertEqual(len({r.id for r in RULES}),len(RULES))
        for _,_,_,_,refs,inv in DESIGN.values():
            self.assertTrue(set(refs)<=set(SOURCES))
            self.assertTrue(set(inv)<=set(CATALOG))

    def test_generation_handoff_separates_dispositions(self):
        p=complete_specification("Run each task")
        h=generation_handoff(p)
        self.assertIn("execution_arrangement",{r["capability"] for r in h["closure_requirements"]})
        self.assertIn("allocation_editor",{r["capability"] for r in h["closure_options"]})
        self.assertIn("allocation_contract",{r["capability"] for r in h["closure_domain_blockers"]})
        prompt=build_specification_prompt(p)["prompt"]
        self.assertIn("allocation_editor",prompt)
        self.assertIn("Open assumptions — none established",prompt)
        self.assertIn("shared_finite_resource",prompt)

    def test_original_brief_closure_never_becomes_html_verification_fact(self):
        r=review_html("<h1>Prototype</h1>",original_brief="Run each task",dependency_parser="off")
        p=r["specification_completion"]
        self.assertTrue(p["functional_closure"]["requirements"])
        self.assertEqual(r["functional_verification_plan"]["source_sha256"],r["input_sha256"])
        self.assertNotEqual(p["functional_closure"]["source_sha256"],r["input_sha256"])
        self.assertFalse(r["functional_invariants"]["repair_candidates"])

    def test_html_without_brief_does_not_reverse_engineer_task_intent(self):
        r=review_html("<h1>Run each task</h1>",dependency_parser="off")
        self.assertNotIn("functional_closure",r["specification_completion"])
