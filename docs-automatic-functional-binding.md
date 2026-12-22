# Automatic Functional Probe Binding (v0.32)

## Architecture and ownership

FrontReviewer owns event/markup extraction, UI-specific binding and browser
observations. Principia remains the general rule/proof library used by
Consequence Reasoning. No Principia changes.

```
FrontReviewer
  dependency_discovery + event_route_discovery
      -> source-anchored candidate event routes, templates, state graph
  consequence_reasoning <-> Principia
      -> functional_gap_verification (scenario and observation roles)
  automatic_functional_binding
      -> concrete source/snapshot selector candidates
      -> independent oracle and safe stimulus gate
      -> sealed contract + ordered probe binding, OR abstention
  functional_probe_runner (explicit opt-in, trusted local offline UI)
      -> raw observations
  functional_gap_verification -> specification_completion
```

## Principles, not learned cases

1. **Identity before semantics.** Use exact lexical JS bindings, registered
   event callback, guarded target ID/data marker, and bounded may-call/write
   evidence. Do not select based on matching label/name alone. Direct named
   listeners, event.target aliases and simple outer delegated guards, plus
   single-parameter direct switch dispatch with terminal branches, are supported.
   May-write/operation closure is not proof of field-level mutation or reachability.
2. **Concrete surfaces.** A string/template markup candidate may have holes
   and may never be rendered. Do not treat it as a concrete element. Match
   candidates to actual markup with unique literal IDs or bounded exact
   data markers. Recheck uniqueness and visible observations in browser.
   No cross-snapshot join; closed dialogs and background controls behind an
   open dialog do not produce same-context pairs. Open dialog handling is
   deliberately conservative, including modeless dialogs.
3. **Independent oracle.** Do not use current implementation output as its
   own expected value. Only an explicit identity projection declaration
   currently auto-compiles: `<output id="view" for="amount"
   data-projection="identity">`, unique native source and target IDs,
   a corresponding exact source/target consequence scenario, no unresolved
   domain contract, and finite independently authored reversible stimulus.
   This optional marker is a mock-specific contract, not a web standard.
   Native output `for` alone does not specify the transformation.
   No marker or unknown expected transformation => candidate only.
4. **Reversible stimulus.** For automatic identity checks, supported source
   values are explicitly bounded integer number inputs with valid authored
   baseline and step, or non-multiple selects with one explicit selected
   enabled option and another enabled explicit value. No arbitrary domain,
   file, text, password, range-slider or destructive action is auto-run.
   The test observes both initial surfaces, changes the input (and blurs a
   number input to commit change-event handlers), observes the input mutation,
   observes separate output and input state, restores the input and rechecks
   both initial values. The mock input itself is authoritative
   only for this narrow projection contract, not committed/backend state.
5. **No false verification.** Automatic binding is not automatic execution.
   Execution is explicit and trusted. The runner stops at failed baseline or
   trigger, withholds invisible required observations and retains unobserved
   roles as such. Simulation never yields a confirmed UI repair.
   Identity test expectations originate from markup, so a defined but
   unwired function can still be tested against its declared contract.
   A restored initial output is a bounded recovery check, not proof of
   all possible input changes.

## API

```python
from frontreviewer.html_review import review_html
from frontreviewer.automatic_functional_binding import snapshot, run_automatic_bindings
# Optional: one distinct simulated/actual markup snapshot with explicit origin.
s = snapshot(html, dom, name="setup", origin="SIMULATED_EVENT")
r = review_html(html, functional_binding_snapshots=[s])
report = r["automatic_functional_binding"]
# Explicit execution only for independently recompiled automatic contracts.
packet = run_automatic_bindings(
    html, r["functional_verification_plan"], r["dependency_discovery"],
    report, trusted_html=True
)
verified = review_html(html, functional_contracts=packet["contracts"],
                       functional_trials=packet["trials"])
```

Retain the same dependency parser and focus options across calls. CLI
`python -m frontreviewer.html_review ... --binding-snapshots snapshots.json`
accepts a list of sealed source-bound snapshots from the helper. The report
stores each DOM digest and provenance. Host-imported receipts are not
authenticated. Scope pairing is markup-level, not actual interactivity.

Case classifications: AUTO_BOUND, CANDIDATE_PAIR_REQUIRES_ORACLE,
ACTION_CANDIDATES_ONLY, TARGET_ONLY, TEMPLATE_ONLY, NO_BINDING, and
DOMAIN_UNDETERMINED. Even an exact selector candidate needs live
reachability and expectation validation. Operation candidates are not
upstream stimuli. The generation handoff includes counts and case IDs, not
an authorization to auto-patch.

Bounds: 256 event routes and 384 template candidates per parsed script,
8 additional snapshots, 24 concrete variants and 12 template candidates
per case, selector max four exact marker values, max 24 authorized auto
trials per call. Omitted candidate occurrences are recorded; coverage is
not certified. Unknown event dispatch, alias mutation, complex closures,
CSS visibility, external scripts and scheduler/authorization semantics
are not resolved by this release. Optional Acorn parser, Playwright and
installed Chromium required for their respective steps.
