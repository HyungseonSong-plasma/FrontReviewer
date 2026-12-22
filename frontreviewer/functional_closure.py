"""Guarded, recursive task-to-capability closure before UI generation.

Principia computes two finite closures: declared structural facts only, and
those facts plus explicitly hypothetical applicability guards. Requirements
are obligations to satisfy, never assertions of implemented functionality.
The UI adapter keeps scope, conditional activation, blockers and proof
provenance. No app names, numerical limits, training data or UI templates.
"""
from __future__ import annotations

from collections import Counter
from copy import deepcopy
from functools import lru_cache
from hashlib import sha256
import json

from principia import audit, rule
from .task_semantics import extract_task_semantics, check_task_semantics
from .functional_invariant_engine import CATALOG as INVARIANTS, DOMAIN_ONLY
from .standard_catalog import SOURCES

SCHEMA = "frontreviewer.functional-closure/0.1"
RULESET_VERSION = "FC.0.1"
MAX_CONTEXTS = 192
MAX_REQUIREMENTS = 4096

# Hypothetical premises are never input facts asserting actual capabilities.
# Each question must be independently resolved before the guarded suggestion
# can become an unconditional design contract (a later policy stage).
GUARDS = {
    "workset_fans_out": "Does this provisional batch/workset archetype really denote execution over multiple distinct work items?",
    "scheduling_choice": "Does the workset have relevant alternative scheduling modes (including multiple eligible items where needed) that an operator can choose?",
    "parallel_support": "Do dependencies and the scheduler permit concurrent execution with configurable concurrency?",
    "shared_finite_resource": "Do the relevant items compete for a finite shared resource whose budget is meaningful to this workflow?",
    "operator_allocation": "Can the operator configure resource allocations rather than only observe an automatic allocation?",
    "allocation_accounting": "Is an independent accounting policy available for the relevant simultaneous/reserved demand?",
    "observable_job_outcomes": "Does the execution contract expose separately attributable item outcomes?",
    "asynchronous_execution": "Does execution outlive the interaction and expose a lifecycle?",
    "multiple_records": "Is the managed subject a collection requiring retrieval of individual records?",
    "scarce_reservation": "Does reserving the resource compete for finite quantity, time slots or another exclusive entitlement?",
    "first_occurrence": "Does the analysis goal or authoritative specification define the first qualifying event as the desired occurrence?",
    "data_dependency": "Does changing the antecedent actually change the data or identity scope of the consequent, rather than only its activation?",
    "identity_dependency": "Is the dependent result partitioned by a selected identity established by the domain contract?",
    "rejected_mutation": "Can this operation be rejected under an independently established prerequisite or authority policy?",
    "remote_observation": "Does data retrieval have pending, failure or incomplete-data states?",
    "mutable_source": "Can the authoritative inputs change after a derived representation exists?",
}

