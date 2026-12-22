# HTML extraction and review — v0.21

This adapter accepts HTML directly. No product-specific rules, training data,
expected findings, or manually authored observation packet are needed for the
markup checks. Principia remains the inference engine.

## Run

From this repository (after installing `requirements.txt`):

```sh
python -m frontreviewer.html_review mockup.html --out review.json
```

Optional local Chromium/Playwright capture (install the optional Playwright
package and a compatible Chromium browser separately):

```sh
python -m frontreviewer.html_review mockup.html --browser --out snapshot-review.json
python -m frontreviewer.html_review mockup.html --browser --execute-scripts --interactive --out runtime-review.json
```

Use `--browser-executable PATH` for an installed Chromium executable;
`--viewport 1280x800` chooses one viewport, not a full responsive test suite.
Only run the second command on **trusted** HTML. Requests are blocked,
service workers disabled, and browser contexts isolated; this is not an
untrusted-code security sandbox. Browser capture is optional; failure yields
an explicit unavailable status, not a simulated observation. External assets
and server-backed flows are not available in this offline capture.

`--capture-out capture.json` optionally saves the captured DOM and measurements
locally. Review it again using `--capture capture.json`. Source and DOM digests
and subject selectors must agree. An imported capture is not authenticated.
Both reports and captures may contain private interface content; keep them
local/private. No files are uploaded by this command.

## Evidence hierarchy

| Layer | Extracted evidence | Does not establish |
|---|---|---|
| Source markup | Element identity, ID references, name candidates, regions, form ownership, constraints, declared states, selected-row and overlay contexts | CSS visibility, accessible name, event behavior |
| Authored model | Explicit schema-v1 operation/field/context declarations and derived obligations | Implementation correctness |
| Authored markers | Exact data-action/data-field matches to model identifiers and ranked context candidates | Missing action, workflow identity, side effects |
| Rendered snapshot | DOM identity, geometry, computed display/visibility, tab index, clipping ancestors | State transition, complete accessibility or usability |
| Interactive browser sample | Explicit selectable-row pointer samples, keyboard selection on focusable rows, linked dialog open/Escape/focus sequence | All possible hit targets, tab order, asynchronous effects, all workflows |

A draft/save/discard business contract cannot be inferred from button text alone.
Script HTML-like tokens are lexical hints, not rendered controls.
A hidden form is inventoried, not automatically treated as an active editor.
Incomplete source references in a script-driven document are source diagnostics,
not runtime findings. A candidate name from text or explicit attributes is
not a computed accessible name. A markup structure issue is conservative and
may require browser verification for malformed HTML, templates, CSS, or
custom controls.

A selectable row must declare aria-selected and occur in a table/grid;
plain rows are not assumed selectable. The row tests sample one eligible
point per visible noninteractive cell in a fresh page, with a bounded wait
for selection. At least two successful points are required for a positive
sample, and unsampled points are not certified. Keyboard probes require an
explicitly focusable row. Dialog probing requires explicit aria-haspopup=dialog
and a unique aria-controls target. Missing prerequisites remain unobserved.
No arbitrary save/delete action is performed.

Use `--screened SCREEN.json` to preview inactive report-derived rules bound to
the existing active roster. This does not activate them.

## Report interpretation

- `source_inventory` and `rendered_inventory` are separate.
- `selected_audit` has inferred expectations, observed values, proof traces and
  links to actual probes. A local HTML rule pack checks identity integrity,
  ID-reference resolution and source name-candidate presence.
- `probe_plan` lists missing observations with selectors; `intent_demands`
  lists missing task meaning. `declared_model_plan` is authored intent only.
- `model_marker_links` lists exact marker links and context candidates;
  unlinked identifiers are not defects.
- `release_gate` is always INCOMPLETE_COVERAGE in this version, even if every
  available structural check passes. Exit 1 is a blocking observed markup
  or selected audit mismatch (dynamic source-only diagnostics excluded);
  exit 2 means incomplete coverage.
- No automatic source repair or model training.

## Tests and boundaries

`python -m unittest discover -s tests -q`

Synthetic test snapshots test the adapter contract, digest validation,
scope and abstention logic; they are not real-browser results. The local
Playwright implementation requires a real installed browser to validate its
interaction paths. A real-browser integration test is the next gate.
