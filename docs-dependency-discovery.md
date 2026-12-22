# Static dependency discovery (v0.30)

## Module boundaries

FrontReviewer owns HTML and JavaScript extraction and UI-specific
interpretation. Principia remains the general-purpose inference/proof engine.
There is no new Principia dependency or schema change.

```
FrontReviewer
  HTML source -> html_extractor -> declared inventory
          |
          +-> dependency_discovery -> optional Node / Acorn (parse only)
                  -> lexical index -> bounded may-dependency summaries
                  -> source-bound conditional graph
  declared inventory -> consequence_reasoning (declared graph)
  conditional graph -> consequence_reasoning (separate static lane)
                              | typed relation rules and proof
Principia --------------------+
  FrontReviewer -> specification_completion -> generation handoff
```

This adapter does not evaluate, execute, import or fetch target page scripts.
The only Node code run is the local trusted parser wrapper. Install Acorn
for source checkouts: `npm install --prefix frontreviewer/js`.
Node and Acorn are optional; absence is reported, not interpreted as no issue.
An explicit `node_internal` mode permits experimental use of a Node-bundled
Acorn internal path where available. It is unstable and not the default.

```sh
python -m frontreviewer.dependency_discovery mock.html --out deps.json
python -m frontreviewer.html_review mock.html --out review.json
python -m frontreviewer.dependency_discovery mock.html --out focus.json --focus selection
```

The CLI exits 2 to indicate incomplete runtime verification, not a pass.
The HTML review API accepts `dependency_parser` and exact symbol-name
`dependency_focus`; the explicit parser-off mode preserves status.

## Rules, evidence and abstention

* Assignment right-side dependencies generate data-flow candidates.
* Direct assignment to selected DOM fields with a literal ID generates
  projection candidates. Simple local aliases and one-argument direct
  getElementById wrappers are supported.
* A simple negative boolean early return or positive boolean branch,
  followed by a known state-writing call, generates a possible prerequisite.
* Direct known calls substitute symbolic parameters into bounded may-read and
  may-return summaries. Independent inline scripts are not pooled.
* Each candidate stores a source declaration where available, exact sink
  and RHS or predicate spans, enclosing function identity, and direct-call
  witnesses where available. The report checksum binds the HTML hash.
* Each graph edge is conditional: a syntactic flow might be an intentional
  snapshot, a shared-object field, or a preview. Verify scope, timing,
  prerequisites and existing handlers before proposing changes.
* Source candidates do not declare a missing capability. Consequence
  reasoning derives provisional checks and handoff obligations, not an
  automatic patch. Do not duplicate implemented behavior or invent a
  scheduler, backend, permission or domain contract.
* Bounds: 24 eligible scripts, 500k UTF-16 units/script, 1.5M total source
  codepoints, 100k AST nodes/script, 1500 candidates/script, 160 graph
  edges, 256 graph nodes and 64 root scenarios. Focus and omissions are
  reported as incomplete scope. Iteration and source budgets are explicit.
* No full flow-sensitive control-flow graph, callback reachability,
  object-field or closure alias analysis, cross-script or external modules,
  event-attribute analysis, runtime DOM verification or mutation scheduling.
  Member mutators are unresolved evidence. A fixed point means only bounded
  summary/impact convergence; it never certifies completeness.

The tests use synthetic source, including deliberate shadowing, dynamic IDs,
state guard, unreadable scripts, no execution, and exact-source provenance.
Private application evidence is not included in the public engine repository.
