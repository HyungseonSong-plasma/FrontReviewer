# Automatic Probe Generator — v0.22

## 1. Automatic HTML scenario planning

```sh
python -m frontreviewer.html_review mockup.html --out report.json
```

The report's `scenario_plan` compiles active inferred requirements (including
unobserved and mismatched requirements) into concrete steps, prerequisites,
selector/subject provenance, and expected semantic properties. An optional
inactive candidate screen stays in a separate lane. Explicit linked dialog
triggers and selectable rows provide browser-probe candidates. Native
constraints generate boundary candidates without submitting forms. They
test native validity flags, not application commits. Hidden fields require
activation; aria-required alone is not native required validation.

Actions named Save/Discard in one visible region with editable controls
suggest an experiment, not a confirmed transaction. The plan marks these
NEEDS_INTENT. Authored model schemas generate invalid value candidates for
required fields in validating contexts, with conditional and sweep-dependent
flags. The actual active context, baseline values, commit binding and
independent committed state remain prerequisites. No assumptions about
persistence, authorization, or business policy are made from label text.

The existing optional Chromium adapter can sample row targets, explicit
keyboard targets and linked dialogs. It does not yet execute arbitrary
arbitrary business workflow plans. In v0.23 native validity candidates can be
sampled separately, and explicitly instrumented synchronous mock-ups can use
a declarative browser workflow driver; see [adapter bindings](docs-adapter-bindings.md).
There is no real-browser certification from a source-only report.

## 2. Execute automatically generated record editor experiments

A shared protocol lets the engine test many products using one adapter per
product/integration rather than one hand-written test per finding:

```python
from frontreviewer.workflow_scenarios import execute_scenarios
report = execute_scenarios(explicit_declaration, trusted_resettable_driver)
```

The declaration contains an explicitly authored normative source, exact
HTML SHA-256, evidence scope, scalar field contracts and Boolean capabilities:
entity_scoped, explicit_commit, discard_available, switch_entity,
independent_permissions, validate_before_commit. Scopes are
EXECUTED_JS_STATE_HANDLER, EXECUTED_BROWSER_UI and TEST_FIXTURE_STATE.
Do not label a handler emulation as browser evidence. A helper,
`declaration_from_model`, reads field schemas of an explicitly selected
context and exact supported field identifiers, excluding conditional and
sweep-dependent fields. The adapter must establish its own real bindings.

The driver receives only a sequence of operations with parameters, not truth
labels, expectations, cases or outcomes. Every call must reset to an
equivalent isolated test instance and return JSON snapshots, one initial
snapshot followed by one snapshot for every operation:

- selected: stable record identifier
- records: map of IDs to independently read committed record objects
- draft: current editor field values (independently read)
- permissions (optional): map of IDs to explicit record origin and edit/delete
  authorization; separate from editor enabled state
- edit_available (optional): actual edit availability
- independent_edit_precondition (optional): explicitly established other edit
  preconditions, needed for permission tests
- navigation_confirmation (optional): actual pending navigation confirmation

The recognized operations are select(record), edit(field,value), commit(),
discard(). The adapter should exercise actual actions/handlers, not reproduce
the expected business implementation. Use JSON-semantic values; numeric DOM
strings can be normalized symmetrically when the declared field is numeric.
Unknown, rejected, or normalized inputs that do not establish the requested
test value abstain. The driver is trusted local test code; it is not a
sandbox. Never aim it at production records or external services.

CLI for trusted Node adapters:
```sh
python -m frontreviewer.workflow_scenarios mockup.html --declaration workflow.json --driver adapter.js --out workflow-report.json
```
Node receives the exact source file path as its first argument and the JSON
step list on stdin. It returns the snapshots array on stdout. Source digest
is checked before execution. A nonzero exit with 1 indicates measured target
mismatches, 2 denotes sampled/incomplete coverage. The adapter's claims
are not independently authenticated.

## 3. Experiments and inference

From the initial snapshot and explicit declaration, derive bounded trials:
- draft isolation before explicit commit;
- discard rollback;
- explicit commit publishes the edited value;
- committed-state isolation across different record identities;
- reselect restores the committed value;
- pending draft persists on away/return or explicit confirmation blocks departure;
- another record does not inherit pending values;
- invalid values are not published (blank, below/above bounds, exclusive bounds,
  nonnumeric, fractional and unsafe integer candidates where declared);
- explicitly authorized editing remains available independently of origin
  and deletion restrictions, where other editing preconditions are established.

Each trial must first obtain its expected property/value from the unchanged
Principia active roster. A different experiment cannot inherit a result from
another trial. Read actual before/after snapshots; if identity, valid edit,
commit, return or independent permissions are not established, abstain.
A failed upstream draft or save does not generate secondary speculative
failures. Apply one mutation per fresh trial. All records sampled are bounded
(maximum 12), fields bounded (16), and trials bounded (300); deferred trials
are recorded. A bounded test sample is never a full release gate.

The report contains generated steps, raw traces, subject-specific proof
traces, status and unresolved evidence. Counts summarize each trial's target
obligation only; collateral requirements derived by the same facts may remain
unobserved and are retained in case_audits. Repeated trials for different
records and values are not distinct defect types.

## 4. Limits

No autonomous extraction of arbitrary JavaScript persistence or permission
semantics. User/author intent or a trusted integration declaration is
required for those tests. No live browser is needed to execute a local
state/handler adapter, but that does not establish hit areas, focus, layout,
input representability, backend effects, or real authentication. Do not
activate inactive principles or modify mock-ups based on this report.
