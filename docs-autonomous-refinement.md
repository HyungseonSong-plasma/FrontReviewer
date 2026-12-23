# v0.39 — Autonomous Refinement Engine

## Ownership and boundary

FrontReviewer owns the immutable task/evidence plan (v0.34–0.38), the independent
acceptance suite, source diagnostics, finite design projections, local
observation interpretation (v0.31–0.33), regression decision and bounded
session. Principia remains the existing reusable inference dependency.
The host (GPT or any other generator) owns HTML generation and repair. An
independent trusted host can bind semantic observations and design projections
to new candidate sources. It must not share authority with the candidate
generator or treat a source label as proof of behavior.

```text
Original brief + authorized evidence
  -> FrontReviewer: specification / applicability / evidence plan
  -> freeze independent acceptance cases and policy
  -> host: generate standalone HTML
  -> FrontReviewer: review exact source + optional offline browser
       + independent design/functional/invariant bindings
  -> compare against last accepted review
  -> accept progress OR retain last accepted source
  -> host: repair from evidenced gaps and protected controls
  -> review again until bounded stop
```

No calls to model, finance, hardware or production APIs occur implicitly.
A generator cannot change the frozen plan, expected outcomes or policy merely
by returning new HTML. Digests support consistency and exact-source binding,
not authentication against a malicious host that can rewrite the whole session.

## Independent suite

Create cases **before** candidate generation. A source census uses exact
ID/data-marker selectors and count, optionally excluding hidden markup.
It measures markup presence, not browser visibility or feature behavior.
A workflow uses bounded declarative browser steps (see
`functional_probe_runner`), fixed comparisons, baseline, trigger,
positive control and at least one outcome. A complete successful receipt
and meaningful controls are required for either PASS or FAIL. Missing,
partial and unauthorized observations remain UNOBSERVED. Source and
runtime are independent lanes. Initial generation receives binding
selectors, original intent and the upstream handoff, not private expected
vectors. The repair request exposes actionable failing measurement intent
but does not rewrite the oracle. Target links are not coverage certificates.

## Python integration

```python
from frontreviewer import (
    prepare_refinement, run_refinement, refinement_result,
    next_refinement_request, submit_refinement,
)

session = prepare_refinement(
    "Create an order explorer",
    cases=[{
        "id": "order-selector", "kind": "SOURCE_PRESENCE",
        "intent": "Provide an order selector",
        "target_ids": [], "selector": "#orders",
        "expected_count": 1, "visible_markup": True
    }],
)
# Host supplies HTML only; these callbacks are user-provided.
# session = run_refinement(session, generator=generate_html, refiner=repair_html)

request = next_refinement_request(session)
# session = submit_refinement(session, candidate_html,
#     request_sha256=request["request_sha256"])
# result = refinement_result(session)
```

Alternatively supply the exact completed v0.38 plan with `plan=...`. JSON
round trips preserve state; request digests reject stale/foreign submissions.
Optional `observation_provider` and `design_provider` use the existing
source-bound contract protocols. Assertions and results are kept separate:
an abstract projection may resolve a declared finite design contrast, never
verify a runtime invariant. Simulated trials remain unobserved for runtime
repair decisions. A provider must be audited and independently trusted.
No observation provider is necessary for markup or the fixed suite.

For trusted local authored mocks only, enable capture in the policy and supply
an execution authorizer that approves the exact candidate hash and contents.
The existing offline context blocks network requests; it is **not** a
general-purpose sandbox for arbitrary untrusted executable code. No explicit
authorization means no scripted fixed workflow. A missing browser is
UNOBSERVED, not a pass. Keep product contracts and generated HTML private.

## File handoff

```bash
python -m frontreviewer.refinement_cli start --brief-file brief.txt \
  --cases cases.json --out session0.json --request request0.json
# Host reads request0.json and writes candidate0.html.
python -m frontreviewer.refinement_cli submit --session session0.json \
  --request request0.json --candidate candidate0.html \
  --out session1.json --next-request request1.json
# Repeat with the next request until its JSON value is null.
python -m frontreviewer.refinement_cli result --session session1.json \
  --out result.json --accepted-html accepted.html
```

The CLI accepts a completed plan JSON instead of the brief, optional policy
JSON, and an explicit exact-source SHA-256 authorization and browser path.
It does not invoke a generator or the optional Python-only host adapters.

## Acceptance and stopping

Compare stable identity + expectation fingerprints across revisions.
A repair is accepted only if at least one prior FAIL becomes PASS, no
previous PASS regresses, no observed outcome disappears/becomes unknown,
no expectation changes, no new failure is observed, and existing controls
retain identity, reachability, labels and declared contracts. Markup-only
progress cannot justify adding unrelated controls. With rendered capture,
the observed visible control inventory is also preserved. An initial revision
is a baseline, not a product-quality pass. Rejected HTML never replaces the
last accepted revision. Bound attempts and consecutive rejection budgets;
duplicate candidates, provider failures, missing evidence and no remaining
actionable gaps stop distinctly. The release gate always stays
INCOMPLETE_PRODUCT_VERIFICATION.

This intentionally conservative v0.39 policy may reject legitimate deletion,
relabeling or structural redesign, even when they would improve usability.
Assertions don't imply global visual/design quality or exhaustive functional
coverage. A separate explicit migration authorization and stronger runtime,
visual and domain-specific verification are future work. User review cannot be
guaranteed unnecessary; unresolved domain decisions remain visible.
