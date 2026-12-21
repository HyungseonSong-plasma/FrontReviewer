# FrontReviewer — Principle & Inference Core v0.3

FrontReviewer derives **semantic interface obligations** from explicitly modeled
user goals, system capabilities, data and context. It is not a trained reviewer,
a product-specific checklist, or an image generator.

## Design premise

An interface mediates user goals and system operations. Start with facts about
the product and task; derive obligations, synthesize a candidate semantic design,
then verify candidate design and sample values. Never assume unavailable facts.

```text
Product facts + task and context
          | derive
     Principle obligations  ---> trace: premise / principle / subject
          | synthesize
     Semantic UI projection
          | verify
     Gate: semantic_pass | conditional | blocked
```

## Executable principles

| Principle | Derived contract |
|---|---|
| Purpose | Controls must belong to the declared context and goal. |
| Completeness | Required operations and data must be present; unavailable required operations block. |
| Accuracy | Availability, kind, unit, source, choices and declared sum invariant must agree with facts. |
| Consistency | Matching action roles share a semantic style token. |
| Causality | Available operation declares its effect; the candidate must match it. |
| Context | Numeric fields in a sweep expose enable/start/end/count rather than a single value. |
| Adaptability | Dialogs start at content-based size, fit the viewport and allow scrolling; resizable dialogs expose all edges and corners. |
| Action hierarchy | In a dialog, the committing action receives the primary theme token; dismissal and auxiliary actions remain secondary. |
| Minimality | Internal/scaffolding copy and columns without task contribution stay out of the working view; relevant warnings and provenance remain. |
| Alignment | Comparable input fields share a leading alignment anchor and unit column. |
| Evidence gate | A configuration without verified source evidence exposes no editable parameters and cannot be applied. |
| Decision relevance | A collection summary binds task-relevant facts and units to the individual record, with an explicit unknown policy. |

Minimality is currently bounded to excluding irrelevant semantic controls and declared internal copy;
visual hierarchy, ergonomics, full state reachability, design optimization and
actual backend effects require future verifiers. Unknown sweep limits produce a
notice, not invented physical limits. Sample-free data checks are unverified.
The semantic pass is not proof of final front-end quality.

## Run (Python 3.10+, no dependencies)

```sh
python -m unittest discover -s tests -v
python -m frontreviewer examples/synthetic.json --samples examples/samples.json
node web/test_dialog_geometry.js  # optional web geometry check
```

The second command writes `build/design.json` and `build/report.json`.
To review a manually changed design:
```sh
python -m frontreviewer examples/synthetic.json --candidate build/design.json --samples examples/samples.json
```

Exit code 1 means blocking findings; conditional reports include unresolved notices.
Input evidence is a traceable human-authored premise, not automatically verified documentation.

## Model contract (schema_version: 1)

- `operations`: identifier -> label, availability (available/unavailable/unknown),
  semantic role, effect (if available), evidence.
- `fields`: identifier -> label, kind, source, evidence; numeric fields explicitly
  declare a unit. Choice fields declare alternatives. Optional numeric bounds
  are facts, not defaults.
- `contexts`: identifier -> user goal, required/optional actions and fields,
  optional sweep_fields (subset of required numeric fields).
- `invariants`: optional declared sum constraints over numeric members.
- `presentation` (optional, backward-compatible): dialog goals and compact/variable
  profile with explicit resize preference and commitment vs dismissal intents; copy purpose, audience, context and text; collection summaries with a selection goal and decision field references; table columns classified by task contribution; comparable form fields; configuration evidence status with source and known fields.
  The projection is in `design.presentation.nodes`. See `tests/test_presentation.py`
  for an independent fixture. These contracts must be consumed by the renderer; `web/dialog_geometry.js` provides reusable pure viewport-relative resize calculations for all eight directions. It does not bind DOM events. The configuration gate trusts declared source status rather than independently validating a source; absent or uncertain evidence must be marked missing. The core
  does not measure actual dialog dimensions or semantically understand
  arbitrary copy. Unknown data must remain explicitly unknown, not guessed.
- `design.contexts[context].nodes`: keyed by `action:<id>` or `field:<id>`.
  Each node is a semantic projection; renderers may map it into different controls.

The sole included fixture is fictional and contains no private product documents.

## Research and review protocol

1. State a review observation with context, stable target and expected outcome.
2. Classify the cause: incorrect product fact, missing task/context, missing or
   over-broad principle, faulty inference, rendering issue, or unknown evidence.
3. Amend the smallest relevant abstraction; do not turn each comment into a
   product-specific core rule.
4. Add an independent positive and negative regression case; verify transfer
   by changing domain/example and check for false positives.
5. Rerun tests and generate the next prototype. Keep product-specific models
   outside the reusable public core.

## Roadmap

- v0.2: presentation contracts for adaptable surfaces, purpose-scoped copy and decision summaries (implemented).
- v0.3: eight-direction resize geometry, dialog action hierarchy, task-relevant table columns, form anchor and configuration evidence gate (implemented).
- Next: task/state graph, dependencies, preconditions, render-aware verification and accessibility.
- v0.4: competing designs, cost criteria and repair traces.
- Later: evidence extraction and assisted model construction; no claim of autonomous
  screenshot-to-product inference in v0.3.