# Capability declarations are original engineering propositions, not
# universal external standards. References point to the already-reviewed
# catalog and are optional evidence context, not proof of applicability.
# Format: (kind, proposal, independent acceptance question, domain evidence,
#          reference IDs, supported invariant kinds).
DESIGN = {
    "value_capture": ("principle","Represent the requested input and its current value in the owning task.","Change the intended input; can the operation consume that value rather than an unrelated one?",None,(),()),
    "input_contract": ("domain","Resolve requiredness, type, units, permitted values and missing-input meaning.","Validate an independently known valid, invalid and missing value.","Actual input schema and domain meanings",(),()),
    "selection_binding": ("principle","Keep the selected alternative attached to the action or representation it controls.","Change the selection; does subsequent behavior refer to that selected alternative?",None,(),()),
    "representation_source": ("principle","Distinguish the representation from the authoritative information it describes.","Read the source and displayed representation independently; do they agree?",None,(),()),
    "observation_scope": ("principle","Identify what is observed and within which scope or window.","Change the requested scope; do observations remain within that scope?",None,(),()),
    "observation_contract": ("domain","Resolve the source, coverage, freshness and unit/time semantics of the observations.","Compare coverage and freshness with an independently established data contract.","Observation source, coverage and freshness contract",(),()),
    "retrieval_feedback": ("principle","Represent pending, failed and incomplete retrieval separately from an empty successful result when those states are possible.","Simulate an unavailable source and a genuinely empty successful source; distinguish their outcomes.",None,(),()),
    "managed_subject_scope": ("principle","Identify the managed subject and the operation the requested task is meant to support; do not assume a full CRUD lifecycle.","Can the user locate or identify the intended managed subject?",None,(),()),
    "collection_inspection": ("principle","Provide a way to find and inspect relevant collection members without assuming mutation permissions.","Locate an item in a representative collection and inspect the correct member.",None,("carbon_table","fiori_objects"),()),
    "management_operation_contract": ("domain","Establish permitted operations, ownership and lifecycle before enabling mutation.","Verify the actual allowed operations rather than treating a management label as permission.","Ownership, permitted actions and lifecycle contract",("fiori_objects",),()),
    "comparison_operands": ("principle","Bind the two comparison operands, their correspondence and scope explicitly.","Reverse or change one operand and independently establish which inputs were compared.",None,(),()),
    "comparison_contract": ("domain","Resolve comparison predicate, compatible units, alignment and treatment of missing values; do not choose them from labels.","Test boundary conditions against an independently specified comparison.","Actual predicate, alignment, units and missing-value policy",(),()),
    "comparison_result": ("principle","Represent the comparison outcome with its operands and distinguish an indeterminate comparison from a determinate one.","Use incompatible or missing observations and distinguish that outcome from a valid comparison.",None,(),()),
    "temporal_window": ("principle","Identify the observation window and any relevant reference event for temporal evaluation; preserve their relationship to the comparison.","Change the observation window and verify results do not use observations outside the chosen window.",None,(),()),
    "temporal_contract": ("domain","Resolve ordering, start/end inclusion, timezone or granularity, coverage and event eligibility.","Test an event on each boundary and an incomplete observation interval against a known policy.","Time window, event eligibility, ordering and completeness contract",(),()),
    "occurrence_result": ("principle","Represent the qualifying occurrence or lack of a determinate result while preserving the tested predicate and window.","Exercise a qualifying event and an observation set where a determinate result cannot be established.",None,(),()),
    "occurrence_selection_contract": ("domain","If multiple events qualify, establish which occurrence or set of occurrences answers the user goal; do not infer first, last or all.","Give several qualifying events and compare the result against the independently chosen occurrence rule.","Occurrence selection policy and treatment of multiple qualifying events",(),()),
    "no_match_vs_unknown": ("principle","Distinguish a verified absence of a qualifying event from missing, incomplete or incompatible evidence.","Contrast complete coverage with no match against incomplete coverage with the same visible records.",None,(),()),
    "first_occurrence": ("principle","When the task calls for the first qualifying event, find it in the eligible ordered window rather than use an arbitrary or latest match.","Provide multiple qualifying events inside and outside the independently defined window; check the earliest eligible one.",None,(),("first_qualifying_event",)),
    "result_provenance": ("principle","Associate derived results with the actual operands, scope and source revision that produced them.","Change source inputs; can a previous result still be identified by its original basis?",None,(),()),
    "revision_handling": ("principle","Refresh the affected derived representation or clearly mark an older result stale; preserve independent historical information.","Change a mutable input after result creation and test freshness and preservation.",None,(),("revision_freshness","historical_immutability")),
    "execution_contract": ("domain","Resolve which execution actions, prerequisites and lifecycle the actual runner supports before enabling real execution.","Exercise supported and unsupported actions against the actual runner.","Execution API, prerequisites, lifecycle and supported actions",(),()),
    "execution_feedback": ("principle","Represent the outcome or current readiness of the requested execution without inventing status values.","Attempt an established executable task and a rejected one; distinguish their outcomes.",None,(),()),
    "workset_membership": ("principle","Identify the set of work items covered by the requested per-item or multiple execution.","Change the generated membership; verify the plan refers to the intended workset.",None,("slurm_array","k8s_jobs"),()),
    "work_item_binding": ("principle","Bind item-specific configuration and outcomes to stable item references within the workset; reconcile membership changes.","Reorder or replace items and check configuration is not silently transferred to another item.",None,("slurm_array","k8s_jobs"),("identity_partition","collection_completeness")),
    "execution_arrangement": ("principle","Represent how the workset is executed, separating total work count from any actual simultaneous execution allowance; fixed or managed policies may be read-only.","Contrast work count with the verified execution arrangement without implying that count equals concurrency.",None,("slurm_array","k8s_jobs"),()),
    "scheduler_contract": ("domain","Establish work dependencies, supported ordering, concurrency and control capabilities before claiming a configurable execution policy.","Check the proposed scheduling representation against an independent scheduling contract.","Runner ordering, dependency, independence and concurrency contract",("slurm_array","k8s_jobs"),()),
    "execution_mode_choice": ("principle","If the operator can change execution policy, represent the supported choices (e.g. sequential or concurrent) and their consequences.","Select each supported policy and verify its meaning; do not expose unsupported modes.",None,("slurm_array","k8s_jobs"),()),
    "concurrency_configuration": ("principle","If concurrency is supported and configurable, represent the applicable simultaneous-work bound separately from work count.","Use a workset larger than an independently supported bound and check the configured arrangement.",None,("slurm_array","k8s_jobs"),()),
    "recipient_resource_binding": ("principle","Associate each allocation with its resource and intended recipient; preserve the association on changes.","Change the recipient or allocation scope and check the resource mapping remains correct.",None,(),()),
    "assignment_contract": ("domain","Resolve the resource, recipient eligibility and supported assignment operation before enabling a real allocation.","Verify the assignment against independent resource and recipient rules.","Resource types, permissible recipients and supported assignment contract",(),()),
    "resource_plan": ("principle","When the workflow consumes finite shared resources, represent allocation planning at the actual owning scope, including automatic/read-only planning if appropriate.","Identify the shared budget and the recipients whose demand is considered.",None,("k8s_resources",),()),
    "budget_and_demand": ("principle","Separate the available budget from the resource demand or allocation attributable to each recipient.","Change the recipient set or budget and verify that the resource view distinguishes both quantities.",None,("k8s_resources",),()),
    "allocation_contract": ("domain","Establish resource units, capacity, allocation limits, reservation/overcommit and accounting policy. Do not invent hardware values.","Test allocated amounts and actual resource capacity against the verified accounting rules.","Actual resource inventory, units, per-item constraints and shared-accounting contract",("k8s_resources",),()),
    "allocation_editor": ("principle","If allocation is operator-controlled, provide recipient-scoped allocation adjustment; otherwise retain an automatic or read-only arrangement.","Change an allowed recipient allocation and verify its association and configured policy.",None,("k8s_resources",),()),
    "allocation_feasibility": ("principle","Check the applicable aggregate allocation policy before allowing a consequential action; never assume all demands sum or all resources may be overcommitted.","Construct individually acceptable demands with a collectively infeasible plan under the independent policy.",None,("k8s_resources",),("aggregate_allocation",)),
    "item_outcomes": ("principle","If item outcomes are observable, expose their attribution and aggregate workset result without inventing completion semantics.","Supply distinct item outcomes and verify none are reported under the wrong item.",None,("k8s_jobs",),()),
    "job_lifecycle_view": ("principle","For asynchronous work, represent the actual lifecycle and readiness; use no fabricated progress or retry capability.","Check pending and terminal states against the actual lifecycle.",None,("k8s_jobs",),()),
    "job_lifecycle_contract": ("domain","Resolve asynchronous states, outcomes, cancellation/retry availability and status source.","Verify each exposed transition is supported by the runner.","Authoritative job lifecycle and supported controls",("k8s_jobs",),()),
    "reservation_binding": ("principle","Associate the reserved resource with its intended recipient and the reservation scope.","Change resource or recipient and verify the reservation target remains distinct.",None,(),()),
    "reservation_contract": ("domain","Resolve reservation unit, eligibility, limits, lifecycle and any time or quantity constraints.","Test a known eligible and ineligible reservation against the actual contract.","Resource entitlement, time/quantity and reservation lifecycle contract",(),()),
    "reservation_availability": ("principle","When resources or slots compete, represent availability at the relevant scope before commitment.","Use conflicting reservation attempts under a known availability policy.",None,(),()),
    "reservation_conflict_policy": ("domain","Establish how competing reservations are accepted, held, rejected or released.","Check a conflict using independently defined exclusivity/hold semantics.","Actual conflict, expiration and reservation commit policy",(),()),
    "reservation_rejection_feedback": ("principle","When availability may prevent reservation, explain the present constraint and a legitimate route to resolve it.","Trigger a known conflict and verify the displayed reason and permitted recovery.",None,(),()),
    "input_output_binding": ("principle","Relate the transformed input to the resulting output; keep their identities and source revisions distinct.","Transform two distinct inputs and verify their output associations.",None,(),()),
    "transform_contract": ("domain","Resolve conversion semantics, accepted input and output types, and treatment of unsupported inputs.","Test a supported input and unsupported input against the actual conversion contract.","Actual transformation, formats and error semantics",(),()),
    "filter_scope": ("principle","Identify the collection and the criterion determining the selected subset.","Change the criterion and verify the visible subset refers to the same intended collection.",None,(),()),
    "filter_predicate_contract": ("domain","Resolve criterion matching, missing values and eligibility semantics.","Test matching and excluded members against independently established criteria.","Actual filter semantics and source collection",(),()),
    "subset_result": ("principle","Keep scoped subset membership distinct from the underlying collection; distinguish no match from unavailable data.","Apply a known filter and check omissions and inclusions against the source census.",None,(),("collection_completeness",)),
    "mutation_target": ("principle","Identify the exact target and requested change, without inferring permission for other mutations.","Confirm the intended target differs from an unrelated item before a change is attempted.",None,(),()),
    "mutation_contract": ("domain","Resolve authorized actor, permissible transition, prerequisites and actual persistence semantics before enabling the change.","Test permitted and refused requests against independent authority and lifecycle rules.","Authorization, target ownership, transition and persistence contract",(),("independent_authority",)),
    "mutation_outcome": ("principle","Distinguish accepted, rejected and unconfirmed consequential changes; do not display successful persistence without evidence.","Test a known success and a known refusal with independent published-state observations.",None,(),()),
    "invalid_commit_safety": ("principle","A refused operation must leave independently published state unchanged; expose the known rejection reason.","Attempt a known refused operation; confirm published data is preserved.",None,(),("invalid_commit_preservation","prerequisite_explanation")),
    "transfer_binding": ("principle","Keep the transferred subject, source and destination distinct and show the direction of movement.","Reverse the requested direction and verify source and destination are not conflated.",None,(),()),
    "transfer_contract": ("domain","Resolve transfer eligibility, allowed scopes, consistency and partial-failure semantics before enabling actual movement.","Test a refused and interrupted move under the actual consistency contract.","Source/destination eligibility, authority, atomicity and recovery contract",(),()),
    "transfer_outcome": ("principle","Represent confirmed movement and unresolved/failed movement without claiming the original or destination state changed prematurely.","Verify source and destination state independently after established success or failure.",None,(),()),
    "aggregation_scope": ("principle","Identify the input population and derived aggregate; preserve the scope of inclusion.","Modify the intended population; confirm the summary refers to that population.",None,(),()),
    "aggregation_contract": ("domain","Resolve aggregation function, unit compatibility, duplicate handling and population coverage.","Compare the aggregate against an independent population and algorithm.","Aggregation function, units, completeness and duplicate policy",(),()),
    "conditional_activation": ("principle","Preserve the explicitly stated condition and the action that becomes relevant when it holds; do not assume a data dependency merely from ordering.","Exercise condition satisfied and unsatisfied, verifying the intended consequent is scoped to the condition.",None,(),()),
    "ordered_workflow": ("principle","Preserve the stated order without inferring data dependency or a mandatory wizard layout.","Exercise the established order and distinguish it from an unsupported order constraint.",None,(),()),
    "dependency_readiness": ("principle","Identify the stated prerequisite and how the dependent operation communicates readiness.","Change the established prerequisite and verify readiness or an explicit reason for refusal.",None,(),()),
    "activation_contract": ("domain","Resolve the actual prerequisite condition, activation semantics and what must be reset or retained.","Test the condition and its absence against the independent workflow contract.","Condition predicate, dependency and activation/reset contract",(),()),
    "operand_reference_contract": ("domain","Resolve an anaphoric or selected-object reference against the actual owning identity; do not join same-named operands by guess.","Identify the referenced source with independent evidence and confirm the intended target.","Actual identity/reference resolution and scope",(),()),
    "input_result_binding": ("principle","Where an antecedent is an actual data dependency, attach dependent results to the input and revision that produced them.","Change the upstream input; test freshness or explicit stale labeling of the result.",None,(),("revision_freshness",)),
    "identity_partition": ("principle","Where dependent results are keyed by an established identity, isolate them by that identity across selection changes.","Switch between two independently identified targets and verify the result scope.",None,(),("identity_partition","state_isolation")),
}

