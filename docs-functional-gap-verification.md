# Functional gap verification (v0.31)

## Boundaries

FrontReviewer owns application-specific inference adapters, scenario
contracts, browser observation and functional-gap classification.
Principia remains the reusable rule/proof library called by the existing
Consequence Reasoning Engine. No Principia API or rule changes.

```
FrontReviewer
  HTML + JS -> extraction -> dependency discovery
      -> consequence reasoning <-> Principia (typed inference)
      -> functional_gap_verification.make_verification_plan
      -> contract binding (host interprets applicable UI requirements)
      -> functional_probe_runner (optional local trusted browser)
      -> raw observations -> functional_gap_verification.verify_functional_gaps
      -> specification_completion -> targeted generation/repair handoff
```

## Principle

One case per exact consequence lane, requirement and initiating scenario.
The engine supplies observation roles, source witnesses, candidate literal
DOM selectors when available, and intent. Do not assume equal labels denote
the same operation, condition or scope. Contract authoring and reliable
mapping of trigger/expected values remain host responsibilities in v0.31.
Seal the source-bound contract **before** observing the result:
baseline, measured source mutation, capability-specific outcomes, and
positive control after repair/restore. Domain policy is not invented from
markup. A failed effect only becomes a repair candidate when controls and
applicability are established and actual browser observations support it.
This identifies missing/incorrect behavior, not absence of a code symbol.

The engine retains each case result and aggregates by requirement, with
partial coverage explicit. All scenario checks must pass before the
corresponding tested obligation is suppressed from the generation handoff.
The release gate always remains incomplete product verification.

| Result | Meaning |
|---|---|
| VERIFIED_SCENARIO | Applicable scenario's raw browser checks met; not global verification |
| OBSERVED_FUNCTIONAL_GAP | Browser counterexample with valid controls and applicable contract |
| SIMULATED_SCENARIO_OK / SIMULATED_GAP_CANDIDATE | Event simulation evidence only, never automatic repair or pass |
| CONFLICTING_OBSERVATIONS | Incompatible live outcomes; investigate, not automatic repair |
| INSUFFICIENT_OBSERVATION / UNOBSERVED | Missing or unestablished observation/controls |
| APPLICABILITY_UNRESOLVED | Static interpretation has not been established |
| DOMAIN_UNDETERMINED | Actual scheduling/authorization policy is unknown, even if the mock passes |
| NOT_APPLICABLE_TO_MOCK | Host source-anchored interpretation for provisional scope; not domain proof |

## Two-pass API

```python
from frontreviewer.html_review import review_html
from frontreviewer.functional_gap_verification import bind_case
from frontreviewer.functional_probe_runner import bind_probe, run_probe

review = review_html(html)
plan = review["functional_verification_plan"]
case = plan["cases"][0]
# Host prepares checks for every role, e.g.:
# {"operator": "eq", "expected": "stale", "measurement": "Read readiness after change"}
# applicable = {"decision": "APPLICABLE_TO_MOCK", "reason": "...",
#               "anchors": [{"start": 0, "end": 4, "quote": html[:4]}]}
contract = bind_case(html, plan, case["id"], checks=checks,
                     applicability=applicable)
binding = bind_probe(html, contract, steps)
execution = run_probe(html, contract, binding, trusted_html=True)
# If execution unavailable, keep its absence explicit.
trials = [execution["trial"]] if execution["trial"] else []
review = review_html(html, functional_contracts=[contract], functional_trials=trials)
```

Use matching dependency parser/focus options for both calls. The CLI
`python -m frontreviewer.html_review mock.html --out review.json` emits
the plan and classifications. Supply `--functional-evidence packet.json`
with contracts and trial receipts from the exact same source and plan.

Probe steps support exact ID or bounded data attribute selectors, normal
click/check/uncheck/fill/select, and explicit value/text/visibility/count/
enabled/checked/data-or-aria-attribute readings. Effects need independently
observable DOM/output state; where only internal state is visible, use an
honest host or simulation receipt or add a dedicated independent readout.
No arbitrary JS injection or business method calls. Ordered roles, trigger
interaction and positive control interaction are required. Unavailable,
ambiguous, or failed steps withhold later observations. One fresh offline
browser context per trial; explicitly trust the local mock first. Actual
browser execution requires optional Playwright and installed Chromium.

Bounds: 1024 cases/contracts, 2048 trials, 80 steps per browser binding,
16 KB/check value or raw witness; explicit omissions. Raw measured values
are compared with sealed expectations, not an adapter's pass/fail label.
Receipts are integrity-bound, not signed or authenticated; an imported
"LOCAL_BROWSER_UI" receipt is a caller provenance assertion. Semantic
appropriateness of host expectations is not guaranteed. A source edit
requires rebuilding the plan and bindings; never replay stale evidence.
No extrapolation to backend, real solver, or platform authorization.

Public tests use independent synthetic contracts and stub locators. Private
QPX evidence is excluded from the repository.
