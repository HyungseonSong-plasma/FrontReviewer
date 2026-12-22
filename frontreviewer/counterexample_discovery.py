"""Design-time functional gap discovery using executable abstract contrasts.

FrontReviewer selects finite generic model families from source-scoped
closure obligations. Principia proves scenario applicability and resolution
class. The model checker compares equal information projections, computes
independent expected outcomes, and searches for minimal separating fields.
It does not observe a generated UI or establish domain truth.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import asdict
from copy import deepcopy
from functools import lru_cache
from hashlib import sha256
import json

from principia import audit,rule
from .functional_closure import (
    derive_functional_closure,check_functional_closure,DESIGN as CLOSURE_DESIGN,
    GUARDS as CLOSURE_GUARDS,
)
from .functional_invariant_engine import CATALOG as INVARIANTS,DOMAIN_ONLY
from . import counterexample_models as models

SCHEMA="frontreviewer.counterexample-discovery/0.1"
RULESET_VERSION="CE.0.1"
MAX_CASES=384

# Extra applicability questions are model assumptions, never assertions.
# Inherited closure guards and task activation remain attached to every case.
GUARDS={
    "overlap_accounting":"Does the applicable resource policy account for simultaneous occupancy/demand rather than reserve all demand independently of time?",
    "task_dependencies":"Can individual work items have prerequisite dependencies that affect execution eligibility?",
    "mixed_terminal_outcomes":"Can a workset have separately observable mixed terminal or pending outcomes under the actual runner lifecycle?",
    "validation_snapshot_reused":"Can a resource-plan readiness decision outlive a change to the state it validated before commitment?",
    "fine_event_order":"Does the requested occurrence result require a uniquely ordered event beyond the available coarse time granularity?",
    "historical_as_of_goal":"Does the user need reconstruction of what was knowable at a historical cutoff, rather than a retrospective analysis using later information?",
    "availability_changes":"Can reservation availability change between preview and commitment under a competing-resource policy?",
    "interval_reservations":"Does the reservation use intervals whose endpoint convention can affect conflicts?",
    "uncertain_commit_retry":"Can a consequential operation have an uncertain outcome, after which a retry may be considered?",
    "concurrent_draft_change":"Can authoritative state change independently while a draft is being prepared?",
    "partial_uncertain_transfer":"Can a transfer be partially applied or its source/destination outcome be uncertain?",
    "overlapping_latest_responses":"Can multiple requests overlap, and is the current projection intended to follow the latest active identity and request rather than historical responses?",
    "incomplete_subset_source":"Can a subset be reported while its source retrieval is incomplete or unavailable?",
    "omissible_input":"Can the captured input be absent at the point where validation or defaulting is decided?",
}

# Model roster: metadata and independent trusted model functions. All
# parent capability names refer to v0.35 obligations in ONE context, not
# implemented states. covered_by is an explicit overlap declaration: if
# present, refine the acceptance test rather than manufacture a new feature.
MODELS={}
def _projection(name,parents,guards,worlds,base,extensions,oracle,assumption,cap,proposal,test,*,covered_by=(),invariants=()):
    MODELS[name]={"kind":"projection","parents":tuple(parents),"guards":tuple(guards),
                  "world_builder":worlds.__name__,"baseline_fields":tuple(base),"candidate_fields":tuple(extensions),
                  "oracle":oracle.__name__,"model_assumption":assumption,"capability":cap,"proposal":proposal,
                  "acceptance_test":test,"covered_by":tuple(covered_by),"invariants":tuple(invariants)}
def _policy(name,parents,guards,worlds,policies,assumption,cap,question,test,*,covered_by=()):
    MODELS[name]={"kind":"policy","parents":tuple(parents),"guards":tuple(guards),
                  "world_builder":worlds.__name__,"policies":{k:v.__name__ for k,v in policies.items()},
                  "model_assumption":assumption,"capability":cap,"proposal":question,
                  "acceptance_test":test,"covered_by":tuple(covered_by),"invariants":()}

_projection("overlap_capacity",("execution_arrangement","allocation_feasibility"),("overlap_accounting",),
            models.overlap_worlds,("budget","demands"),("start_slots","durations"),models.peak_accounting,
            "Illustrative half-open occupied slots and no-overcommit concurrent demand policy; not actual solver accounting.",
            "schedule_coupled_resource_feasibility",
            "Couple allocation feasibility to the effective execution arrangement: when overlap accounting applies, distinguish which demands can be simultaneous, and re-evaluate feasibility after an arrangement change. Do not assume a specific schedule algorithm or resource sum convention.",
            "Hold budget and per-item demands fixed, vary execution overlap/duration, and check feasibility against the independent actual accounting policy.",
            invariants=("aggregate_allocation",))
_policy("capacity_accounting_policy",("execution_arrangement","allocation_contract"),(),
        models.overlap_worlds,{"concurrent_occupancy":models.peak_accounting,"reserve_all_demands":models.reserved_accounting},
        "Two illustrative accounting policies over the same proposed workload; neither is asserted to be the product policy.",
        "allocation_accounting_policy_choice",
        "Determine whether capacity is accounted by overlapping demand, reserved demand, or the actual alternative policy before choosing feasibility logic.",
        "Use the same demand and arrangement under the verified accounting contract.",
        covered_by=("allocation_contract",))
_projection("dependency_dispatch",("execution_arrangement","scheduler_contract"),("task_dependencies",),
            models.dispatch_worlds,("work_items","candidate","capacity_available"),("prerequisites","completed"),models.dispatch_oracle,
            "A synthetic candidate is eligible only when capacity is available and its declared prerequisites have completed.",
            "per_item_dependency_readiness",
            "When work dependencies are supported, distinguish available capacity from prerequisite eligibility at item level; explain why a work item cannot yet run rather than assuming independent jobs.",
            "With the same requested work item and free capacity, vary its prerequisite completion and compare readiness with the actual dependency contract.",
            invariants=("prerequisite_explanation",))
_projection("workset_membership_reconciliation",("work_item_binding",),(),
            models.workset_worlds,("work_count","configured_ids"),("actual_ids",),models.workset_oracle,
            "A fixture mapping is aligned exactly when its configured ID set equals the current eligible ID set.",
            "workset_membership_contrast",
            "Stress the existing identity reconciliation requirement with the same work count but different generated membership.",
            "Replace one item without changing count; ensure its old mapping is not silently applied to the new item.",
            covered_by=("work_item_binding",),invariants=("collection_completeness","identity_partition"))
_projection("mixed_item_outcomes",("item_outcomes",),("mixed_terminal_outcomes",),
            models.outcome_worlds,("item_count","terminal_count"),("failed_count","item_states"),models.outcome_oracle,
            "An illustrative workset has pending, succeeded and failed items. All terminal does not mean all successful.",
            "mixed_outcome_summary",
            "Distinguish terminal count from successful completion and preserve item-attributed mixed outcomes; represent actual lifecycle semantics rather than inventing status labels.",
            "Compare equal terminal counts with different successful/failed items using independent runner outcomes.")
_projection("preflight_revision",("allocation_feasibility",),("validation_snapshot_reused",),
            models.preflight_worlds,("preview_feasible",),("checked_revision","current_revision"),models.preflight_oracle,
            "A synthetic readiness snapshot is current only for the revision it validated; a stateless actual implementation may instead recheck from source.",
            "allocation_preflight_revalidation",
            "Ensure a consequential allocation action does not rely on an outdated readiness check. Revalidate affected policy inputs or bind the readiness to the actual revision; do not mandate a cache or stored revision token.",
            "Keep prior feasibility feedback fixed while changing the relevant plan/budget revision; verify independent commit-time eligibility.",
            invariants=("revision_freshness","invalid_commit_preservation"))
_projection("event_order_precision",("first_occurrence","temporal_contract"),("fine_event_order",),
            models.tie_worlds,("event_ids","event_days"),("within_day_times",),models.tie_oracle,
            "A synthetic first-event identity is ordered by day then reliable time; ties or insufficient within-day ordering are indeterminate without a justified tie rule.",
            "ambiguous_occurrence_order",
            "If unique first-event identity matters, do not fabricate order from coarse equal timestamps. Resolve ordering with independent finer-grained evidence or represent indeterminacy; if only the date matters, do not add unnecessary event-identity UI.",
            "Provide multiple eligible observations on the same coarse time unit with and without distinguishable ordering; verify the requested result granularity.",
            invariants=("first_qualifying_event",))
_projection("knowledge_cutoff",("temporal_window","occurrence_result"),("historical_as_of_goal",),
            models.asof_worlds,("event_time","cutoff"),("available_time",),models.asof_oracle,
            "An illustrative historical as-of view includes an event only when both its occurrence and its documented availability are no later than the chosen cutoff.",
            "as_of_observation_eligibility",
            "When the goal is an as-of reconstruction, distinguish event time from when the information became available. Exclude later-known observations or mark availability unknown according to the verified data policy.",
            "Compare otherwise identical event dates that became known before versus after the cutoff; independently verify availability timing.")
_projection("coverage_absence",("no_match_vs_unknown",),(),
            models.coverage_worlds,("requested_slots","visible_matches"),("covered_slots",),models.coverage_oracle,
            "The fixture distinguishes an existential match, a verified empty complete interval, and a partly unobserved interval.",
            "coverage_absence_contrast",
            "Stress existing no-match versus indeterminate handling with identical empty match lists and different observation coverage.",
            "Compare a completely observed no-match interval with an interval that has uncovered eligible slots.",
            covered_by=("no_match_vs_unknown",))
_projection("earliest_prefix_coverage",("first_occurrence","temporal_contract"),(),
            models.coverage_worlds,("requested_slots","visible_matches"),("covered_slots",),models.first_coverage_oracle,
            "Ordered discrete fixture: a known match establishes first occurrence only if the eligible prefix through it is observed; no match requires complete coverage.",
            "first_event_prefix_coverage_contrast",
            "Stress the existing first-occurrence and coverage obligations: a visible qualifying event proves existence but not necessarily the first event.",
            "Keep a visible match fixed and compare complete versus missing coverage of earlier eligible observations. Do not infer an earlier absent event from a gap.",
            covered_by=("first_occurrence","temporal_contract"),invariants=("first_qualifying_event",))
_policy("occurrence_selection_policy",("occurrence_selection_contract",),(),
        models.occurrence_worlds,{"earliest":models.earliest,"latest":models.latest},
        "Multiple distinct eligible event times with two illustrative selection policies; neither is chosen.",
        "occurrence_policy_choice",
        "Resolve whether the goal requires earliest, latest, all, or another occurrence criterion before choosing a result.",
        "Evaluate multiple eligible events against the independent occurrence-selection contract.",
        covered_by=("occurrence_selection_contract",))
_policy("cutoff_boundary_policy",("temporal_contract",),(),
        models.time_boundary_worlds,{"inclusive":models.inclusive_cutoff,"exclusive":models.exclusive_cutoff},
        "The event occurs on a cutoff boundary under alternative explicit inclusion rules.",
        "temporal_boundary_policy_choice",
        "Resolve inclusion at the observation boundary and the actual granularity before applying a match calculation.",
        "Place an event exactly on the boundary and compare against the known temporal policy.",
        covered_by=("temporal_contract",))
_policy("comparison_predicate_policy",("comparison_contract",),(),
        models.comparison_worlds,{"ge":models.ge,"le":models.le,"eq":models.eq},
        "Exact synthetic scalar inputs can yield different outcomes under alternative predicates.",
        "comparison_predicate_choice",
        "Resolve the intended comparison predicate, units and alignment from the task/domain contract; do not infer it from operand names.",
        "Use values above, equal to and below the reference under the independent predicate.",
        covered_by=("comparison_contract",))
_projection("reservation_commit",("reservation_availability","reservation_conflict_policy"),("availability_changes",),
            models.reservation_worlds,("preview_available","requested_amount"),("current_remaining",),models.reservation_oracle,
            "A synthetic scarce-quantity reservation is capacity-eligible only if the current remaining amount covers requested demand.",
            "reservation_commit_revalidation",
            "When availability may change, distinguish preview availability from commitment-time eligibility. Recheck actual conflicts before confirming; any hold or expiration semantics require domain evidence.",
            "Keep prior availability feedback fixed and change current competing demand before commitment. Check the actual reservation contract.",
            invariants=("invalid_commit_preservation",))
_policy("reservation_boundary_policy",("reservation_conflict_policy",),("interval_reservations",),
        models.interval_worlds,{"half_open":models.halfopen_intervals,"closed":models.closed_intervals},
        "Alternative illustrative interval endpoint conventions treat adjacent reservations differently.",
        "reservation_interval_policy_choice",
        "Establish the authoritative overlap and endpoint convention if reservations are interval-based.",
        "Test adjacent and overlapping reservations against the real endpoint policy.",
        covered_by=("reservation_conflict_policy",))
_projection("uncertain_commit_retry",("mutation_outcome","mutation_contract"),("uncertain_commit_retry",),
            models.commit_worlds,("last_report","retry_requested"),("effect_status",),models.commit_oracle,
            "A synthetic prior uncertain report can correspond to applied, not applied or unknown actual effect; a retry still requires independent permission and retry semantics.",
            "uncertain_commit_reconciliation",
            "Before considering a retry of an uncertain consequential operation, distinguish an already-applied effect from a known absent or unresolved effect. Obtain authoritative reconciliation/actual idempotency policy; never invent automatic retry or deduplication guarantees.",
            "Simulate identical uncertain responses with distinct independently observed effects and verify neither duplicate nor unconfirmed success is presented.")
_projection("concurrent_draft",("mutation_target","mutation_contract"),("concurrent_draft_change",),
            models.edit_worlds,("draft_value",),("draft_base_revision","current_revision"),models.edit_oracle,
            "An illustrative version-checked draft may commit only against the revision it was based on; actual locking or merge policy must be established.",
            "concurrent_update_conflict",
            "If authoritative state can change during editing, distinguish the draft basis from current state and resolve conflict before overwriting. The actual lock, version or merge mechanism is a domain contract.",
            "Keep the draft identical while changing the authoritative revision; verify conflict handling depends on independent policy.",
            invariants=("invalid_commit_preservation",))
_projection("transfer_partial_outcome",("transfer_binding","transfer_contract","transfer_outcome"),("partial_uncertain_transfer",),
            models.transfer_worlds,("last_report",),("source_present","destination_present"),models.transfer_oracle,
            "Synthetic observations distinguish source-only, destination-only, both, neither, and unknown endpoint state after a transfer.",
            "transfer_endpoint_reconciliation",
            "When a transfer may be partial or uncertain, reconcile source and destination observations before presenting a confirmed result. Show unresolved inconsistency without assuming automatic rollback or repair authority.",
            "Compare identical uncertain transfer reports with differing independent endpoint observations.")
_projection("late_response",("input_result_binding","identity_partition"),("overlapping_latest_responses",),
            models.response_worlds,("active_scope","payload"),("active_generation","response_scope","response_generation"),models.response_oracle,
            "An illustrative current-view policy accepts only the active identity and generation as current; older or unrelated responses may be retained separately.",
            "out_of_order_response_isolation",
            "When overlapping requests drive the current view, bind responses to the actual identity and active request generation. Distinguish late or unrelated responses from current results without destroying legitimate history.",
            "Deliver responses in reversed generation order and from an independent identity; check which are eligible for the current projection.",
            invariants=("identity_partition","revision_freshness"))
_projection("subset_empty_vs_unavailable",("subset_result",),("incomplete_subset_source",),
            models.subset_worlds,("subset_count",),("retrieval_status",),models.subset_oracle,
            "The synthetic subset count alone does not identify whether retrieval succeeded, was partial, or failed.",
            "subset_retrieval_contrast",
            "Stress existing subset-result semantics: an empty successful subset is not the same as incomplete or unavailable retrieval.",
            "Use the same zero count with known complete, partial and failed retrieval states.",
            covered_by=("subset_result",))
_policy("missing_input_policy",("value_capture","input_contract"),("omissible_input",),
        models.input_worlds,{"required":models.input_required,"default_if_missing":models.input_default},
        "Alternative illustrative required and default-if-missing policies distinguish an absent value from explicit zero.",
        "input_missing_policy_choice",
        "Resolve requiredness and defaulting for omitted input; preserve explicit zero/empty values according to the actual schema.",
        "Test omission and explicit zero under the authoritative input contract.",
        covered_by=("input_contract",))

RULES=tuple(rule("CE.trigger."+name,[("obligation:"+c,"candidate") for c in d["parents"]],
                 ("requires:scenario:"+name,"candidate"),
                 "Exercise the bounded model under the scoped closure obligations; implementation and applicability are not established.")
            for name,d in MODELS.items())
RESOLUTION_RULES=(
    rule("CE.separable_uncovered",[("model_status","SEPARABLE_CONTRAST"),("existing_coverage","no")],
         ("requires:resolution","DESIGN_REFINEMENT_CANDIDATE"),
         "Different required outcomes under equal baseline information and a verified finite separator suggest an additional functional distinction."),
    rule("CE.separable_covered",[("model_status","SEPARABLE_CONTRAST"),("existing_coverage","yes")],
         ("requires:resolution","COVERAGE_STRESS_CASE"),
         "The modeled contrast refines an already represented obligation rather than proving a new feature is missing."),
    rule("CE.policy_divergence",[("model_status","POLICY_DIVERGENCE")],
         ("requires:resolution","DOMAIN_POLICY_UNDETERMINED"),
         "Alternative illustrative policies give different outcomes for the same world; require an authoritative choice."),
    rule("CE.unseparated",[("model_status","UNSEPARATED_CONTRAST")],
         ("requires:resolution","ABSTRACT_MODEL_UNRESOLVED"),
         "A contrast exists but the offered fields cannot separate it. Do not assert a sufficient design change."),
    *(rule("CE.no_evidence."+s,[("model_status",s)],("requires:resolution","NO_MODEL_CONTRAST_ESTABLISHED"),
            "No useful contrast established in this bounded model; this is not a product pass.")
      for s in ("NO_CONTRAST_IN_MODEL","DEGENERATE_MODEL","NO_POLICY_DIVERGENCE_IN_MODEL")),
)

def _digest(x):
    return sha256(json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode()).hexdigest()
RULESET_SHA256=_digest({"version":RULESET_VERSION,"models":MODELS,"guards":GUARDS,"trigger_rules":[asdict(r) for r in RULES],"resolution_rules":[asdict(r) for r in RESOLUTION_RULES]})

@lru_cache(maxsize=512)
def _trigger(caps):
    res=audit([("scope","obligation:"+c,"candidate") for c in caps],[],RULES,rule_order="declared")
    return {r["property"].removeprefix("scenario:"):r["proof"] for r in res["requirements"]
            if r["property"].startswith("scenario:")}

@lru_cache(maxsize=len(MODELS))
def _analysis(name):
    d=MODELS[name]
    worlds=getattr(models,d["world_builder"])()
    if d["kind"]=="projection":
        return models.analyze_projection(worlds,d["baseline_fields"],d["candidate_fields"],getattr(models,d["oracle"]))
    return models.analyze_policies(worlds,{k:getattr(models,v) for k,v in d["policies"].items()})

@lru_cache(maxsize=16)
def _resolve(status,covered):
    res=audit([("contrast","model_status",status),("contrast","existing_coverage","yes" if covered else "no")],
              [],RESOLUTION_RULES,rule_order="declared")
    rows=[r for r in res["requirements"] if r["property"]=="resolution"]
    if len(rows)!=1:raise ValueError("Unrecognized abstract model resolution")
    return rows[0]["expected"],rows[0]["proof"]

def _proof_caps(proof):
    fact=proof.get("fact",())
    own={fact[1].removeprefix("requires:closure:")} if len(fact)==3 and fact[1].startswith("requires:closure:") else set()
    for p in proof.get("premises",[]):own.update(_proof_caps(p))
    return own

def _validate(brief,semantics,closure):
    if not isinstance(closure,dict) or not isinstance(semantics,dict):raise ValueError("Source task semantics and closure required")
    check_functional_closure(brief,semantics,closure,archetype_hypotheses=closure.get("archetype_hypotheses",[]))
    # Re-derive the closure to prevent resealed capability/guard forgery.
    actual=derive_functional_closure(brief,semantics=semantics,archetype_hypotheses=closure["archetype_hypotheses"])
    if actual["closure_sha256"]!=closure["closure_sha256"]:
        raise ValueError("Functional closure does not reproduce from its task interpretation")

def discover_counterexamples(brief,*,semantics,closure):
    """Refine existing design obligations using finite, source-bound models."""
    _validate(brief,semantics,closure)
    rows_by={}
    for r in closure["requirements"]:
        key=(r["context_kind"],r["context_id"])
        if r["capability"] in rows_by.setdefault(key,{}):
            raise ValueError("Duplicate local closure capability")
        rows_by[key][r["capability"]]=r
    cases=[]
    omitted=[]
    without=[]
    for c in closure["contexts"]:
        key=(c["kind"],c["id"])
        rows=rows_by.get(key,{})
        triggered=_trigger(tuple(sorted(rows)))
        if not triggered:without.append({"context_id":c["id"],"context_kind":c["kind"],"scope":c["scope"]})
        for name,trigger_proof in sorted(triggered.items()):
            cid="ce:"+_digest([closure["closure_sha256"],c["kind"],c["id"],name])[:28]
            if len(cases)>=MAX_CASES:
                omitted.append({"case_id":cid,"context_id":c["id"],"context_kind":c["kind"],"scope":c["scope"],"model":name,"reason":"CASE_BUDGET"})
                continue
            d=MODELS[name]
            analysis=deepcopy(_analysis(name))
            covered=[rows[k] for k in d["covered_by"] if k in rows]
            status,resolution_proof=_resolve(analysis["status"],bool(covered))
            parents=[rows[k] for k in d["parents"]]
            guard_ids={g["id"] for r in parents for g in r["open_guards"]}|set(d["guards"])
            guards=[{"id":g,"question":GUARDS[g] if g in GUARDS else CLOSURE_GUARDS[g],
                     "basis":"MODEL_ASSUMPTION" if g in d["guards"] else "INHERITED_CLOSURE_ASSUMPTION"} for g in sorted(guard_ids)]
            activation={_digest(x):x for r in parents for x in r["activation"]}
            needed_caps=set().union(*(_proof_caps(r["proof"]) for r in parents))
            contracts=[{"requirement_id":r["id"],"capability":r["capability"],"question":r["domain_dependency"],
                        "open_guards":deepcopy(r["open_guards"])} for k,r in sorted(rows.items()) if k in needed_caps and r["disposition"]=="DOMAIN_UNDETERMINED"]
            formal=None
            if analysis["status"]=="SEPARABLE_CONTRAST":
                formal={"principle":"Equal baseline information must not collapse distinct required outcomes under the applicable policy.",
                        "baseline_fields":analysis["baseline_fields"],"minimum_distinguishing_information_alternatives":analysis["minimum_extensions"],
                        "scope":"finite synthetic model only; require equivalent distinctions, not necessarily literal fields or controls"}
            cases.append({"id":cid,"model":name,"scope":c["scope"],"context_kind":c["kind"],"context_id":c["id"],
                          "trigger_requirement_ids":[r["id"] for r in parents],
                          "covered_requirement_ids":[r["id"] for r in covered],
                          "source_spans":deepcopy(c["source_spans"]),"trigger_proof":deepcopy(trigger_proof),
                          "resolution_proof":deepcopy(resolution_proof),"status":status,
                          "capability":d["capability"],"proposal":d["proposal"],"acceptance_test":d["acceptance_test"],
                          "model_assumption":d["model_assumption"],"analysis":analysis,
                          "formal_obligation":formal,"open_guards":guards,
                          "activation":deepcopy(list(activation.values())),"domain_contracts":contracts,
                          "invariant_kinds":list(d["invariants"]),
                          "implementation_status":"NOT_OBSERVED","resolved_domain_policy":None,
                          "repair_eligible":False,"disposition":"CONDITIONAL_OPTION" if status=="DESIGN_REFINEMENT_CANDIDATE" and guards else
                            ("PROVISIONAL_REQUIREMENT" if status=="DESIGN_REFINEMENT_CANDIDATE" else status)})
    templates=[]
    research=[]
    questions={}
    for c in cases:
        if c["status"] not in ("DESIGN_REFINEMENT_CANDIDATE","COVERAGE_STRESS_CASE","DOMAIN_POLICY_UNDETERMINED"):
            continue
        for g in c["open_guards"]:
            key=(c["context_kind"],c["context_id"],g["id"])
            if key not in questions:
                questions[key]={"context_id":c["context_id"],"context_kind":c["context_kind"],"scope":c["scope"],
                                "guard_id":g["id"],"question":g["question"],"status":"APPLICABILITY_UNRESOLVED",
                                "activation":deepcopy(c["activation"]),"affected_cases":[]}
            questions[key]["affected_cases"].append(c["id"])
        if c["status"]=="DOMAIN_POLICY_UNDETERMINED":
            research.append({"case_id":c["id"],"scope":c["scope"],"context_id":c["context_id"],"context_kind":c["context_kind"],
                             "question":c["proposal"],"status":"NEEDS_AUTHORITATIVE_CONTEXT","existing_blockers":c["covered_requirement_ids"],
                             "open_guards":deepcopy(c["open_guards"]),"activation":deepcopy(c["activation"])})
        if c["status"]=="DOMAIN_POLICY_UNDETERMINED":continue
        for inv in c["invariant_kinds"]:
            templates.append({"case_id":c["id"],"scope":c["scope"],"context_id":c["context_id"],"kind":inv,
                              "statement":INVARIANTS[inv][0],"observation_roles":list(INVARIANTS[inv][1]),
                              "domain_contract_required":True,"domain_only":inv in DOMAIN_ONLY,
                              "status":"PROVISIONAL_INVARIANT","open_guards":deepcopy(c["open_guards"]),
                              "activation":deepcopy(c["activation"]),"source_case_status":c["status"],
                              "boundary":"Synthetic contrast only. Independent applicable domain policy and actual observation binding required."})
    research.extend(questions.values())
    for q in research:
        q["preferred_sources"]=["Actual project/solver/API contract or verified domain evidence","Applicable official documentation"]
        q["public_search_policy"]="Use generic nonconfidential queries only; do not expose private brief, source or project data."
    body={"schema":SCHEMA,"ruleset_version":RULESET_VERSION,"ruleset_sha256":RULESET_SHA256,
          "source_sha256":closure["source_sha256"],"semantics_sha256":closure["semantics_sha256"],
          "closure_sha256":closure["closure_sha256"],"status":"PARTIAL_BUDGET" if omitted else ("ANALYZED_SUPPORTED_MODELS" if cases else "NO_SUPPORTED_MODEL"),
          "cases":cases,"omitted_cases":omitted,"contexts_without_model":without,
          "upstream_coverage":{"closure_status":closure["status"],"task_coverage":closure["task_coverage"],
                               "skipped_contexts":closure["counts"]["skipped_contexts"],"omitted_contexts":closure["counts"]["omitted_contexts"]},
          "invariant_templates":templates,"research_queue":research,
          "counts":{"cases":len(cases),"omitted_cases":len(omitted),"contexts_without_model":len(without),
                    "world_evaluations":sum(c["analysis"]["world_count"]*(len(c["analysis"].get("policy_names",[])) or 1) for c in cases),
                    "by_status":dict(Counter(c["status"] for c in cases))},
          "release_gate":"INCOMPLETE_SPECIFICATION_AND_VERIFICATION",
          "boundary":"Equal baseline projection and different independent synthetic outcomes demonstrate a limitation of the modeled information abstraction, not a missing implementation or an established domain requirement. Guards/activation and actual policy remain unresolved. No runtime repair is authorized. Finite separators are verified only inside the model."}
    return {**body,"counterexample_sha256":_digest(body)}

def check_counterexamples(brief,semantics,closure,report):
    if not isinstance(closure,dict) or not isinstance(semantics,dict):raise ValueError("Source task semantics and closure required")
    check_functional_closure(brief,semantics,closure,archetype_hypotheses=closure.get("archetype_hypotheses",[]))
    if (not isinstance(report,dict) or report.get("schema")!=SCHEMA or report.get("source_sha256")!=closure["source_sha256"]
        or report.get("semantics_sha256")!=semantics["semantics_sha256"] or report.get("closure_sha256")!=closure["closure_sha256"]
        or report.get("ruleset_sha256")!=RULESET_SHA256
        or report.get("counterexample_sha256")!=_digest({k:v for k,v in report.items() if k!="counterexample_sha256"})):
        raise ValueError("Invalid or changed counterexample report")