# A rule fires over a single frame or a single explicit link, never a pool of
# arbitrary frames with the same scope label. Premises are facet:<name> or
# cap:<derived requirement>, and guard:<name> is an open assumption only.
# Each row declares a small logical implication; later rows consume prior
# requirements. A multi-step proof is produced by Principia's fixed point.
MATRIX = []
def _r(name, premises, target, *guards):
    MATRIX.append((name,tuple(premises.split()),target,tuple(guards)))

_r("input_capture","facet:input_value","value_capture")
_r("input_schema","cap:value_capture","input_contract")
_r("selected_scope","facet:selection","selection_binding")
_r("view_source","facet:representation","representation_source")
_r("view_retrieval","cap:representation_source","retrieval_feedback","remote_observation")
_r("observation","facet:observation","observation_scope")
_r("observed_data","cap:observation_scope","observation_contract")
_r("observation_retrieval","cap:observation_scope","retrieval_feedback","remote_observation")
_r("manage_subject","facet:managed_subject","managed_subject_scope")
_r("manage_collection","cap:managed_subject_scope","collection_inspection","multiple_records")
_r("manage_permission","cap:managed_subject_scope","management_operation_contract")
_r("compare_operands","facet:binary_comparison","comparison_operands")
_r("event_operands","facet:temporal_predicate","comparison_operands")
_r("compare_policy","cap:comparison_operands","comparison_contract")
_r("compare_output","facet:binary_comparison cap:comparison_operands","comparison_result")
_r("compare_provenance","cap:comparison_result","result_provenance")
_r("event_window","facet:temporal_predicate","temporal_window")
_r("event_time_policy","cap:temporal_window","temporal_contract")
_r("event_output","cap:temporal_window cap:comparison_operands","occurrence_result")
_r("event_disambiguation","cap:occurrence_result","occurrence_selection_contract")
_r("event_absence","cap:occurrence_result cap:temporal_window","no_match_vs_unknown")
_r("event_first","cap:occurrence_result cap:occurrence_selection_contract","first_occurrence","first_occurrence")
_r("event_provenance","cap:occurrence_result","result_provenance")
_r("derived_revision","cap:result_provenance","revision_handling","mutable_source")
_r("execution","facet:execution","execution_feedback")
_r("execution_policy","cap:execution_feedback","execution_contract")
_r("archetype_execution","facet:batch_workset_hypothesis","execution_feedback","workset_fans_out")
_r("archetype_workset","facet:batch_workset_hypothesis","workset_membership","workset_fans_out")
_r("per_item_workset","facet:per_item_execution","workset_membership")
_r("multiple_workset","facet:multiple_execution","workset_membership")
_r("all_scope_workset","facet:all_scope_execution","workset_membership")
_r("workset_items","cap:workset_membership","work_item_binding")
_r("workset_execution","cap:workset_membership cap:execution_feedback","execution_arrangement")
_r("scheduler","cap:execution_arrangement","scheduler_contract")
_r("scheduler_choice","cap:execution_arrangement cap:scheduler_contract","execution_mode_choice","scheduling_choice")
_r("concurrent_choice","cap:execution_mode_choice","concurrency_configuration","parallel_support")
_r("shared_resources","cap:execution_arrangement","resource_plan","shared_finite_resource")
_r("resource_binding","facet:resource_assignment","recipient_resource_binding")
_r("resource_contract_direct","facet:resource_assignment cap:recipient_resource_binding","assignment_contract")
_r("resource_assignment_shared","cap:recipient_resource_binding","resource_plan","shared_finite_resource")
_r("resource_recipient","cap:resource_plan","recipient_resource_binding")
_r("resource_budget","cap:resource_plan cap:recipient_resource_binding","budget_and_demand")
_r("resource_budget_contract","cap:budget_and_demand","allocation_contract")
_r("resource_editor","cap:budget_and_demand cap:allocation_contract","allocation_editor","operator_allocation")
_r("resource_feasible","cap:budget_and_demand cap:allocation_contract","allocation_feasibility","allocation_accounting")
_r("outcome_mapping","cap:work_item_binding cap:execution_feedback","item_outcomes","observable_job_outcomes")
_r("background_job","cap:execution_feedback","job_lifecycle_view","asynchronous_execution")
_r("background_policy","cap:job_lifecycle_view","job_lifecycle_contract")
_r("reservation","facet:reservation","reservation_binding")
_r("reservation_policy","cap:reservation_binding","reservation_contract")
_r("availability","cap:reservation_binding","reservation_availability","scarce_reservation")
_r("reservation_conflict","cap:reservation_availability","reservation_conflict_policy")
_r("reservation_refusal","cap:reservation_availability cap:reservation_conflict_policy","reservation_rejection_feedback")
_r("transform","facet:input_output_relation","input_output_binding")
_r("transform_policy","cap:input_output_binding","transform_contract")
_r("transform_provenance","cap:input_output_binding","result_provenance")
_r("filter","facet:subset_selection","filter_scope")
_r("filter_policy","cap:filter_scope","filter_predicate_contract")
_r("filter_result","cap:filter_scope","subset_result")
_r("filter_provenance","cap:subset_result","result_provenance")
for _facet in ("recording","state_change","state_removal","decision"):
    _r("mutation_"+_facet,"facet:"+_facet,"mutation_target")
