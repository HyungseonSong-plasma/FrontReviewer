# FrontReviewer v0.23 — Declarative adapters and browser probes

## Ownership and boundaries

All modules below belong to the FrontReviewer repository, not Principia.

```text
FrontReviewer repository
  html_extractor.py       -- source / rendered inventory
  adapter_binding.py      -- candidate discovery + authored binding compiler
  scenario_planner.py     -- principle-bound procedure generation
  workflow_scenarios.py   -- resettable experiments + evidence evaluation
  web/state_adapter_runner.js -- generic local synchronous JS state adapter
  browser_capture.py      -- offline browser capture
  native_validity.py      -- native constraint trial planner and executor
  browser_workflow.py     -- explicitly bound browser click/fill driver
       |
       +--> Principia (independent package): inference, proof, audit
       +--> Node / Playwright / Chromium (external execution environments)
```

A product declaration is not a generic principle. A DOM or API binding is not
proof of its effect. Product-provided committed-state projections are not
independently authenticated.

## 1. Discover binding candidates

```sh
python -m frontreviewer.html_review mockup.html --out review.json
```

`adapter_candidates` inventories exact data-field identifiers, ambiguous
duplicates, action markers and lexical commit/discard candidates in their
own region. Explicit aria-selected rows and record-like marker attributes
are separate selection candidates. Unscoped controls are not joined to an
arbitrary editor. Authored effects, independent committed state and context
are still required; no save/delete clicks are inferred from a button label.
For a script-generated application, a real rendered DOM (or separately
labelled emulated fragment) can contain many more markers than raw HTML.

## 2. Generic JS-state binding

A product supplies a declarative mapping rather than a test-specific JavaScript
adapter. Example schematic (replace identifiers with actual authored API):

```json
{
  "schema": "frontreviewer.state-adapter/0.1",
  "script_ids": ["core", "config"],
  "factory": {"path": ["Core", "make"], "args": [{"global": "CONFIG"}]},
  "reader": "view",
  "actions": {
    "select": {"method": "select", "args": [{"step": "record"}]},
    "edit": {"method": "edit", "args": [{"step": "field"}, {"step": "value"}]},
    "commit": {"method": "save", "args": []},
    "discard": {"method": "cancel", "args": []}
  },
  "projection": {
    "selected": ["selected"],
    "records": {"path": ["rows"], "key": ["id"]},
    "draft": ["draft"],
    "permissions": {"origin": ["origin"], "edit": ["editable"], "delete": ["deletable"]},
    "edit_available": ["editAllowed"],
    "independent_edit_precondition": {"declared": true}
  }
}
```

The existing workflow declaration is separate (see
[workflow scenarios](docs-workflow-scenarios.md)). It includes exact source
SHA-256 and normative scope, field schemas and workflow capabilities.
The adapter declaration must match the actual implementation; the meaning of
a generic read path cannot be guessed from the method name.

```sh
python -m frontreviewer.adapter_binding mockup.html --binding binding.json --workflow workflow.json --trusted --out result.json
```

The compiler resolves unique inline classic script IDs and source hashes,
checks identifier paths and step argument bindings, refuses aliased read
paths for draft and committed rows, and generates a data-only compiled
adapter. The fixed Node runner loads the explicitly selected scripts in a
fresh VM, calls the declared synchronous factory/methods, independently
reads the state before and after actions, and projects it into the workflow
protocol. No expected answer is passed to the runner. Any script changes
require recompilation, and the workflow source hash must match.
Only trusted local HTML may execute; Node VM is **not a security sandbox**.
External scripts, ES modules, async methods, arbitrary expression mappings
and DOM-dependent APIs are not supported by this JS-state adapter.

For newly generated mock-ups the author can embed the same mapping and
normative declaration as one JSON script
`<script type="application/json" data-frontreviewer-adapter>` holding
`{"binding": ..., "workflow": ...}`. Omit source_sha256 from the embedded
workflow; the compiler calculates it from the exact HTML. Static review
extracts the declaration without executing it. Run explicitly:

```sh
python -m frontreviewer.adapter_binding mockup.html --trusted --out result.json
```

A malicious or mistaken author can declare inaccurate semantics or projection;
these are not independently verified. No automatic business action from
lexical DOM candidates is permitted.

## 3. Browser native validity

```sh
python -m frontreviewer.html_review mockup.html --browser --execute-scripts --interactive --native-only --out native-report.json
```

This optional Playwright path compiles the same candidates used by the planner.
For each supported visible native input/textarea, start a fresh offline
context, establish the actual constraint, fill an empty or out-of-range
value, confirm that the element, constraint and test value were retained,
and read the actual validity flag. No form submission. Hidden, disabled,
compound, rejected or replaced controls remain unobserved. Native flag
measurements are separately bound to the exact DOM hash and selector; they
do not activate a business commit rule. The default interactive browser
capture uses any remaining row/dialog interaction budget for native trials;
native-only dedicates the budget to this lane.

## 4. Browser workflow (explicitly instrumented local mock-ups)

An authored workflow declaration has scope EXECUTED_BROWSER_UI, exact source
hash, and synchronous scalar field schemas. Separate browser binding:

```json
{
  "schema": "frontreviewer.browser-workflow-binding/0.1",
  "source_sha256": "<exact HTML SHA256>",
  "state_script_id": "review-state",
  "editor_id": "editor",
  "row_attribute": "data-review-record",
  "field_attribute": "data-review-field",
  "action_attribute": "data-review-action",
  "commit": "save",
  "discard": "discard",
  "synchronous": true
}
```

Provide one independent, live-updated JSON script (type application/json)
with records as an identity-keyed map of committed values. The application
may include selected identity for a cross-check and a navigation_confirmation
boolean when actually pending; these are declared observations. The actual
selection is read from exactly one marker with aria-selected=true. Draft
values are read from real native controls in the declared editor, not from
the committed-state projection. The driver clicks explicitly bound actions
and selection surfaces, fills/checks/selects declared controls, then reads
the DOM and state again. Composite rows with nested interactive targets
abstain; no arbitrary center click is permitted. Input normalization,
missing state and navigation away from the local mock-up fail closed.
Permission workflows, async state/settle contracts and external backend
testing need separate integrations.

```sh
python -m frontreviewer.browser_workflow mockup.html --binding browser.json --workflow browser-workflow.json --trusted --out browser-result.json
```

Both browser routes require the optional Playwright package and compatible
installed Chromium. Missing binaries/browser startup produce UNAVAILABLE,
not an observed result. Unit tests with mock browser protocol objects verify
control flow but are not actual browser observations. No backend or security
certification is claimed.

## 5. Tests and review

Run `python -m unittest discover -s tests -q`. Compare actual JS-state
trial results with independent prior observations; retain input provenance,
steps, raw trace and proof. Browser protocol tests and actual Node runtime
tests are different evidence scopes. A sampled pass is not a complete release
gate. No inactive rules are activated by this release.
