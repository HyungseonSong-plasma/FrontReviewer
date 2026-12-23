# v0.40 — Sparse-brief qualification

## Module boundaries

- `sparse_goal` (FrontReviewer): requests provisional task interpretations of
  unparsed brief units, validates exact original spans and explicit
  assumptions, runs existing v0.34–0.38 engines on each hypothetical clause
  separately, and renders guidance. This is not a new intent classifier.
- `role_acceptance` (FrontReviewer): freezes independent semantic-role
  cases before HTML exists. Later binds existing exact source surfaces
  and executes bounded local relational UI probes.
- `autonomous_refinement` (FrontReviewer): retains the original plan, role
  suite, and optional goal report throughout the v0.39 generation/review/
  repair loop. Rejects previously observed role-selector substitutions.
- `qualification` (FrontReviewer): reports first/final source and runtime
  evidence separately, including missing observations and a narrow local
  qualification gate. Product release remains incomplete.
- Principia: existing symbolic reasoning dependency.
- Host: interprets unclear original intent, separately defines an
  applicable test oracle, generates/repairs HTML, interprets semantic roles
  in the generated source, and explicitly authorizes exact trusted source
  execution. No implicit GPT or backend API calls.

A sparse corpus is not training data. The goal interpreter may propose that
"stock reconciliation" is a comparison of two scoped operands. The engine can
derive operand alignment, an outcome and provenance requirements for that
hypothesis. It cannot declare the real accounting or permission policy. The
original source and its unparsed units are retained. Multiple interpretations
for one unit are alternatives, not cumulative requirements. An incomplete,
unmodeled or prohibited interpretation does not yield positive guidance.
Hypotheses are never added as authoritative original-plan applicability
answers, and their unresolved status blocks product completion.

## Held-out semantic acceptance

The role suite is independently frozen **before** generation. A role describes
a meaningful control, field or view, not a concrete HTML identifier. The
initial request contains only the original plan and provisional guidance;
role names, scenario IDs, specific expectations, binding selectors and
test vectors in the held-out role suite are not appended. Do not also
supply the legacy fixed-selector suite when strict request-level isolation
is required. This isolates the request payload, not the model/author's
knowledge: genuinely blind evaluation needs separate trusted participants.

After candidate generation call `make_role_binding_task(html, suite)` for
an independent interpretation. It includes role intents and exact source,
not the comparisons or test vectors. Map roles to distinct unique exact
ID/data-marker selectors with exact opening-tag spans and a reason. The
validator rejects duplicate identities even if two selectors alias one DOM
node, foreign sources, arbitrary selectors, wrong control kind, tags in
non-UI source sections and unanchored mappings. It cannot authenticate
semantic interpretations, infer missing dynamic DOM from source or guarantee
a source binding is rendered and usable.

Two case kinds:

- SOURCE_ROLE: a bound, non-hidden authored role is a source diagnostic.
  A separately declared missing role in a complete authored-source scope
  is a declared design contrast, not verified runtime absence. Omitted or
  uncertain roles remain UNOBSERVED. The adapter must abstain rather than
  declare absence when a dynamically created alternative may exist.
- RELATIONAL_WORKFLOW: steps identify semantic surfaces instead of selectors.
  They measure the same visible control state before, after an actual
  changed trigger and after restoration; at least one independent effect is
  measured before restore. Effects may also refer to pre-trigger or
  restored observations. Relations can compare identity (eq/ne), nonempty
  substring containment, numeric equality and one level of bounded decimal
  difference or sum. Actual values are read from the UI, not copied from the
  desired implementation. Distinct observations and controls are required.
  Incomplete, simulated, unauthorized and unavailable runtime observations
  remain UNOBSERVED. Source presence never substitutes for runtime.
  Tests are bounded local UI scenarios, not full business/domain checks.

Example relation (where observation roles are defined by the scenario):

```json
{"id":"variance-matches","measurement":"Difference of two observed operands",
 "operator":"number_eq","left":{"observation":"variance"},
 "right":{"difference":[{"observation":"actual"},{"observation":"recorded"}]}}
```

No arbitrary evaluation or network operations in the runner. Use a locally
installed Playwright/Chromium for exact trusted standalone mock HTML.
A missing browser is explicitly unavailable and is not a successful test.
The offline context is not a general-purpose untrusted-code sandbox.

## Python/CLI integration

```python
from frontreviewer import (
    make_sparse_goal_task, resolve_sparse_goals, prepare_refinement,
    next_refinement_request, submit_refinement, qualification_report,
)
from frontreviewer.specification_completion import complete_specification
plan = complete_specification("Build a volunteer signup frontend.")
task = make_sparse_goal_task(plan)
# A trusted host supplies exact original-span hypotheses as goal_packet.
# An independent evaluator supplies role_cases before HTML generation.
# goals = resolve_sparse_goals(plan, goal_packet)
# session = prepare_refinement(plan=plan, role_cases=role_cases,
#     goal_resolution=goals, policy={"capture_browser": True})
# request = next_refinement_request(session)
# session = submit_refinement(session, html,
#     request_sha256=request["request_sha256"],
#     role_binding_provider=independent_binding_host,
#     execution_authorizer=approve_exact_trusted_source)
# report = qualification_report(session)
```

The existing callback API also accepts `role_binding_provider`. No
generator or interpreter implementation is installed automatically.

File workflow:

```bash
python -m frontreviewer.refinement_cli goal-task \
  --brief-file brief.txt --plan-out plan.json --out goal_task.json
# Host interprets goal_task.json -> goal_packet.json. Evaluator authors role_cases.json.
python -m frontreviewer.refinement_cli start --plan plan.json \
  --goal-packet goal_packet.json --role-cases role_cases.json \
  --out session0.json --request request0.json
# Generator produces draft.html from request0.json only.
python -m frontreviewer.refinement_cli role-task --session session0.json \
  --candidate draft.html --out role_task.json
# Independent host maps role_task.json -> mapping.json.
python -m frontreviewer.refinement_cli submit --session session0.json \
  --request request0.json --candidate draft.html --role-mapping mapping.json \
  --out session1.json --next-request request1.json
python -m frontreviewer.refinement_cli result --session session1.json \
  --out result.json --qualification-report qualification.json \
  --accepted-html accepted.html
```

Supply `--trusted-source-sha256` for the exact authorized executable mock
and `--browser-executable` if needed. Without authorization no scripted
workflow is run. For real local browser testing install Playwright +
Chromium separately in the execution environment. Repeat review/submit
until no next request; a missing runtime observation is not an actionable
defect without independent evidence. Product release remains
INCOMPLETE_PRODUCT_VERIFICATION even if the narrow declared scope passes.

## Qualification discipline

Report source roles, actual workflows and unresolved requirements separately.
A local declared scope pass requires at least one completed real workflow,
no unobserved or failed role cases, no other observed gap, and no requested
browser capture failure. It doesn't certify visual usability, exhaustive
behavior, real domain contracts, or user satisfaction. The provisional
hypothesis engine is host-assisted and the role oracle is independently
specified; neither replaces a broad benchmark or a separate blinded trial.
