# v0.41 — Browser execution qualification

## Separation

FrontReviewer owns the frozen task plan, independent scenario oracles,
source binding, observation interpretation, comparison, and repair decision.
Playwright owns Chromium launch and bounded DOM interaction. Chromium
actually renders HTML/CSS and executes local mock JavaScript. GitHub Actions
provides a reproducible public CI agent; it does not generate a product
or evaluate private prototypes. No external model or product API is called.

Only explicit, reviewed standalone mock HTML may execute. The existing
local offline browser context blocks network routes, uses fresh contexts,
and disables downloads/service workers. It is **not** a general-purpose
sandbox for hostile web content. Avoid using a browser profile with secrets;
use a trusted local mock and a dedicated environment. Never commit private
HTML, expected values, mapping packets, screenshots or review logs to a
public repository. The CI fixture is synthetic and contains no project data.
No private input is downloaded by the public workflow.

## Install

From the repository directory in a Python 3.12 environment:

```bash
python -m pip install -r requirements.txt -r requirements-browser.txt
python -m playwright install chromium
```

On a compatible Linux CI agent install OS dependencies as well:

```bash
python -m playwright install --with-deps chromium
```

This installs the browser version that matches the pinned Playwright
version. If a trusted local Chromium executable is already available,
supply `--browser-executable /path/to/chromium` explicitly; the managed
browser is the recommended default. The CLI does not download a browser
on its own or use the user's authenticated browser profile.

## Strict public regression

```bash
python -m unittest discover -s tests -q
# Run from repo root with PYTHONPATH=. (PowerShell: $env:PYTHONPATH=".")
python integration_tests/browser_regression.py --out-dir build/browser-ci
```

The independent public fixture covers the legacy fixed workflow and
v0.40 role-based relational workflows: selection/detail synchronization,
numeric difference and isolated local preview state with restoration.
The expected negative controls deliberately contain a stale view and later
an arithmetic regression. A successful test requires actual observed
failures for the negative controls and an accepted correct repair; it
cannot pass by skipping workflows. It separately requires three actual
native required/min/max validity-vector observations and rechecks the
exact accepted good mock. The runner emits public-only source/receipt
evidence and returns nonzero on missing Chromium or any blocking
assertion. GitHub Actions runs both deterministic and real-browser jobs
on main push/PR and manual dispatch. Artifacts contain these fictional
public test fixtures only. Repository administrators can set the two
jobs as required branch checks; this workflow alone does not set repository
branch protection or authorize a release.

## Private replay without rewriting original evidence

Use an existing accepted session produced by v0.40 (or the frozen initial
session), the **same exact** accepted HTML and independent source mapping.
The source must match the explicit SHA-256. A recheck keeps the original
plan, fixed/role suites, goal hypotheses and established role selectors;
it creates a *new* session with browser capture enabled. The original
session file remains untouched. Previously observed non-browser/provider
checks are listed when not reestablished and are not silently promoted.
Python callers can supply independent observation/design providers again.

```bash
python -m frontreviewer.browser_cli doctor --out build/doctor.json
python -m frontreviewer.browser_cli recheck \
  --session accepted-session.json --html accepted.html \
  --role-mapping mapping.json --trusted-source-sha256 EXACT_SHA256 \
  --out-dir build/recheck
```

If the session has no role suite, omit role mapping. The doctor actually
launches Chromium and checks an authored JavaScript DOM mutation. A
successful package import or installed executable path is not enough.
The recheck saves fresh session, raw browser scope, qualification report
and a next repair request if actual actionable findings remain. Feed the
request and fresh session to the existing refinement host; new candidates
need separately reviewed source digest and independently bound roles.

An optional local batch manifest allows several mocks to be rechecked in
one command. Each case has relative source/session/role-mapping paths
(null mapping only for fixed suites) and the exact reviewed HTML SHA-256.
All referenced files must stay within the manifest directory, and all
source hashes are validated before any candidate executes. The output
directory must be new or empty. Review the local manifest, sessions and
HTML before explicitly trusting them.

```json
{"schema":"frontreviewer.browser-batch/1","cases":[
 {"id":"sample","session":"sample/session.json","html":"sample/accepted.html",
  "role_mapping":"sample/mapping.json","sha256":"EXACT_SHA256"}
]}
```

```bash
python -m frontreviewer.browser_cli batch --manifest manifest.json \
  --trust-manifest --out-dir build/private-recheck
```

The local CLI does not make network requests to upload files. Browser-scope
report, raw trial and full fresh session may contain sensitive local mock
data; handle as private files. The batch summary contains counts only.

## Browser gate and process exit codes

- **0 BROWSER_SCOPE_PASS**: actual exact-source script-enabled Chromium
  capture with viewport and browser provenance, at least one declared
  runtime scenario, every declared workflow passed with complete executed
  browser receipt, no other declared case unresolved or observed failure.
- **2 BROWSER_SCOPE_FAILED**: an observed failure in the tested scope.
- **3 BROWSER_SCOPE_PENDING / NO_DECLARED_RUNTIME_WORKFLOWS**: missing
  browser/receipt or unresolved cases; never a pass. Doctor unavailable
  also returns 3.
- **4 INVALID_BROWSER_QUALIFICATION**: invalid input, changed digest,
  unsafe path or failed recheck. Check the local input before retrying.

The public integration runner uses 0 for full success and 1 for any
blocking failure (including unavailable browser). Unit tests can use
synthetic diagnostic packets explicitly as test doubles, but their pass
does not count as an actual browser observation. The gate is deliberately
narrow: no global visual/accessibility completeness, production backend
truth, user satisfaction or release readiness is implied. Product release
gate remains incomplete pending separate verification.
