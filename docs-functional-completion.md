# Functional completion (v0.26)

FrontReviewer now has a separate functional-completion lane. It asks what
must be possible to achieve the declared goal, rather than whether an
existing control is styled or wired correctly.

## Ownership and interface

- `html_extractor.py` (FrontReviewer): source-bound inventory. Reads declared
  contexts, action effects/targets, worksets, and capacity fields. No DOM or
  solver behavior is invented.
- `functional_completion.py` (FrontReviewer): semantic scope, workflow edges,
  active rule roster, capability-gap classification, implementation handoff,
  and acceptance probes.
- Principia: generic forward chaining/proof traces invoked by that module.
  No domain rules or new code in Principia.
- Generation host: consumes the handoff alongside the original brief/source,
  resolves design choices and edits the frontend; runs acceptance probes.
  The Python module does not synthesize arbitrary HTML or execute backend jobs.

`python -m frontreviewer.functional_completion app.html --out gaps.json`

The same report is included in `review_html(...)["functional_completion"]`.
It is an independent lane, not a retroactive change to the quality score.

## First generalized workflow family

A generated workset and a reachable resource configuration context containing
finite shared resource quantities imply an execution contract. Principles:
workset execution policy, total versus per-item allocation, identity, aggregate
feasibility, reconciliation and coherent commit. This applies to rendering
variants, document export workers, simulations and other bounded batch tasks.
A fixed serial policy or an automatic backend scheduler can satisfy a
requirement; a visible mode selector is not universally mandatory.

Signals: a non-empty declared `sweep_fields` list or
`workload: "generated_collection"`; a reachable action with
`target_context` or exact `open_<context-id>` effect; at least one numeric
field declaring `semantic_role: "resource_capacity"`, source
`resource_capacity` or source `illustrative_hardware`. Semantic matches
are scoped to this edge; unrelated pages and single-item workflows do not
trigger the family.

A destination can declare `functional_capabilities` as an object mapping
capability IDs to a nonempty policy string in a `{"policy": "..."}` object.
These statements are design declarations, not proof of implementation.
Unrepresented requirements are marked MISSING_FROM_DECLARED_CONTRACT.
Absent supported workflow evidence is not a pass. A runtime probe must
demonstrate actual consistency; parallel backend support remains unverified.

The next extension is an evidence-anchored semantic goal graph adapter for
unstructured HTML and minimal briefs, plus additional task families and an
implementation/verification loop. Do not promote speculative functionality
or fix absent backend contracts automatically.