_r("mutation_policy","cap:mutation_target","mutation_contract")
_r("mutation_feedback","cap:mutation_target","mutation_outcome")
_r("mutation_refusal","cap:mutation_outcome cap:mutation_contract","invalid_commit_safety","rejected_mutation")
_r("transfer","facet:movement_between_scopes","transfer_binding")
_r("transfer_policy","cap:transfer_binding","transfer_contract")
_r("transfer_result","cap:transfer_binding","transfer_outcome")
_r("aggregate","facet:aggregation","aggregation_scope")
_r("aggregate_policy","cap:aggregation_scope","aggregation_contract")
_r("aggregate_provenance","cap:aggregation_scope","result_provenance")
_r("condition","facet:conditional_workflow","conditional_activation")
_r("order","facet:ordering_relation","ordered_workflow")
_r("dependency","facet:stated_dependency_relation","dependency_readiness")
_r("condition_policy","cap:conditional_activation","activation_contract")
_r("dependency_policy","cap:dependency_readiness","activation_contract")
_r("reference","facet:unresolved_reference","operand_reference_contract")
# Cross-frame inference requires an explicit semantic link AND separate
# endpoint roles: simply sharing a scope label does not establish a join.
for _origin in ("input_value","selection"):
    for _target in ("representation","observation","binary_comparison","temporal_predicate","input_output_relation","subset_selection","aggregation"):
        _r("conditional_data_"+_origin+"."+_target,"cap:conditional_activation from:"+_origin+" to:"+_target,"input_result_binding","data_dependency")
        # A stated dependency is still not a statement of identity partition.
        _r("stated_data_"+_origin+"."+_target,"cap:dependency_readiness from:"+_origin+" to:"+_target,"input_result_binding","data_dependency")
