"""Forward chaining over semantic facts, separate from candidate observations.

Facts and observations are explicit assertions supplied by an adapter. A rule may
derive a principle (intermediate fact) or a candidate requirement (requires:*).
The engine does not assume an absent observation is proof of a defect.
"""
from dataclasses import dataclass

Triple = tuple[str, str, str]


@dataclass(frozen=True)
class Rule:
    id: str
    premises: tuple[Triple, ...]
    conclusion: Triple
    rationale: str


def rule(id, conditions, result, rationale):
    return Rule(id, tuple(("?subject", *p) for p in conditions),
                ("?subject", *result), rationale)


RULES = (
    rule("P.transaction", [("editable", "yes"), ("commit", "explicit"), ("dismiss", "available")],
         ("principle", "transaction_boundary"), "A dismissible edit with explicit commit is a transaction."),
    rule("R.isolate", [("principle", "transaction_boundary")],
         ("requires:draft", "isolated"), "Uncommitted changes must not affect committed state."),
    rule("R.rollback", [("principle", "transaction_boundary")],
         ("requires:dismiss", "discard_draft"), "Dismiss restores the last committed state."),
    rule("R.commit", [("principle", "transaction_boundary")],
         ("requires:commit", "publish_draft"), "Only explicit commit publishes the draft."),
    rule("P.record", [("selection", "entity"), ("editable", "yes")],
         ("principle", "entity_state"), "Editing a selected entity binds its settings to its identity."),
    rule("P.entity_transaction", [("principle", "entity_state"), ("principle", "transaction_boundary")],
         ("principle", "entity_transaction"), "A transaction on a selected entity retains the identity that was opened."),
    rule("R.commit_target", [("principle", "entity_transaction")],
         ("requires:commit_target", "original_entity"), "Commit must target the original entity even if selection changes."),
    rule("R.local", [("principle", "entity_state")],
         ("requires:state_scope", "entity"), "Editing one entity must not mutate another."),
    rule("R.restore", [("principle", "entity_state")],
         ("requires:reselect", "restore_entity_state"), "Reselection restores that entity's settings."),
    rule("P.exclusive_range", [("selection", "exclusive"), ("operation", "interval"), ("unselected", "scalar")],
         ("principle", "exclusive_interval_editor"), "Selection changes only the active parameter's editing mode."),
    rule("R.radio", [("principle", "exclusive_interval_editor")],
         ("requires:selector", "single_choice"), "Use a mutually exclusive selector."),
    rule("R.range", [("principle", "exclusive_interval_editor")],
         ("requires:active_editor", "dual_endpoint"), "Expose both interval endpoints together."),
    rule("R.scalar", [("principle", "exclusive_interval_editor")],
         ("requires:inactive_editor", "scalar"), "Non-selected parameters retain scalar inputs."),
    rule("R.count", [("principle", "exclusive_interval_editor"), ("sampling", "case_count")],
         ("requires:count_editor", "integer"), "Case count is a discrete quantity."),
    rule("P.availability", [("principle", "exclusive_interval_editor"), ("availability", "conditional")],
         ("principle", "selection_validity"), "Selection must remain valid when availability changes."),
    rule("R.clear", [("principle", "selection_validity")],
         ("requires:unavailable_selection", "clear"), "Clear or replace a disabled selected parameter."),
    rule("R.bounds", [("principle", "exclusive_interval_editor"), ("bounds", "unverified")],
         ("requires:bounds_disclosure", "trial_only"), "Illustrative bounds must not appear authoritative."),
    rule("P.redundancy", [("message", "helper"), ("coverage", "complete"), ("unique_action_or_warning", "no")],
         ("principle", "information_economy"), "Do not repeat a status that already communicates the same meaning."),
    rule("R.redundancy", [("principle", "information_economy")],
         ("requires:secondary_copy", "omit"), "Omit only fully redundant, non-actionable copy."),
    rule("P.nondecision", [("data", "illustrative"), ("decision_relevant", "no")],
         ("requires:visibility", "omit"), "Unverified detail without decision value should not occupy the interface."),
    rule("P.expression", [("input", "expression"), ("vocabulary", "known_tokens")],
         ("principle", "assisted_composition"), "A structured vocabulary enables safe composition assistance."),
    rule("R.insert", [("principle", "assisted_composition")],
         ("requires:token_entry", "insert_at_selection"), "Insert tokens at the caret or wrap selected text; preserve the rest."),
    rule("R.disclose", [("principle", "assisted_composition"), ("execution", "unverified")],
         ("requires:syntax_disclosure", "draft_only"), "Do not imply solver validation from input assistance."),
    rule("P.inherited_source", [("source", "upstream_decided"), ("editor", "downstream_record")],
         ("principle", "provenance_inheritance"), "A downstream screen inherits authoritative source decisions instead of asking again."),
    rule("R.inherited_source", [("principle", "provenance_inheritance")],
         ("requires:source_selector", "absent"), "Do not offer a conflicting source selector downstream."),
    rule("R.catalog_readonly", [("principle", "provenance_inheritance"), ("source_modes", "catalog_or_manual")],
         ("requires:field_policy", "catalog_readonly_manual_blank"), "Catalog values are read-only; a new manual record starts blank."),
    rule("P.origin_state", [("principle", "provenance_inheritance"), ("principle", "entity_state")],
         ("principle", "origin_bound_state"), "An entity's identity includes its upstream origin; equal names do not establish equal provenance."),
    rule("R.origin_state", [("principle", "origin_bound_state")],
         ("requires:record_key", "entity_and_origin"), "Do not leak catalog or manual state between same-named records."),
    rule("P.upstream_collection", [("source", "upstream_decided"), ("collection", "derived_records")],
         ("principle", "upstream_scope"), "Derived records must match the upstream selection including known descendants."),
    rule("R.upstream_collection", [("principle", "upstream_scope")],
         ("requires:collection_scope", "upstream_derived"), "Exclude stale and unrelated entities from downstream lists."),
    rule("P.workspace_scope", [("selection", "entity"), ("editable", "yes"), ("container", "workspace")],
         ("principle", "workspace_state"), "An independent workspace is a state boundary for all its editable records."),
    rule("R.workspace_scope", [("principle", "workspace_state")],
         ("requires:child_state_scope", "workspace"), "Persist and restore child data inside its owning workspace."),
    rule("P.mathematical_notation", [("principle", "assisted_composition"), ("notation", "mathematical")],
         ("principle", "visual_semantics"), "Professional mathematical inputs should display notation in its mathematical form."),
    rule("R.mathematical_notation", [("principle", "visual_semantics")],
         ("requires:expression_display", "rendered_math"), "Display subscripts, powers, radicals and fractions as notation."),
    rule("R.representation_storage", [("principle", "visual_semantics"), ("execution", "unverified")],
         ("requires:representation_storage", "separate_draft_and_display"), "Preserve source separately; visual formatting does not certify execution."),
    rule("P.batch", [("selection", "multiple"), ("operation", "batch")],
         ("principle", "batch_selection"), "A multi-record operation needs independent selectable records."),
    rule("R.batch", [("principle", "batch_selection")],
         ("requires:selector", "checkbox"), "Provide independent checkboxes for nonexclusive selection."),
    rule("P.batch_focus", [("principle", "batch_selection"), ("editor", "selected_record")],
         ("principle", "selection_focus_separation"), "A batch set and a single active detail editor are separate states."),
    rule("R.batch_focus", [("principle", "selection_focus_separation")],
         ("requires:focus_policy", "active_record_independent"), "Changing the focused record does not overwrite the batch set."),
    rule("R.batch_scope", [("principle", "selection_focus_separation"), ("collection", "related_records")],
         ("requires:batch_scope", "visible_records_only"), "Discard hidden selections when the collection context changes."),
    rule("R.batch_eligibility", [("principle", "batch_selection"), ("record_mutability", "mixed")],
         ("requires:batch_eligibility", "all_eligible"), "Reject a mutation when any selected record is protected; do not silently modify a subset."),
    rule("P.protection", [("record_mutability", "mixed"), ("authority", "upstream")],
         ("principle", "authoritative_record_protection"), "Authoritative values must visibly and functionally differ from editable local values."),
    rule("R.visible_lock", [("principle", "authoritative_record_protection")],
         ("requires:lock_affordance", "visible_disabled"), "Make protected controls visibly disabled, not merely nonresponsive."),
    rule("R.write_guard", [("principle", "authoritative_record_protection")],
         ("requires:write_policy", "reject_authoritative_mutation"), "Guard the state mutation independently of the displayed input."),
    rule("P.protected_scope", [("principle", "authoritative_record_protection"), ("principle", "origin_bound_state")],
         ("principle", "origin_aware_write_guard"), "Equal labels from different sources must never share a write path."),
    rule("R.protected_scope", [("principle", "origin_aware_write_guard")],
         ("requires:write_identity", "entity_and_origin"), "Resolve active origin before every write."),
    rule("P.transfer", [("operation", "assign_between_groups"), ("interaction", "direct_manipulation")],
         ("principle", "assignment_transition"), "Drag and drop represents an assignment transition, not a second data copy."),
    rule("R.drop_targets", [("principle", "assignment_transition")],
         ("requires:drop_zones", "explicit_groups"), "Both valid groups need recognizable drop surfaces."),
    rule("R.transfer_alternative", [("principle", "assignment_transition")],
         ("requires:transfer_alternative", "keyboard_operable"), "Provide a non-drag action that can be operated by keyboard."),
    rule("R.transfer_consistency", [("principle", "assignment_transition")],
         ("requires:transfer_state", "single_transition"), "Drag, drop and the alternative must invoke one state transition."),
    rule("P.scoped_transfer", [("principle", "assignment_transition"), ("collection", "contextual_records")],
         ("principle", "context_bound_transfer"), "A delayed gesture may outlive its source record or workspace."),
    rule("R.scoped_transfer", [("principle", "context_bound_transfer")],
         ("requires:transfer_validation", "live_context_source_destination"), "Reject stale workspace, missing record, invalid destination and duplicate assignment."),
    rule("R.transfer_settings", [("principle", "assignment_transition"), ("principle", "entity_state")],
         ("requires:transfer_settings", "preserve_record_state"), "Reclassification does not create a new record or discard its settings."),
    rule("P.control_topology", [("principle", "reference_baseline"), ("layout", "structured_controls")],
         ("principle", "reference_control_topology"), "Matching labels alone ignores visible grouping and placement."),
    rule("R.control_topology", [("principle", "reference_control_topology")],
         ("requires:region_order", "reference_order_and_ownership"), "Compare sibling order, containment and control ownership independently."),
    rule("R.layout_geometry", [("principle", "reference_control_topology")],
         ("requires:geometry", "observed_reference_relationships"), "Verify rendered spatial relationships separately from markup order; unknown without measurements."),
    rule("P.dynamic_hierarchy", [("principle", "upstream_scope"), ("relation_model", "hierarchy"), ("root_set", "variable")],
         ("principle", "data_driven_hierarchy"), "An independently changing root set must not select a different representation of the same relationships."),
    rule("R.hierarchy_renderer", [("principle", "data_driven_hierarchy")],
         ("requires:hierarchy_renderer", "single_graph"), "Use one structural graph renderer for every valid root combination."),
    rule("R.hierarchy_edges", [("principle", "data_driven_hierarchy")],
         ("requires:edge_policy", "evidence_only"), "Create nodes and edges only from the active source and its explicit relationships; an independent root does not acquire invented edges."),
    rule("R.hierarchy_coverage", [("principle", "data_driven_hierarchy")],
         ("requires:node_coverage", "all_reachable_once"), "Render every active reachable identity once including isolated roots."),
    rule("P.hierarchy_stability", [("principle", "data_driven_hierarchy"), ("reference", "provided")],
         ("principle", "component_stability"), "An added unrelated component should not disturb an otherwise valid anchored component."),
    rule("R.hierarchy_stability", [("principle", "component_stability")],
         ("requires:layout_stability", "preserve_unaffected_anchors"), "Keep reference anchors where valid; lay out new components without overlap."),
    rule("P.derived_origin", [("principle", "upstream_scope"), ("source_modes", "catalog_or_manual")],
         ("principle", "derived_provenance"), "All downstream views inherit record origin, including visual state and relation expansion."),
    rule("R.derived_origin", [("principle", "derived_provenance")],
         ("requires:metadata_source", "origin_aware"), "Do not infer catalog metadata or relationships from a manually defined record's display label."),
    rule("P.hierarchy_identity", [("principle", "data_driven_hierarchy"), ("principle", "derived_provenance")],
         ("principle", "collision_safe_hierarchy"), "A label is not a record identifier; derived catalog and manual identities must not silently shadow one another."),
    rule("R.hierarchy_identity", [("principle", "collision_safe_hierarchy")],
         ("requires:collision_policy", "disambiguate_or_reject"), "Represent identities distinctly or reject an ambiguous configuration before displaying it."),
    rule("P.editor_slot", [("input_identity", "same_field"), ("input_variants", "choice_or_custom_text")],
         ("principle", "in_place_editor"), "Different entry modes of one field occupy the same slot rather than growing a second row."),
    rule("R.editor_slot", [("principle", "in_place_editor")],
         ("requires:editor_slot", "same_cell"), "Replace the choice control with the manual editor in place."),
    rule("R.editor_exclusive", [("principle", "in_place_editor")],
         ("requires:editor_count", "one_active"), "Exactly one editor writes the semantic field in the active mode."),
    rule("R.editor_focus", [("principle", "in_place_editor")],
         ("requires:editor_focus", "focus_replacement"), "Move keyboard focus to the newly active editor when replacing it."),
    rule("R.editor_return", [("principle", "in_place_editor")],
         ("requires:mode_return", "available"), "Provide a clear, keyboard-operable return to the choice list."),
    rule("P.collection_summary", [("principle", "batch_selection"), ("summary", "selection_count"), ("surface", "table")],
         ("principle", "table_scoped_feedback"), "Selection count belongs to the table, not the action toolbar."),
    rule("R.collection_summary", [("principle", "table_scoped_feedback")],
         ("requires:summary_placement", "table_footer"), "Place the selection count immediately below the table."),
    rule("R.collection_summary_stability", [("principle", "table_scoped_feedback")],
         ("requires:toolbar_stability", "actions_only"), "A changing count must not shift the action positions."),
    rule("P.variant", [("selection", "mode"), ("editor", "mode_dependent")],
         ("principle", "contextual_editor"), "A mode controls the applicable input form."),
    rule("R.variant", [("principle", "contextual_editor")],
         ("requires:editor_visibility", "active_mode_only"), "Expose only the inputs applicable to the selected mode."),
    rule("P.entity_variant", [("principle", "entity_state"), ("principle", "contextual_editor")],
         ("principle", "entity_mode_state"), "Mode-dependent edits belong to the selected entity and mode."),
    rule("R.entity_variant", [("principle", "entity_mode_state")],
         ("requires:mode_state", "entity_and_mode"), "Preserve independent state across entity and mode switches."),
    rule("P.draft_switch", [("principle","entity_state"),("commit","explicit"),("navigation","switch_entity")],
         ("principle","scoped_draft_continuity"), "Navigation is not consent to discard or publish edits."),
    rule("R.draft_switch", [("principle","scoped_draft_continuity")],
         ("requires:draft_navigation","preserve_or_confirm"), "Preserve the draft or ask before discarding."),
    rule("R.draft_scope", [("principle","scoped_draft_continuity")],
         ("requires:draft_scope","entity"), "Keep each entity's pending settings separate."),
    rule("P.value_gate", [("operation","commit_configuration"),("inputs","required_active_values")],
         ("principle","contextual_value_integrity"), "Validate the actual active input representation at commit."),
    rule("R.value_gate", [("principle","contextual_value_integrity")],
         ("requires:value_gate","validate_before_commit"), "Reject missing, nonfinite or out-of-contract required values."),
    rule("R.inactive_value", [("principle","contextual_value_integrity")],
         ("requires:inactive_policy","exclude_inactive"), "Inactive inputs are not required for the active operation."),
    rule("P.aggregate", [("collection","variable_records"),("invariant","aggregate")],
         ("principle","live_collection_integrity"), "An aggregate is defined over the live collection rather than fixed slots."),
    rule("R.aggregate", [("principle","live_collection_integrity")],
         ("requires:aggregate_scope","all_live_members"), "Include all actual records in invariant checks."),
    rule("P.summary", [("summary","decision_fields"),("value_modes","scalar_or_interval")],
         ("principle","decision_representation"), "A summary reflects the committed active value representation."),
    rule("R.summary", [("principle","decision_representation")],
         ("requires:summary_value","active_representation"), "Display the interval rather than an inactive scalar."),
    rule("R.summary_availability", [("principle","decision_representation"),("availability","conditional")],
         ("requires:summary_availability","mark_inactive"), "Do not present values of disabled settings as operational."),
    rule("P.exact_count", [("input","integer_count"),("representation","finite_precision")],
         ("principle","representational_integrity"), "A count must survive numeric representation without changing the requested integer."),
    rule("R.exact_count", [("principle","representational_integrity")],
         ("requires:count_precision","lossless_or_reject"), "Reject counts that cannot be represented exactly, independently of domain capacity."),
    rule("P.create_visibility", [("operation","create_and_select"),("collection","filtered_records")],
         ("principle","selection_observability"), "Creation changes selection; the user needs to see the resulting selected item."),
    rule("R.create_visibility", [("principle","selection_observability"),("operation","create_and_select")],
         ("requires:created_selection","visible_or_explained"), "Reveal the created item or explain why filtering hides it."),
    rule("P.aggregate_feedback", [("principle","live_collection_integrity"),("feedback","validity_indicator")],
         ("principle","feedback_integrity"), "An aggregate indicator must not imply validity when member validation fails."),
    rule("R.aggregate_feedback", [("principle","feedback_integrity")],
         ("requires:feedback_policy","aggregate_and_members"), "Validate individual records as well as the total, or label the indicator as total only."),
    rule("P.step_grid", [("input","range_endpoints"),("increment","discrete_step")],
         ("principle","grid_consistency"), "Endpoint edits must remain on the declared increment grid."),
    rule("R.step_grid", [("principle","grid_consistency")],
         ("requires:step_precision","grid_aligned_state_and_display"), "Use the same step-aligned value for control, persisted state and display."),
    rule("P.filtered_reselect", [("operation","delete_and_reselect"),("collection","filtered_records")],
         ("principle","selection_observability"), "A replacement selection after deletion must remain discoverable."),
    rule("R.filtered_reselect", [("principle","selection_observability"),("operation","delete_and_reselect")],
         ("requires:replacement_selection","visible_or_explained"), "Reveal the replacement selection or explicitly identify it."),
    rule("P.owner_visibility", [("editor","selected_record"),("collection","filtered_records"),("operation","commit_configuration")],
         ("principle","commit_target_visibility"), "A filtered collection can hide the owner of the editor; saving must still have an identifiable target."),
    rule("R.owner_visibility", [("principle","commit_target_visibility")],
         ("requires:commit_target_visibility","visible_owner"), "Identify the active editor owner even when its list item is hidden."),
    rule("P.identity_keys", [("identity","user_text"),("storage","keyed_records")],
         ("principle","key_identity_isolation"), "Every legal record identifier must behave as a data key, never as a prototype or inherited property."),
    rule("R.identity_keys", [("principle","key_identity_isolation")],
         ("requires:key_policy","own_record_or_explicit_rejection"), "Use an own-key-safe data structure or reject reserved identifiers explicitly."),
    rule("P.local_validation", [("input","editable_values"),("commit","explicit")],
         ("principle","actionable_validation"), "Commit-time feedback should identify the failing input and remain available until corrected."),
    rule("R.local_validation", [("principle","actionable_validation")],
         ("requires:error_location","persistent_field_or_group"), "Surface failure beside the responsible control or group rather than only a transient message."),
    rule("P.runtime_parity", [("contract","shared"),("execution","multiple_runtimes")],
         ("principle","runtime_semantic_equivalence"), "The same serialized input must have the same validity under the same contract in every runtime."),
    rule("R.runtime_parity", [("principle","runtime_semantic_equivalence")],
         ("requires:validation_parity","same_issue_set"), "Compare runtime results on the same typed values, conditions and boundaries."),
    rule("P.action_precondition", [("operation","guarded_mutation"),("precondition","known_before_action")],
         ("principle","predictable_availability"), "A known unmet precondition should be exposed before opening a commit flow."),
    rule("R.action_precondition", [("principle","predictable_availability")],
         ("requires:blocked_action","disabled_or_explained_before_attempt"), "Disable the unavailable action or clearly explain its precondition before the attempt."),
    rule("P.action_icon", [("reference","provided"),("control","action"),("affordance","semantic_icon")],
         ("principle","action_affordance_continuity"), "A meaningful action symbol is part of the control, not decorative copy."),
    rule("R.action_icon", [("principle","action_affordance_continuity")],
         ("requires:icon_fidelity","meaning_and_position_preserved"), "Verify the actual icon glyph and its placement independently of the button label."),
    rule("R.action_icon_name", [("principle","action_affordance_continuity")],
         ("requires:action_name","accessible_name_preserved"), "Icon restoration must not remove the control's accessible name."),
    rule("P.aggregate_activation", [("principle","live_collection_integrity"),("availability","conditional")],
         ("principle","contextual_aggregate_integrity"), "The aggregate belongs to the active collection, not an inactive variant."),
    rule("R.aggregate_activation", [("principle","contextual_aggregate_integrity")],
         ("requires:aggregate_activation","active_only"), "Skip aggregate constraints for a collection excluded by an inactive condition."),
    rule("P.context", [("selection", "entity"), ("collection", "related_records")],
         ("principle", "contextual_collection"), "A related collection must reflect the selected entity."),
    rule("R.context", [("principle", "contextual_collection")],
         ("requires:collection_scope", "selected_entity"), "Do not display unrelated records as belonging to a selection."),
    rule("R.stale", [("principle", "contextual_collection"), ("editor", "selected_record")],
         ("requires:record_selection", "visible_or_none"), "Reset an editor when its record leaves the visible collection."),
    rule("P.spatial_visual", [("visual", "placeholder"), ("dimensionality", "3d"), ("representation_goal", "spatial_structure")],
         ("requires:representation", "spatial_geometry"), "Depict the three-dimensional structure, not just a flat symbol."),
    rule("P.visual_honesty", [("visual", "placeholder"), ("data_import", "not_parsed")],
         ("requires:visual_disclosure", "illustration_only"), "Do not present an illustration as imported data."),
    rule("P.reference", [("reference", "provided"), ("changes", "explicit_only")],
         ("principle", "reference_baseline"), "Preserve the reference's structure except authorized changes."),
    rule("R.reference", [("principle", "reference_baseline")],
         ("requires:layout", "reference_structure"), "Compare actual regions and hierarchy to the reference."),
    rule("P.representation", [("visual", "placeholder"), ("entity_type", "?kind")],
         ("requires:visual_subject", "?kind"), "A placeholder should depict the represented entity type."),
)


