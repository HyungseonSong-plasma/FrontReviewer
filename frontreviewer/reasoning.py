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
    rule("P.variant", [("selection", "mode"), ("editor", "mode_dependent")],
         ("principle", "contextual_editor"), "A mode controls the applicable input form."),
    rule("R.variant", [("principle", "contextual_editor")],
         ("requires:editor_visibility", "active_mode_only"), "Expose only the inputs applicable to the selected mode."),
    rule("P.entity_variant", [("principle", "entity_state"), ("principle", "contextual_editor")],
         ("principle", "entity_mode_state"), "Mode-dependent edits belong to the selected entity and mode."),
    rule("R.entity_variant", [("principle", "entity_mode_state")],
         ("requires:mode_state", "entity_and_mode"), "Preserve independent state across entity and mode switches."),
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