_r("identity_scoped_result","cap:input_result_binding","identity_partition","identity_dependency")

def _pred(token):
    return "requires:closure:"+token[4:] if token.startswith("cap:") else token

RULES = tuple(rule("FC."+name,
                   [(_pred(p),"present") for p in premises]+[("guard:"+g,"hypothetical") for g in guards],
                   ("requires:closure:"+target,"present"), DESIGN[target][1])
              for name,premises,target,guards in MATRIX)

def _digest(x):
    return sha256(json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode()).hexdigest()

RULESET_SHA256 = _digest({"version":RULESET_VERSION,"matrix":MATRIX,"design":DESIGN,"guards":GUARDS})

@lru_cache(maxsize=512)
def _closure(tokens, guards):
    # Distinguish hypothetical guard atoms from source-derived facet atoms.
    facts=[("context",t,"present") for t in tokens]+[("context","guard:"+g,"hypothetical") for g in guards]
    result=audit(facts,[],RULES,rule_order="declared")
    return {r["property"].removeprefix("closure:"):r["proof"]
            for r in result["requirements"] if r["property"].startswith("closure:")}

def _proof_guards(proof):
    if "rule" not in proof:
        fact=proof.get("fact",())
        return {fact[1][6:]} if len(fact)==3 and fact[1].startswith("guard:") else set()
    return set().union(*(_proof_guards(x) for x in proof["premises"]))