def _triples(items):
    result = set()
    for item in items:
        if not isinstance(item, (tuple, list)) or len(item) != 3 or any(not isinstance(x, str) or not x or x.startswith("?") for x in item):
            raise ValueError("Facts and observations must contain three nonempty literal strings")
        result.add(tuple(item))
    return result


def _match(pattern, fact, env):
    env = dict(env)
    for p, f in zip(pattern, fact):
        if p.startswith("?"):
            if p in env and env[p] != f:
                return None
            env[p] = f
        elif p != f:
            return None
    return env


def infer(facts, rules=RULES):
    """Compute finite closure; keep one deterministic proof per inferred fact."""
    initial = _triples(facts)
    if any(p.startswith("requires:") for _, p, _ in initial):
        raise ValueError("Requirements must be derived, not supplied as facts")
    known = set(initial)
    proofs = {}
    while True:
        additions = {}
        for r in rules:
            matches = [({}, ())]
            for pattern in r.premises:
                matches = [(bound, used + (fact,)) for env, used in matches
                           for fact in sorted(known) if (bound := _match(pattern, fact, env)) is not None]
            for env, used in matches:
                conclusion = tuple(env[x] if x.startswith("?") else x for x in r.conclusion)
                if conclusion not in known and conclusion not in additions:
                    additions[conclusion] = {"rule": r.id, "rationale": r.rationale, "premises": used}
        if not additions:
            break
        known.update(additions)
        proofs.update(additions)
    return known, proofs


