import unittest
from copy import deepcopy
from hashlib import sha256
import json
from unittest.mock import patch

from frontreviewer import counterexample_models as m
from frontreviewer.counterexample_discovery import (
    MODELS,RULES,GUARDS,discover_counterexamples,check_counterexamples,_analysis,_resolve
)
from frontreviewer.functional_closure import DESIGN,GUARDS as FC_GUARDS
from frontreviewer.functional_invariant_engine import CATALOG
from frontreviewer.specification_completion import complete_specification,generation_handoff,build_specification_prompt
from frontreviewer.html_review import review_html

def report(b):
    return complete_specification(b)["counterexample_discovery"]
def model(r,name):
    return next(c for c in r["cases"] if c["model"]==name)
def names(r):
    return {c["model"] for c in r["cases"]}
def guards(c):
    return {g["id"] for g in c["open_guards"]}
def reseal(report,key):
    report[key]=sha256(json.dumps({k:v for k,v in report.items() if k!=key},sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode()).hexdigest()

class ProjectionModelTests(unittest.TestCase):
    def test_overlap_oracle_compute_peak_not_sum(self):
        serial={"budget":3,"demands":[2,2],"start_slots":[0,1],"durations":[1,1]}
        parallel={**serial,"start_slots":[0,0]}
        self.assertEqual(m.peak_accounting(serial),"feasible")
        self.assertEqual(m.peak_accounting(parallel),"infeasible")
        self.assertEqual(m.reserved_accounting(serial),"infeasible")
        self.assertEqual(m.reserved_accounting(parallel),"infeasible")

    def test_overlap_minimum_requires_two_independent_fields(self):
        r=m.analyze_projection(m.overlap_worlds(),["budget","demands"],["start_slots","durations"],m.peak_accounting)
        self.assertEqual(r["status"],"SEPARABLE_CONTRAST")
        self.assertEqual(r["minimum_extensions"],[["start_slots","durations"]])
        self.assertEqual(r["extension_subsets_tested"],3)
        self.assertGreater(r["conflicting_pair_count"],0)

    def test_every_reported_separator_actually_separates(self):
        for name,d in MODELS.items():
            if d["kind"]!="projection":continue
            with self.subTest(name=name):
                result=_analysis(name)
                worlds=getattr(m,d["world_builder"])()
                oracle=getattr(m,d["oracle"])
                for extension in result["minimum_extensions"]:
                    signatures={}
                    for w in worlds:
                        key=json.dumps([w[k] for k in d["baseline_fields"]+tuple(extension)],sort_keys=True)
                        value=oracle(w)
                        if key in signatures:self.assertEqual(signatures[key],value)
                        signatures[key]=value
                    # Remove each field: the separator must become insufficient
                    # on at least one pair in the bounded model.
                    for field in extension:
                        reduced=tuple(k for k in extension if k!=field)
                        reduced_result=m.analyze_projection(worlds,d["baseline_fields"]+reduced,[],oracle)
                        self.assertEqual(reduced_result["status"],"UNSEPARATED_CONTRAST")

    def test_minimum_cardinality_keeps_alternative_sets(self):
        r=m.analyze_projection(m.outcome_worlds(),["item_count","terminal_count"],["failed_count","item_states"],m.outcome_oracle)
        self.assertEqual(r["minimum_extensions"],[["failed_count"],["item_states"]])

    def test_projection_witness_raw_outcomes(self):
        worlds=m.overlap_worlds()
        r=m.analyze_projection(worlds,["budget","demands"],["start_slots","durations"],m.peak_accounting)
        for w in r["witnesses"]:
            self.assertEqual({k:w["world_a"][k] for k in r["baseline_fields"]},w["same_projection"])
            self.assertEqual({k:w["world_b"][k] for k in r["baseline_fields"]},w["same_projection"])
            self.assertEqual(m.peak_accounting(w["world_a"]),w["expected_a"])
            self.assertEqual(m.peak_accounting(w["world_b"]),w["expected_b"])
            self.assertNotEqual(w["expected_a"],w["expected_b"])

    def test_unseparated_contrast_not_success(self):
        worlds=[{"a":1,"hidden":0,"x":3},{"a":1,"hidden":1,"x":3}]
        r=m.analyze_projection(worlds,["a"],["x"],lambda w:w["hidden"])
        self.assertEqual(r["status"],"UNSEPARATED_CONTRAST")
        self.assertFalse(r["separation_verified_in_model"])
        self.assertEqual(_resolve(r["status"],False)[0],"ABSTRACT_MODEL_UNRESOLVED")

    def test_already_separated_no_contrast_not_product_pass(self):
        r=m.analyze_projection([{"a":0},{"a":1}],["a"],[],lambda w:w["a"])
        self.assertEqual(r["status"],"NO_CONTRAST_IN_MODEL")
        self.assertFalse(r["separation_verified_in_model"])
        self.assertEqual(_resolve(r["status"],False)[0],"NO_MODEL_CONTRAST_ESTABLISHED")

    def test_degenerate_positive_control(self):
        r=m.analyze_projection([{"a":0},{"a":1}],[],["a"],lambda _:0)
        self.assertEqual(r["status"],"DEGENERATE_MODEL")
        self.assertEqual(r["positive_control"],"DEGENERATE")

    def test_duplicate_worlds_rejected(self):
        with self.assertRaises(ValueError):m.analyze_projection([{"a":1},{"a":1}],[],["a"],lambda w:w["a"])

    def test_field_budget_rejected(self):
        with self.assertRaises(ValueError):m.analyze_projection([{"a":1}],["a"],["a"],lambda w:w["a"])
        with self.assertRaises(ValueError):m.analyze_projection([{"a":1}],["bad"],[],lambda w:w["a"])
        with self.assertRaises(ValueError):m.analyze_projection([{"a":i} for i in range(129)],[],["a"],lambda w:w["a"])

    def test_world_order_does_not_change_minimum_partition(self):
        a=m.analyze_projection(m.overlap_worlds(),["budget","demands"],["start_slots","durations"],m.peak_accounting)
        b=m.analyze_projection(list(reversed(m.overlap_worlds())),["budget","demands"],["start_slots","durations"],m.peak_accounting)
        for k in ("status","minimum_extensions","conflicting_pair_count","collision_group_count"):
            self.assertEqual(a[k],b[k])

    def test_policy_same_world_divergence(self):
        r=m.analyze_policies(m.occurrence_worlds(),{"first":m.earliest,"last":m.latest})
        self.assertEqual(r["status"],"POLICY_DIVERGENCE")
        self.assertIsNone(r["selected_policy"])
        for w in r["witnesses"]:
            self.assertEqual(m.earliest(w["same_world"]),w["expected_a"])
            self.assertEqual(m.latest(w["same_world"]),w["expected_b"])

    def test_identical_policies_not_a_divergence(self):
        r=m.analyze_policies([{"a":0},{"a":1}],{"a":lambda w:w["a"],"b":lambda w:w["a"]})
        self.assertEqual(r["status"],"NO_POLICY_DIVERGENCE_IN_MODEL")
        self.assertEqual(r["divergent_world_count"],0)
        self.assertFalse(r["witnesses"])

    def test_coverage_match_does_not_establish_first(self):
        w={"requested_slots":[0,1,2],"visible_matches":[1],"covered_slots":[1,2]}
        self.assertEqual(m.coverage_oracle(w),"match")
        self.assertEqual(m.first_coverage_oracle(w),"first_indeterminate")
        w["covered_slots"]=[0,1,2]
        self.assertEqual(m.first_coverage_oracle(w),"first:1")

    def test_same_empty_matches_different_coverage(self):
        a={"requested_slots":[0,1],"visible_matches":[],"covered_slots":[0,1]}
        self.assertEqual(m.coverage_oracle(a),"verified_no_match")
        self.assertEqual(m.coverage_oracle({**a,"covered_slots":[1]}),"indeterminate")

    def test_tie_precision_oracle_abstains(self):
        w={"event_ids":["a","b"],"event_days":[1,1],"within_day_times":[None,None]}
        self.assertEqual(m.tie_oracle(w),"order_indeterminate")
        self.assertEqual(m.tie_oracle({**w,"within_day_times":[2,1]}),"b")

    def test_asof_policy_independent_availability(self):
        a={"event_time":1,"cutoff":2,"available_time":1}
        self.assertEqual(m.asof_oracle(a),"known_as_of")
        self.assertEqual(m.asof_oracle({**a,"available_time":3}),"not_yet_known")
        self.assertEqual(m.asof_oracle({**a,"available_time":None}),"availability_unknown")

    def test_retry_oracle_never_claims_automatic_safe_retry(self):
        w={"last_report":"uncertain","retry_requested":True,"effect_status":"not_applied"}
        self.assertEqual(m.commit_oracle(w),"known_not_applied_check_retry_policy")
        self.assertEqual(m.commit_oracle({**w,"effect_status":"unknown"}),"reconcile_before_retry")
        self.assertEqual(m.commit_oracle({**w,"effect_status":"applied"}),"already_applied_no_duplicate")

    def test_late_response_scope_and_generation_both_matters(self):
        w={"active_scope":"a","active_generation":2,"response_scope":"a","response_generation":1,"payload":10}
        self.assertEqual(m.response_oracle(w),"stale_do_not_present_current")
        self.assertEqual(m.response_oracle({**w,"response_scope":"b"}),"other_scope_do_not_present_current")
        self.assertEqual(m.response_oracle({**w,"response_generation":2}),"eligible_for_current_projection")

    def test_policy_input_explicit_zero_not_missing(self):
        self.assertEqual(m.input_required({"supplied":0}),"use_explicit")
        self.assertEqual(m.input_default({"supplied":0}),"use_explicit")
        self.assertNotEqual(m.input_required({"supplied":None}),m.input_default({"supplied":None}))

class CounterexampleDiscoveryTests(unittest.TestCase):
    def test_all_model_references_valid(self):
        self.assertEqual(len(RULES),len(MODELS))
        for d in MODELS.values():
            self.assertTrue(set(d["parents"])<=set(DESIGN))
            self.assertTrue(set(d["covered_by"])<=set(DESIGN))
            self.assertTrue(set(d["guards"])<=set(GUARDS))
            self.assertTrue(set(d["invariants"])<=set(CATALOG))

    def test_all_roster_models_have_non_degenerate_controls(self):
        for name,d in MODELS.items():
            with self.subTest(name=name):
                r=_analysis(name)
                if d["kind"]=="projection":
                    self.assertEqual(r["status"],"SEPARABLE_CONTRAST")
                    self.assertTrue(r["minimum_extensions"])
                    self.assertEqual(r["positive_control"],"OUTCOMES_VARY")
                else:
                    self.assertEqual(r["status"],"POLICY_DIVERGENCE")
                    self.assertTrue(r["witnesses"])

    def test_sparse_sweep_refines_schedule_coupling(self):
        r=report("Sweep run 화면 만들어줘")
        c=model(r,"overlap_capacity")
        self.assertEqual(c["status"],"DESIGN_REFINEMENT_CANDIDATE")
        self.assertEqual(c["capability"],"schedule_coupled_resource_feasibility")
        self.assertEqual(c["formal_obligation"]["minimum_distinguishing_information_alternatives"],[["start_slots","durations"]])
        self.assertFalse(c["repair_eligible"])
        self.assertEqual(c["implementation_status"],"NOT_OBSERVED")

    def test_all_inherited_and_new_guards_retained(self):
        c=model(report("Sweep run 화면 만들어줘"),"overlap_capacity")
        self.assertEqual(guards(c),{"workset_fans_out","shared_finite_resource","allocation_accounting","overlap_accounting"})
        self.assertEqual(c["disposition"],"CONDITIONAL_OPTION")
        self.assertTrue(any(x["capability"]=="allocation_contract" for x in c["domain_contracts"]))

    def test_principia_trigger_and_resolution_proofs(self):
        c=model(report("Run each task"),"overlap_capacity")
        self.assertEqual(c["trigger_proof"]["rule"],"CE.trigger.overlap_capacity")
        self.assertEqual(c["resolution_proof"]["rule"],"CE.separable_uncovered")
        self.assertEqual(len(c["trigger_requirement_ids"]),2)
        self.assertTrue(c["analysis"]["model_trace_sha256"])

    def test_existing_workset_obligation_stressed_not_duplicate(self):
        c=model(report("Run each task"),"workset_membership_reconciliation")
        self.assertEqual(c["status"],"COVERAGE_STRESS_CASE")
        self.assertTrue(c["covered_requirement_ids"])
        self.assertEqual(c["resolution_proof"]["rule"],"CE.separable_covered")

    def test_capacity_policy_is_not_decided(self):
        c=model(report("Run each task"),"capacity_accounting_policy")
        self.assertEqual(c["status"],"DOMAIN_POLICY_UNDETERMINED")
        self.assertIsNone(c["analysis"]["selected_policy"])
        self.assertIsNone(c["resolved_domain_policy"])
        self.assertTrue(c["covered_requirement_ids"])
        self.assertEqual(c["resolution_proof"]["rule"],"CE.policy_divergence")

    def test_single_run_no_workset_model(self):
        r=report("Run one job")
        self.assertNotIn("overlap_capacity",names(r))
        self.assertNotIn("dependency_dispatch",names(r))

    def test_independent_frames_not_pooled(self):
        r=report("Run one job. Allocate memory to workers.")
        self.assertNotIn("overlap_capacity",names(r))
        self.assertNotIn("capacity_accounting_policy",names(r))
        self.assertIn("preflight_revision",names(r))

    def test_stock_temporal_coverage_policy_and_refinements(self):
        r=report("Track when output reaches the threshold")
        self.assertEqual(model(r,"coverage_absence")["status"],"COVERAGE_STRESS_CASE")
        self.assertEqual(model(r,"earliest_prefix_coverage")["status"],"COVERAGE_STRESS_CASE")
        self.assertEqual(model(r,"event_order_precision")["status"],"DESIGN_REFINEMENT_CANDIDATE")
        self.assertEqual(guards(model(r,"event_order_precision")),{"first_occurrence","fine_event_order"})
        self.assertEqual(guards(model(r,"knowledge_cutoff")),{"historical_as_of_goal"})
        self.assertEqual(model(r,"occurrence_selection_policy")["status"],"DOMAIN_POLICY_UNDETERMINED")

    def test_static_compare_does_not_trigger_historical_policies(self):
        r=report("Compare A with B")
        self.assertEqual(names(r),{"comparison_predicate_policy"})

    def test_reservation_revalidation_requires_availability_guard(self):
        c=model(report("Reserve a room for a team"),"reservation_commit")
        self.assertEqual(guards(c),{"scarce_reservation","availability_changes"})
        self.assertEqual(c["analysis"]["minimum_extensions"],[["current_remaining"]])

    def test_transfer_reconciliation_not_automatic_rollback(self):
        c=model(report("Transfer parcels from intake to dispatch"),"transfer_partial_outcome")
        self.assertEqual(c["analysis"]["minimum_extensions"],[["source_present","destination_present"]])
        self.assertIn("without assuming automatic rollback",c["proposal"])
        self.assertEqual(guards(c),{"partial_uncertain_transfer"})

    def test_mutation_concurrent_and_uncertain_models(self):
        r=report("Update calibration")
        self.assertEqual(names(r),{"concurrent_draft","uncertain_commit_retry"})
        self.assertEqual(guards(model(r,"uncertain_commit_retry")),{"uncertain_commit_retry"})

    def test_management_does_not_invent_mutation(self):
        r=report("Manage inventory")
        self.assertNotIn("uncertain_commit_retry",names(r))
        self.assertNotIn("concurrent_draft",names(r))
        self.assertEqual(r["status"],"NO_SUPPORTED_MODEL")

    def test_link_requires_existing_dependency_and_identity_assumptions(self):
        r=report("When the user selects a specimen, view its readings")
        c=model(r,"late_response")
        self.assertEqual(c["context_kind"],"link")
        self.assertEqual(guards(c),{"data_dependency","identity_dependency","overlapping_latest_responses"})
        self.assertTrue(c["activation"])
        self.assertEqual(set(c["analysis"]["minimum_extensions"][0]),{"active_generation","response_scope","response_generation"})

    def test_separate_selection_view_no_cross_scope_late_model(self):
        r=report("Select a device. View its readings.")
        self.assertNotIn("late_response",names(r))

    def test_input_policy_no_default_guessed(self):
        c=model(report("Enter sample count"),"missing_input_policy")
        self.assertEqual(c["status"],"DOMAIN_POLICY_UNDETERMINED")
        self.assertEqual(c["analysis"]["selected_policy"],None)

    def test_subset_covered_not_new_feature(self):
        c=model(report("Filter specimens by tag"),"subset_empty_vs_unavailable")
        self.assertEqual(c["status"],"COVERAGE_STRESS_CASE")
        self.assertEqual(c["analysis"]["minimum_extensions"],[["retrieval_status"]])

    def test_prohibition_and_unknown_goal_abstain(self):
        for b in ("Do not delete records","Zorble front-end 만들어줘"):
            r=report(b)
            self.assertFalse(r["cases"])
            self.assertEqual(r["status"],"NO_SUPPORTED_MODEL")
            self.assertEqual(r["release_gate"],"INCOMPLETE_SPECIFICATION_AND_VERIFICATION")

    def test_upstream_unparsed_coverage_preserved(self):
        r=report("Compare X with Y. Something unspecified.")
        self.assertEqual(r["upstream_coverage"]["task_coverage"]["unparsed_units"],1)

    def test_model_without_scenario_visible(self):
        r=report("View X")
        self.assertEqual(r["status"],"NO_SUPPORTED_MODEL")
        self.assertTrue(r["contexts_without_model"])

    def test_foreign_report_rejected(self):
        p=complete_specification("Run each task")
        with self.assertRaises(ValueError):
            check_counterexamples("Run one task",p["task_semantics"],p["functional_closure"],p["counterexample_discovery"])

    def test_resealed_closure_forgery_rejected(self):
        b="Run each task";p=complete_specification(b)
        c=deepcopy(p["functional_closure"])
        c["requirements"][0]["open_guards"]=[]
        reseal(c,"closure_sha256")
        with self.assertRaises(ValueError):
            discover_counterexamples(b,semantics=p["task_semantics"],closure=c)

    def test_cached_analysis_not_mutable_by_output(self):
        b="Run each task";p=complete_specification(b)
        r=p["counterexample_discovery"]
        model(r,"overlap_capacity")["analysis"]["minimum_extensions"].clear()
        with self.assertRaises(ValueError):
            check_counterexamples(b,p["task_semantics"],p["functional_closure"],r)
        self.assertTrue(model(report(b),"overlap_capacity")["analysis"]["minimum_extensions"])

    def test_budget_omission_explicit(self):
        with patch("frontreviewer.counterexample_discovery.MAX_CASES",2):
            r=report("Run each task")
            self.assertEqual(r["status"],"PARTIAL_BUDGET")
            self.assertEqual(r["counts"]["cases"],2)
            self.assertGreater(r["counts"]["omitted_cases"],0)

    def test_research_dedup_and_domain_blockers(self):
        r=report("Sweep run 화면 만들어줘")
        qs=[x for x in r["research_queue"] if x.get("guard_id")=="workset_fans_out"]
        self.assertEqual(len(qs),1)
        self.assertEqual(len(qs[0]["affected_cases"]),len(r["cases"]))
        self.assertTrue(any(q["status"]=="NEEDS_AUTHORITATIVE_CONTEXT" for q in r["research_queue"]))

    def test_handoff_separate_candidate_stress_policy(self):
        p=complete_specification("Run each task")
        h=generation_handoff(p)
        self.assertIn("overlap_capacity",names({"cases":h["counterexample_refinements"]}))
        self.assertIn("workset_membership_reconciliation",names({"cases":h["counterexample_stress_cases"]}))
        self.assertIn("capacity_accounting_policy",names({"cases":h["counterexample_policy_blockers"]}))
        prompt=build_specification_prompt(p)["prompt"]
        self.assertIn("ABSTRACT COUNTEREXAMPLES",prompt)
        self.assertIn("Neither selected",prompt)
        self.assertIn("start_slots",prompt)

    def test_invariants_provisional_and_guarded(self):
        r=report("Run each task")
        c=model(r,"overlap_capacity")
        t=next(x for x in r["invariant_templates"] if x["case_id"]==c["id"])
        self.assertEqual(t["kind"],"aggregate_allocation")
        self.assertEqual(t["status"],"PROVISIONAL_INVARIANT")
        self.assertTrue(t["domain_contract_required"])
        self.assertEqual(guards(t),guards(c))

    def test_html_lane_not_runtime_repair(self):
        r=review_html("<h1>Prototype</h1>",original_brief="Run each task",dependency_parser="off")
        ce=r["specification_completion"]["counterexample_discovery"]
        self.assertTrue(ce["cases"])
        self.assertFalse(any(c["repair_eligible"] for c in ce["cases"]))
        self.assertFalse(r["functional_invariants"]["repair_candidates"])
        self.assertNotEqual(ce["source_sha256"],r["input_sha256"])

    def test_html_without_brief_does_not_invent_original_intent(self):
        r=review_html("<h1>Run each task</h1>",dependency_parser="off")
        self.assertNotIn("counterexample_discovery",r["specification_completion"])

class DesignProjectionTests(unittest.TestCase):
    def fixture(self,source,fields,coverage="DECLARED_COMPLETE_SCOPE",source_kind="DESIGN_TEXT"):
        from frontreviewer.counterexample_design_projection import make_design_projection_task
        p=complete_specification("Run each task")
        ce=p["counterexample_discovery"];c=model(ce,"overlap_capacity")
        task=make_design_projection_task(ce,source,source_kind=source_kind)
        def span(q):
            a=source.index(q);return {"start":a,"end":a+len(q),"quote":q}
        mapping={k:task[k] for k in ("counterexample_sha256","design_sha256","source_kind")}
        mapping["bindings"]=[{"case_id":c["id"],"coverage":coverage,"scope_span":span(source),
                              "reason":"Explicit fixture scope interpretation","roles":{k:span(k.replace("_"," ")) for k in fields}}]
        return p,ce,mapping

    def test_seeded_design_contrast_and_corrected_information(self):
        from frontreviewer.counterexample_design_projection import review_design_projection
        a="Show budget and demands."
        p,ce,b=self.fixture(a,("budget","demands"))
        r=review_design_projection(ce,a,b)
        self.assertEqual(r["rows"][0]["status"],"DECLARED_PROJECTION_CONTRAST")
        self.assertEqual(r["rows"][0]["candidate_extensions"],[["start_slots","durations"]])
        z="Show budget, demands, start slots and durations."
        _,ce,b=self.fixture(z,("budget","demands","start_slots","durations"))
        q=review_design_projection(ce,z,b)
        self.assertEqual(q["rows"][0]["status"],"BOUND_INFORMATION_SEPARATES_MODEL")
        self.assertFalse(q["rows"][0]["repair_eligible"])

    def test_partial_mapping_not_absence(self):
        from frontreviewer.counterexample_design_projection import review_design_projection
        a="Show budget and demands."
        _,ce,b=self.fixture(a,("budget","demands"),coverage="PARTIAL_SCOPE")
        r=review_design_projection(ce,a,b)
        self.assertEqual(r["rows"][0]["status"],"PARTIAL_PROJECTION_UNRESOLVED")
        self.assertEqual(r["rows"][0]["candidate_extensions"],[])

    def test_unbound_case_and_policy_not_resolved(self):
        from frontreviewer.counterexample_design_projection import review_design_projection
        a="Show budget and demands."
        _,ce,b=self.fixture(a,("budget","demands"))
        b["bindings"]=[]
        r=review_design_projection(ce,a,b)
        self.assertFalse(r["rows"])
        self.assertGreater(r["counts"]["unbound_cases"],0)
        self.assertTrue(r["policy_case_ids"])

    def test_foreign_or_invented_design_span_rejected(self):
        from frontreviewer.counterexample_design_projection import review_design_projection
        a="Show budget and demands."
        _,ce,b=self.fixture(a,("budget","demands"))
        with self.assertRaises(ValueError):review_design_projection(ce,a+" ",b)
        b["bindings"][0]["roles"]["budget"]["quote"]="invented"
        with self.assertRaises(ValueError):review_design_projection(ce,a,b)

    def test_policy_case_cannot_be_resolved_by_roles(self):
        from frontreviewer.counterexample_design_projection import review_design_projection
        a="Show budget and demands."
        _,ce,b=self.fixture(a,("budget","demands"))
        b["bindings"][0]["case_id"]=model(ce,"capacity_accounting_policy")["id"]
        with self.assertRaises(ValueError):review_design_projection(ce,a,b)

    def test_projection_handoff_and_html_separate_from_runtime(self):
        from frontreviewer.specification_completion import attach_counterexample_design_projection
        a="<section>Show budget and demands.</section>"
        p,ce,b=self.fixture(a,("budget","demands"),source_kind="HTML_SOURCE")
        projected=attach_counterexample_design_projection(p,a,b,source_kind="HTML_SOURCE")
        self.assertIn("DECLARED_PROJECTION_CONTRAST",build_specification_prompt(projected)["prompt"])
        r=review_html(a,original_brief="Run each task",counterexample_design_mapping=b,dependency_parser="off")
        q=r["specification_completion"]["counterexample_design_projection"]
        self.assertEqual(q["rows"][0]["status"],"DECLARED_PROJECTION_CONTRAST")
        self.assertEqual(q["design_sha256"],r["input_sha256"])
        self.assertFalse(r["functional_invariants"]["repair_candidates"])