def _proof_depth(proof):
    return 0 if "rule" not in proof else 1+max(_proof_depth(p) for p in proof["premises"])

def _validate_semantics(brief, semantics):
    # Recompute from the same exact-source interpretation, not just an
    # attacker-resealable digest that could inject arbitrary facet facts.
    check_task_semantics(brief,semantics)
    if semantics["basis"]=="HOST_INTERPRETATION":
        frame_keys=("id","scope","operator","span","predicate","roles","polarity","modality")
        link_keys=("id","source","target","kind","span")
        mapping={"source_sha256":semantics["source_sha256"],
                 "frames":[{k:f[k] for k in frame_keys} for f in semantics["frames"]],
                 "links":[{k:l[k] for k in link_keys} for l in semantics["links"]]}
        expected=extract_task_semantics(brief,mapping=mapping)
    elif semantics["basis"]=="BOUNDED_GRAMMAR":
        expected=extract_task_semantics(brief)
    else:
        raise ValueError("Unknown task semantic basis")
    if expected["semantics_sha256"]!=semantics["semantics_sha256"]:
        raise ValueError("Task semantics do not reproduce from source interpretation")

def _role_signature(frame):
    # A matching mention is NOT proof of identity. Mark potential conflicts
    # conservatively; never merge worksets or decide a negative rule is false.
    return (frame["operator"],tuple(sorted((k," ".join(v["quote"].casefold().split()))
                                          for k,v in frame["roles"].items() if k!="actor")))

def _contexts(semantics):
    by={f["id"]:f for f in semantics["frames"]}
    negatives={_role_signature(f) for f in by.values() if f["polarity"]=="PROHIBITED"}
    conflict_ids={f["id"] for f in by.values()
                  if f["polarity"]=="AFFIRMED" and _role_signature(f) in negatives}
    skipped=[]
    contexts=[]
    def activation(f):
        if f["modality"]!="CONDITIONAL":return []
        links=[l for l in semantics["links"] if l["kind"]=="condition_then" and f["id"] in (l["source"],l["target"])]
        return [{"kind":"TASK_CONDITION","link_id":l["id"],"role":"antecedent" if l["source"]==f["id"] else "consequent",
                 "span":l["span"]} for l in links] or [{"kind":"UNRESOLVED_TASK_CONDITION","frame_id":f["id"]}]
    for f in by.values():
        if f["id"] in conflict_ids:
            skipped.append({"kind":"frame","id":f["id"],"reason":"POTENTIAL_PROHIBITION_CONFLICT","span":f["span"]})
            continue
        if not f["facets"]:
            skipped.append({"kind":"frame","id":f["id"],"reason":f["status"],"span":f["span"]})
            continue
        tokens={"facet:"+v["facet"] for v in f["facets"]}
        # "All" identifies collection scope, not a promise of multiple
        # currently available records. No parallel capability is implied.
        if f["operator"]=="execute" and f["quantifiers"].get("subject",{}).get("kind")=="ALL":
            tokens.add("facet:all_scope_execution")
        refs=[k for k,v in f["reference_status"].items() if v=="REFERENCE_UNRESOLVED"]
        if refs:tokens.add("facet:unresolved_reference")
        contexts.append({"kind":"frame","id":f["id"],"scope":f["scope"],"tokens":sorted(tokens),
                         "activation":activation(f),"source_spans":[f["span"]],
                         "semantic_facets":deepcopy(f["facets"]),"unresolved_references":refs,
                         "participants":deepcopy(f["roles"]),"quantifiers":deepcopy(f["quantifiers"]),"basis":f["basis"]})
    for l in semantics["links"]:
        a,b=by[l["source"]],by[l["target"]]
        if not l["facets"] or {a["id"],b["id"]}&conflict_ids:
            skipped.append({"kind":"link","id":l["id"],"reason":"RELATION_OR_ENDPOINT_UNRESOLVED","span":l["span"]})
            continue
        tokens={"facet:"+v["facet"] for v in l["facets"]}
        tokens.update("from:"+v["facet"] for v in a["facets"])
        tokens.update("to:"+v["facet"] for v in b["facets"])
        contexts.append({"kind":"link","id":l["id"],"scope":a["scope"],"tokens":sorted(tokens),
                         "activation":activation(a)+activation(b),
                         "source_spans":[l["span"],a["span"],b["span"]],
                         "semantic_facets":deepcopy(l["facets"]),
                         "endpoint_facets":{"source":deepcopy(a["facets"]),"target":deepcopy(b["facets"])},
                         "unresolved_references":[],
                         "participants":{"source_frame":a["id"],"target_frame":b["id"]},"basis":l["basis"]})
    return contexts,skipped