def audit(facts, observations, rules=RULES):
    """Audit independent observations, distinguishing missing, conflict and mismatch."""
    known, proofs = infer(facts, rules)
    seen = _triples(observations)
    def trace(fact):
        proof = proofs.get(fact)
        if not proof:
            return {"fact": fact, "source": "declared_fact"}
        return {"fact": fact, "rule": proof["rule"], "rationale": proof["rationale"],
                "premises": [trace(p) for p in proof["premises"]]}
    requirements = []
    for subject, pred, expected in sorted(known):
        if not pred.startswith("requires:"):
            continue
        prop = pred.removeprefix("requires:")
        actual = sorted(v for s, p, v in seen if s == subject and p == prop)
        alternatives = {v for s, p, v in known if s == subject and p == pred}
        status = ("requirement_conflict" if len(alternatives) > 1 else
                  "unobserved" if not actual else "observation_conflict" if len(actual) > 1 else
                  "pass" if actual == [expected] else "mismatch")
        requirements.append({"subject": subject, "property": prop, "expected": expected,
                             "observed": actual, "status": status, "proof": trace((subject, pred, expected))})
    return {"principles": [trace(f) for f in sorted(known) if f[1] == "principle" and f in proofs],
            "requirements": requirements, "findings": [r for r in requirements if r["status"] != "pass"]}


