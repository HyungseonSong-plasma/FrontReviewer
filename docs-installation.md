# FrontReviewer 1.0 stable API release

## Installation

Python 3.10+; no LLM API, browser, or Node installation is required for
core principle inference and source review. FrontReviewer uses **Principia**
as a separate dependency rather than embedding it. The package metadata uses
the exact tested version `principia-core==1.0.0`. Until that dependency
and FrontReviewer are published to a package index, use the pinned Git source
and the local package or CI artifacts:

```sh
python -m pip install "principia-core @ git+https://github.com/HyungseonSong-plasma/Principia.git@1965838574c30f5c4198bbaa2382a94eb0cae7c8"
git clone https://github.com/HyungseonSong-plasma/FrontReviewer.git
cd FrontReviewer
python -m pip install .
frontreviewer --version
```

For a wheel, substitute `python -m pip install path/to/frontreviewer-1.0.0-py3-none-any.whl`
after installing Principia. The same package can be built from the sdist.
Use a Python virtual environment per project. On Windows, `py -3.12 -m venv .venv`;
on Linux/macOS, `python3 -m venv .venv`, then activate according to your shell.

Optional actual browser execution:

```sh
python -m pip install ".[browser]"
python -m playwright install chromium
frontreviewer browser doctor --out doctor.json
```

On Linux, use `python -m playwright install --with-deps chromium` if required.
A trusted installed Chromium executable may be specified using the documented
browser commands. A missing or failed browser is not a pass. Node.js is
optional for JavaScript parity/state tests. Static JS dependency discovery
needs Acorn (available via Node module resolution) or the explicitly selected
`--parser-mode node_internal` fallback supported by compatible versions of Node.
Install Acorn with your own Node package manager and expose its module path
(e.g. NODE_PATH pointing to your local node_modules). Missing parser coverage
remains unknown; it does not certify behavior.

## CLI and Python API

```sh
frontreviewer specify --brief brief.txt --out specification.json
frontreviewer review draft.html --brief brief.txt --out review.json
frontreviewer refine start --brief-file brief.txt --out session.json --request request.json
frontreviewer refine --help
frontreviewer browser --help
frontreviewer browser doctor --out doctor.json
frontreviewer contract --help
frontreviewer dependencies --help
frontreviewer parity --help
```

Source-only review may legitimately exit 1 (blocked) or 2 (limited scope); it
does not assert product readiness. Browser CLI exit codes: 0 pass (exact
browser scope only), 2 observed failure, 3 unobserved, 4 invalid/execution error.
See [browser qualification](docs-browser-qualification.md).

The host LLM reads generation/repair requests, generates HTML, and submits
it with exact request hashes and explicit authorization for runtime execution.
FrontReviewer does not independently call an LLM API or implement a backend.
Do not execute untrusted HTML. Private reports, manifests and generated UI
sources stay outside the public source repository and public CI artifacts.

```python
from frontreviewer.specification_completion import complete_specification, generation_handoff
from frontreviewer.html_review import review_html

plan = complete_specification("Build a page to approve or reject expense claims.")
handoff = generation_handoff(plan)
# Send handoff to the host LLM to generate HTML.
report = review_html("<main><h1>Expense review</h1></main>",
                     original_brief="Build a page to approve or reject expense claims.")
```

## Release validation

```sh
python -m pip install build twine
python -m build
python -m twine check --strict dist/*
```

Package CI checks wheel and sdist contents, rebuilds and installs each in
an isolated environment outside the checkout and runs command, static
review, JavaScript parity and trusted state runner tests. It uses the exact
pinned Principia source, not an unverified index version. The dedicated
browser regression workflow independently executes actual Chromium positive,
negative, repair-regression and replay controls. Both workflows must succeed for the exact release commit. The artifact is a public synthetic package only.

The stable release requires real browser qualification of the frozen independent fictional pilot workflows, without unexplained failures or unknown outcomes. Private receipt storage is maintained separately; public code and artifacts do not include private sources.
No private content may be transferred to public CI. Packages are not pushed
to PyPI automatically. PyPI requires index availability of the matching
Principia dependency, a confirmed project name and owner-controlled publishing
authorization. The public GitHub source and validated artifacts are available
independently of PyPI.

See [release publishing instructions](docs-release.md) for the manual GitHub/TestPyPI/PyPI workflow.