def _archetype_contexts(brief,semantics,hypotheses):
    """Bridge a pre-existing exact-span scope hypothesis, never an HTML scope.

    This deliberately small bridge makes a bare batch/sweep goal useful
    without assuming fan-out. Every resulting proof must carry its guard.
    An independently parsed overlapping frame wins; no duplicated join.
    """
    if not isinstance(hypotheses,(tuple,list)) or len(hypotheses)>40:
        raise ValueError("Archetype hypothesis budget")
    contexts,skipped,seen=[],[],set()
    for h in hypotheses:
        if (not isinstance(h,dict) or set(h)!={"id","kind","basis","evidence"}
            or not isinstance(h["id"],str) or not h["id"] or len(h["id"])>120 or h["id"] in seen
            or h["kind"]!="batch_workset" or h["basis"] not in ("LEXICAL_HYPOTHESIS","INTERPRETED_BRIEF")):
            raise ValueError("Only exact-source brief batch scope hypotheses are supported")
        e=h["evidence"]
        if not isinstance(e,dict) or set(e)!={"start","end","quote"}:
            raise ValueError("Exact scope anchor required")
        a,b=e["start"],e["end"]
        if type(a) is not int or type(b) is not int or not 0<=a<b<=len(brief) or b-a>1200 or e["quote"]!=brief[a:b] or not e["quote"].strip():
            raise ValueError("Foreign archetype scope anchor")
        seen.add(h["id"])
        if semantics["basis"]=="HOST_INTERPRETATION" and h["basis"]!="INTERPRETED_BRIEF":
            skipped.append({"kind":"archetype","id":h["id"],"reason":"HOST_INTERPRETATION_TAKES_PRECEDENCE","span":e})
        elif any(f["span"]["start"]<b and a<f["span"]["end"] for f in semantics["frames"]):
            skipped.append({"kind":"archetype","id":h["id"],"reason":"OVERLAPPING_FRAME_TAKES_PRECEDENCE","span":e})
        else:
            contexts.append({"kind":"archetype","id":h["id"],"scope":"archetype:"+h["id"],
                             "tokens":["facet:batch_workset_hypothesis"],"activation":[],
                             "source_spans":[deepcopy(e)],"semantic_facets":[],"unresolved_references":[],
                             "participants":{},"basis":h["basis"],"archetype":h["kind"]})
    return contexts,skipped