def compose_rules(rules=RULES):
    """Propose reusable implications by substituting a rule into another.

    Exact shared pattern matching is intentionally conservative. Candidates
    preserve the antecedents of both rules, and are not automatically activated.
    This is logical composition, not discovery of unsupported domain facts.
    """
    candidates = []
    seen = {(frozenset(r.premises), r.conclusion) for r in rules}
    for upstream in rules:
        for downstream in rules:
            if upstream.id == downstream.id or upstream.conclusion not in downstream.premises:
                continue
            premises = tuple(dict.fromkeys(upstream.premises + tuple(
                p for p in downstream.premises if p != upstream.conclusion)))
            signature = frozenset(premises), downstream.conclusion
            if signature in seen or downstream.conclusion in premises:
                continue
            # Built-in rules share a single subject variable. Avoid composing
            # custom rules with other variables whose bindings may collide.
            variables = {part for triple in premises + (downstream.conclusion,) for part in triple if part.startswith("?")}
            if variables - {"?subject"}:
                continue
            seen.add(signature)
            candidates.append({"id": f"{upstream.id}+{downstream.id}",
                               "premises": premises, "conclusion": downstream.conclusion,
                               "derived_from": [upstream.id, downstream.id],
                               "status": "candidate", "rationale": [upstream.rationale, downstream.rationale]})
    return candidates
