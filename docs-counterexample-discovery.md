# Functional Counterexample Discovery (v0.36)

## Ownership and scope

v0.34 interprets task frames; v0.35 recursively derives guarded functional
closure obligations. v0.36 asks whether modeled distinctions are sufficient
to satisfy an independent synthetic outcome policy under alternate worlds.

- **FrontReviewer counterexample_models** owns finite generic state models
  and partition/separating-information analysis. It executes trusted local
  pure oracles, not application code, finance data or actual solver rules.
- **FrontReviewer counterexample_discovery** owns context-local scenario
  triggers, mapping from model results to scoped design candidates, guards,
  acceptance scenarios and research questions.
- **Principia** derives scenario applicability from closure obligations and
  resolution class from the computed model result. No changes to the
  Principia library are needed.
- **FrontReviewer counterexample_design_projection** optionally maps a
  declared draft design's information to model roles with exact source spans.
- **Functional Invariant Engine / functional gap verification** remain the
  independent source-specific runtime verification lanes. The synthetic
  counterexamples never authorize actual implementation repairs.
- **Host/GPT** interprets unsupported task language, supplies any exact
  design-role mappings, resolves actual policies and applicability, and
  generates the application.

No model training or application-specific lookup table is involved. The
generic finite state families and oracles are authored engineering models,
not learned or exhaustive. Their applicability has to be independently
established in each product.

## Counterexample algorithm

1. Reproduce the exact-source v0.35 closure (including a host interpretation
   or guarded original-brief archetype). Each frame or explicit link is a
   separate context. Do not pool independent capabilities across scopes.
2. Principia selects a model when its parent closure obligations exist.
   Those obligations are candidates, not claims of implemented functionality.
3. Enumerate a bounded set of distinct worlds with raw state fields. Compute
   the expected outcome for each world using an explicit independent
   synthetic oracle.
4. Partition the worlds by equality of an explicitly declared baseline
   information projection. If two worlds have the same projection but
   different required outcomes under the synthetic policy, record a contrast
   with both worlds, common projection, changed fields and computed outcomes.
   No contrast or a constant oracle is not a product pass.
5. Exhaustively evaluate candidate-field subsets in increasing cardinality.
   Return all minimum-cardinality extensions among the supplied fields for
   which every pair of worlds with unequal outcomes is separated. An
   unseparated contrast has no sufficient modeled extension; do not assert
   that it has been solved. This is minimum information only within the
   supplied finite model, not a globally minimal UI specification.
6. For policy models hold the entire world fixed and evaluate multiple
   explicitly named synthetic policies. When the outcomes differ, request the
   actual authoritative policy rather than pick one. Field separation cannot
   decide a policy.
7. Principia classifies a separable modeled contrast as
   DESIGN_REFINEMENT_CANDIDATE or COVERAGE_STRESS_CASE when an existing
   closure requirement already covers the generic distinction. Policy
   divergence is DOMAIN_POLICY_UNDETERMINED with links to existing blockers.
   Inherit every parent guard and conditional task activation; attach model
   assumptions and transitive domain contract needs. Include separate
   provisional invariant templates, never runtime observations or repairs.

For example, the finite overlap model holds a synthetic resource budget of
3 and two demands of 2 fixed. Two unit-duration tasks can fit when scheduled
separately, but under the illustrative concurrent-occupancy accounting
policy they cannot both fit simultaneously. A second synthetic policy
reserving all requested demand gives another outcome for the same plan.
The proof of distinction calls for actual accounting and relevant overlap
information if that policy applies; it does not prescribe a real resource
limit, a schedule or a particular UI control.

Other model families cover dependency readiness, changed workset membership,
mixed terminal outcomes, stale preflight, comparison predicates, interval
boundaries, temporal ordering/coverage, historical information availability,
reservation conflicts, uncertain mutation/retry, concurrent drafts, partial
transfer, late responses, missing input policy, and subset retrieval.

## Optional declared design projection

The baseline projection is an illustrative abstraction of a plausible
incomplete design, **not** automatic evidence that the original text or an
existing HTML implementation omits those fields. The optional adapter
allows a host to declare the semantic information represented in an actual
draft design source:

    from frontreviewer import make_design_projection_task, review_design_projection
    task = make_design_projection_task(counterexample_report, design_text)
    # host supplies source-bound mapping with exact role and scope anchors
    review = review_design_projection(counterexample_report, design_text, mapping)

The mapping is bound to the counterexample report digest, exact design source
hash and source kind (DESIGN_TEXT or HTML_SOURCE). Each projection case has a
scope span, explicit coverage interpretation and an exact span per mapped
information role. The same finite oracle is re-evaluated with the mapped
subset as its projection. Policy cases cannot be resolved by role mapping.

- DECLARED_PROJECTION_CONTRAST: a host-interpreted complete design scope
  still leaves an abstract contrast and a modeled separator. Candidate only.
- PARTIAL_PROJECTION_UNRESOLVED: unbound information is unknown; do not infer
  it is absent from the design.
- BOUND_INFORMATION_SEPARATES_MODEL: mapped information separates the finite
  model. This is not proof of implementation correctness or actual policy.
- DECLARED_PROJECTION_MODEL_UNRESOLVED / DEGENERATE_MODEL: no established
  sufficient modeled design change.

Anchors establish text provenance; interpreted completeness or semantics may
still be wrong. The adapter never automatically equates a UI label to a
functional behavior and does not infer complete coverage from markup.

## Integration

    from frontreviewer.specification_completion import complete_specification, generation_handoff
    plan = complete_specification("Sweep run interface")
    handoff = generation_handoff(plan)

The report is available as counterexample_discovery. The generation handoff
separates counterexample_refinements, counterexample_stress_cases,
counterexample_policy_blockers, counterexample_research_queue and
counterexample_invariant_templates. The generation prompt includes a
witness summary, synthetic policy, open guards and independent acceptance
scenario. No direct routing to functional_gap_repairs is permitted.

Optional attach_counterexample_design_projection(plan, design_source,
mapping, source_kind=...) adds a separate design review lane. The
specification CLI accepts --design-source and --design-projection together.
review_html(..., original_brief=..., counterexample_design_mapping=...)
and the HTML CLI --counterexample-design can attach an exact-HTML source
interpretation, not a runtime probe. Without an original brief no task
counterexample plan is inferred from generated labels.

## Limits and verification

Bounded maximum worlds, fields, policy variants, cases and source spans are
enforced; context-without-model and omitted cases remain visible. Trace
digests bind the enumerated worlds/outcomes; report digests bind source,
closure and roster, not authenticity of a host's interpretation. A model
cache may reuse an identical finite analysis in different contexts; reported
world evaluations count represented world/policy checks, not physical CPU
executions. Actual financial, hardware, permission, scheduler, calendar,
availability or retry semantics are not inferred from synthetic examples.
The next stage should resolve applicability and domain-policy evidence,
then integrate accepted distinctions into the generation workflow.
