# Functional Invariant Engine (v0.33)

## Purpose and ownership

A functional invariant is a relationship that must remain true across
a change of input, state, time or selection. This is not another visual
style rule or a learned application-specific test corpus.

- **Principia** owns general symbolic inference, rule proofs and auditing.
- **FrontReviewer** owns the UI semantic adapter, invariant vocabulary,
  consequence-to-invariant mapping, bounded relational oracle, contract and
  evidence validation, and integration into the generation/repair handoff.
- **Host/GPT** interprets a sparse brief or source span into typed semantic
  intent, resolves evidence-supported applicability, and obtains independent
  policies and input observations. It must not derive the expected result
  from the implementation under test.
- **Application/measurement adapter** provides raw observed behavior.
  Simulation is not equivalent to an actual browser run or backend test.

## Workflow

1. Before generation, derive provisional invariant templates from the
   consequence graph with `invariant_templates_from_consequences`.
2. After generation, pass the exact HTML and v0.31 verification plan to
   `make_invariant_plan`. Optionally provide semantic obligations with
   unique id, scope, intent, owner, reason, exact start/end/quote anchors
   and domain_contract_required.
3. Bind an independently justified applicability decision and policy with
   `bind_invariant` before observing behavior. The first qualifying event
   requires explicit comparison (ge/le/eq), strict-after-origin start,
   inclusive cutoff, complete coverage basis and ISO cutoff date.
4. Record raw observations with `record_invariant_trial`, including
   execution ID, evidence and level. Evaluate using `evaluate_invariants`.
   Source, plan, contract, trial and report digests link the artifacts;
   these are integrity checks, not authentication of provenance.
5. HTML review includes the plan and report; its generation handoff
   includes provisional templates and only actual-browser observed
   counterexamples in the repair lane. Evaluate again after regeneration.

The CLI accepts `--invariant-evidence evidence.json` with keys
`semantic_obligations`, `contracts` and `trials`. A programmatic review
can use the corresponding `invariant_*` keyword arguments.

## Coverage and boundaries

Eleven general invariant kinds: identity partition, revision freshness,
state isolation, invalid commit preservation, historical immutability,
prerequisite explanation, projection consistency, first qualifying event,
collection completeness, aggregate allocation, independent authority.
The last two are explicit domain blockers unless the required independent
domain validation is supplied by a future adapter; the engine does not
invent hardware allocation rules or permission backends. All cases can
abstain for applicability, missing observations, incompatible units,
ambiguous date order, or conflicting receipts. No inferred no-match from
incomplete coverage. Decimal strings and integers avoid float ambiguity.

For ordered observations the oracle independently computes the earliest
qualifying event inside the declared scope and interval, not by trusting
the displayed event. The collection oracle separately checks the scoped
record census so missing rows cannot be mistaken for successful checks.
The temporal conventions are explicit supported policy choices, not
universal industry rules. Data completeness and provenance must be
established externally. There is no live financial data, market convention,
specific UI toolkit, or solver behavior built into this module.

The engine is deterministic and rule-driven. It does not autonomously
translate arbitrary natural language into all needed intents, independently
discover every domain convention, generate all runtime adapters, or prove
whole-product correctness. Source interpretation and measurement remain
explicit inputs. A simulated pass is provisional; a real browser receipt
can support a scoped finding but is not a release certificate.