def derive_functional_closure(brief, *, semantics=None, archetype_hypotheses=()):
    """Produce guarded design obligations, domain blockers and proof paths.

    Strict closure uses only structural hypotheses. Potential closure adds
    *hypothetical* open assumptions. Conditional proofs never elevate to
    strict merely because a parent capability has been proposed. A strict
    proof always takes precedence over a guarded route. Only one sufficient
    proof is reported per lane (no exhaustive alternate-proof claim).
    """
    if semantics is None:semantics=extract_task_semantics(brief)
    else:_validate_semantics(brief,semantics)
    contexts,skipped=_contexts(semantics)
    bridge,bridge_skipped=_archetype_contexts(brief,semantics,archetype_hypotheses)
    contexts.extend(bridge)
    skipped.extend(bridge_skipped)
    requirements=[]
    accepted=[]
    omitted=[]
    for c in contexts:
        if len(accepted)>=MAX_CONTEXTS:
            omitted.append({"id":c["id"],"kind":c["kind"],"scope":c["scope"],"reason":"CONTEXT_BUDGET"})
            continue
        ts=tuple(c["tokens"])
        strict=_closure(ts,())
        possible=_closure(ts,tuple(sorted(GUARDS)))
        if len(requirements)+len(possible)>MAX_REQUIREMENTS:
            omitted.append({"id":c["id"],"kind":c["kind"],"scope":c["scope"],"reason":"REQUIREMENT_BUDGET"})
            continue
        accepted.append(c)
        for capability in sorted(possible):
            proof=deepcopy(strict.get(capability,possible[capability]))
            guard_ids=sorted(_proof_guards(proof))
            if capability in strict and guard_ids:
                raise AssertionError("Strict closure cannot use hypothetical guard")
            kind,proposal,test,dependency,refs,invariants=DESIGN[capability]
            # Context remains conditional even for strict proofs. "Required"
            # means under the interpreted task, not a universal UI feature.
            disposition=("DOMAIN_UNDETERMINED" if kind=="domain" else
                         "CONDITIONAL_OPTION" if guard_ids else "PRINCIPLE_REQUIRED")
            cid="fc:"+_digest([semantics["source_sha256"],c["kind"],c["id"],capability])[:28]
            requirements.append({"id":cid,"capability":capability,"scope":c["scope"],"context_id":c["id"],"context_kind":c["kind"],
                                 "disposition":disposition,"proposal":proposal,"acceptance_test":test,
                                 "domain_dependency":dependency,"open_guards":[{"id":g,"question":GUARDS[g]} for g in guard_ids],
                                 "activation":deepcopy(c["activation"]),
                                 "applicability_status":"TASK_ACTIVATION_UNRESOLVED" if any(a["kind"]=="UNRESOLVED_TASK_CONDITION" for a in c["activation"]) else
                                 ("OPEN_ASSUMPTIONS" if guard_ids else ("SCOPED_TASK_CONDITION" if c["activation"] else "STRUCTURAL_HYPOTHESIS")),
                                 "proof":proof,"derivation_depth":_proof_depth(proof),
                                 "derivation_lane":"STRUCTURAL_ONLY" if capability in strict else "HYPOTHETICAL_GUARDS",
                                 "source_refs":list(refs),"invariant_kinds":list(invariants),
                                 "implementation_status":"NOT_VERIFIED","domain_decision_allowed":False if kind=="domain" or guard_ids else None})
    templates=[]
    for r in requirements:
        for inv in r["invariant_kinds"]:
            templates.append({"requirement_id":r["id"],"context_id":r["context_id"],"scope":r["scope"],"kind":inv,
                              "statement":INVARIANTS[inv][0],"observation_roles":list(INVARIANTS[inv][1]),
                              "status":"PROVISIONAL_INVARIANT","domain_contract_required":True,
                              "domain_only":inv in DOMAIN_ONLY,"open_guards":deepcopy(r["open_guards"]),
                              "activation":deepcopy(r["activation"]),"disposition":r["disposition"],
                              "functional_requirement_proof":deepcopy(r["proof"]),
                              "boundary":"Design-time candidate only. Requires independent applicable policy, observation bindings and source-specific verification."})
    research=[]
    guard_questions={}
    for r in requirements:
        for g in r["open_guards"]:
            key=(r["context_kind"],r["context_id"],g["id"])
            if key not in guard_questions:
                guard_questions[key]={"scope":r["scope"],"context_id":r["context_id"],"context_kind":r["context_kind"],
                                      "guard_id":g["id"],"question":g["question"],"status":"APPLICABILITY_UNRESOLVED",
                                      "activation":deepcopy(r["activation"]),"affected_requirements":[]}
            guard_questions[key]["affected_requirements"].append(r["id"])
        if r["disposition"]=="DOMAIN_UNDETERMINED":
            research.append({"scope":r["scope"],"context_id":r["context_id"],"context_kind":r["context_kind"],
                             "capability":r["capability"],"requirement_id":r["id"],"question":r["domain_dependency"],
                             "status":"NEEDS_AUTHORITATIVE_CONTEXT","open_guards":deepcopy(r["open_guards"]),
                             "activation":deepcopy(r["activation"])})
    research.extend(guard_questions.values())
    for q in research:
        q["preferred_sources"]=["Original project contract or verified domain evidence","Applicable official documentation"]
        q["public_search_policy"]="Use only nonconfidential generic topics and verify source applicability; do not send private context."
    used={ref for r in requirements for ref in r["source_refs"]}
    status=("NO_SUPPORTED_CONTEXT" if not accepted else
            "PARTIAL_BUDGET" if omitted else "DERIVED_SUPPORTED_CONTEXTS")
    body={"schema":SCHEMA,"ruleset_version":RULESET_VERSION,"ruleset_sha256":RULESET_SHA256,
          "source_sha256":semantics["source_sha256"],"semantics_sha256":semantics["semantics_sha256"],
          "archetype_hypotheses":deepcopy(list(archetype_hypotheses)),"archetype_hypotheses_sha256":_digest(list(archetype_hypotheses)),
          "status":status,"contexts":accepted,"requirements":requirements,"skipped_contexts":skipped,
          "omitted_contexts":omitted,"task_coverage":{"unparsed_units":semantics["counts"]["unparsed_units"],
                                                       "omitted_units":semantics["omitted_units"]},
          "invariant_templates":templates,"research_queue":research,"source_registry":{ref:deepcopy(SOURCES[ref]) for ref in sorted(used)},
          "counts":{"contexts":len(accepted),"requirements":len(requirements),"skipped_contexts":len(skipped),
                    "omitted_contexts":len(omitted),"by_disposition":dict(Counter(r["disposition"] for r in requirements)),
                    "max_derivation_depth":max((r["derivation_depth"] for r in requirements),default=0)},
          "release_gate":"INCOMPLETE_SPECIFICATION_AND_VERIFICATION",
          "boundary":"Logical obligations under source interpretations, not external standard certifications or confirmed missing features. Guard atoms are open hypothetical assumptions; requirements are not implemented facts. No complete specification or runtime verdict. Proofs establish one sufficient path, not all alternatives."}
    return {**body,"closure_sha256":_digest(body)}

def check_functional_closure(brief,semantics,report,*,archetype_hypotheses=()):
    if (not isinstance(report,dict) or report.get("schema")!=SCHEMA or
        report.get("source_sha256")!=sha256(brief.encode()).hexdigest() or
        report.get("semantics_sha256")!=semantics.get("semantics_sha256") or
        report.get("ruleset_sha256")!=RULESET_SHA256 or
        report.get("archetype_hypotheses")!=list(archetype_hypotheses) or
        report.get("archetype_hypotheses_sha256")!=_digest(list(archetype_hypotheses)) or
        report.get("closure_sha256")!=_digest({k:v for k,v in report.items() if k!="closure_sha256"})):
        raise ValueError("Invalid, changed or foreign functional closure")
    check_task_semantics(brief,semantics)
