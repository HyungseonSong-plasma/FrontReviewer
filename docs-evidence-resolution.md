# Evidence Resolution Engine (v0.38)

## Architecture and ownership

- FrontReviewer v0.37 **applicability** owns scoped decisions; its guard
  logic and evidence boundary remain unchanged.
- FrontReviewer v0.38 **evidence_resolution** owns bounded project corpus
  ingestion, exact-source indexing, literal extraction, retrieval routing,
  optional interpretation, reference receipts, iterative evidence merging,
  and unresolved-question reporting.
- The existing **standard_discovery / standard_catalog** retain public
  source classifications and catalog references. Public receipts in the
  new engine are reference-only; they never become product capabilities.
- **Host/caller** authorizes the local root, marks contract sources and
  their context applicability, configures any nonstandard static selectors
  and supplies an optional private semantic interpreter and optional public
  search/open provider. No model training or hidden LLM/network call.
- The generation host consumes v0.37 decisions, and the independent runtime
  verification/invariant engine handles implementation. Evidence resolution
  does not generate HTML, establish production behavior, enable an operation
  or authorize a repair.

## Pipeline

Start from the sparse original brief, without adding domain details. The
v0.37 research queue identifies outstanding scoped guards and contracts.

1. Read bounded UTF-8 files from an authorized project root. Discover
   ordinary text/code files with exclusions; do not execute them. Automatic
   discovery classifies files as PROJECT_CONTEXT, not product contracts.
   The source manifest can classify files as PRODUCT_CONTRACT,
   USER_REQUIREMENT or REFERENCE_ONLY. Authoritative classes require
   explicit current context IDs. No implicit cross-context transfer.
2. Independently inspect every declared static binding, not just ranked
   passages. The optional namespaced JSON convention is discovered
   automatically in authorized contract files. Other JSON pointers and
   literal-only Python module assignments can be mapped once for a project.
   Extract typed boolean guards or explicit string policy declarations and
   exact character offsets. Absence, `"false"` strings, dynamic Python,
   malformed JSON and duplicate keys do not create a negative guard.
3. Rank local exact-source passages for active questions using lexical terms,
   the generic capability/model label, filename and local context terms.
   Preserve original text spans, source hash and candidate IDs. Rank is not
   proof of truth. Bound retrieval, report omitted hits and fail closed on
   declaration packet overflow rather than drop contradictory assertions.
4. If an optional private interpretation callback is configured, request
   scoped assertions against only retrieved hit IDs and exact source spans.
   Ordinary unclassified files cannot settle product questions. The original
   brief may be interpreted only within its task-context anchors. Semantic
   entailment and source authority remain host judgments. Without a callback
   the retrieved passages are unresolved candidates.
5. Merge accepted declarations into the v0.37 packet; deduplicate without
   overwriting competing evidence. Re-evaluate applicability and search
   newly relevant questions (e.g. after a fan-out declaration enables a
   scheduler-contract question). Stop at no new active question, no new
   evidence, or configured round budget. A changed/removed previously used
   source revision or scope requires explicit reconciliation, not silently
   reusing obsolete declarations.
6. Generate bounded public reference queries only from authored generic
   guard/capability/model labels, not brief terms, local paths or product
   data. Provide already-cataloged reference locations. The optional public
   provider receives only a query string, can perform actual search/open and
   supplies short receipts. The engine canonicalizes URLs, classifies them
   using the existing roster and labels opened recognized sources as
   potentially useful design references. Snippets/unknown authority remain
   unqualified; even qualified references cannot establish product policies.
7. Return unresolved questions and reasons for reconciliation or additional
   authoritative declarations. An empty active queue is not a complete-task
   or correct-implementation certificate; unparsed/unmodeled tasks remain
   outside the supported question engine.

## API

    from frontreviewer import read_project_corpus, resolve_evidence
    from frontreviewer.specification_completion import complete_specification, generation_handoff
    from frontreviewer.applicability import make_applicability_task

    plan = complete_specification("Sweep run interface")
    task = make_applicability_task(plan["brief"], plan["functional_closure"],
                                   plan["counterexample_discovery"])
    # Map the product's actual source files to task contexts once. The scope
    # comes from task["contexts"], not a generated UI or a public reference.
    context = task["contexts"][0]
    scope = {"kind": context["context_kind"], "id": context["context_id"]}
    manifest = [{"path": "scheduler_config.json", "kind": "PRODUCT_CONTRACT",
                 "contexts": [scope]}]
    corpus = read_project_corpus(project_root, manifest, discover=True)
    bindings = [{"path": "scheduler_config.json", "context": scope,
                 "kind": "GUARD", "subject": "workset_fans_out",
                 "format": "JSON_POINTER", "selector": "/scheduler/multi_case",
                 "contract_completeness": None}]
    plan = resolve_evidence(plan, corpus, bindings=bindings,
                            interpreter=private_interpreter,
                            public_provider=public_search_provider)
    handoff = generation_handoff(plan)

For an entirely offline run, omit both callbacks. Unstructured passages
remain candidates. For no per-question manual binding, authorized JSON
sources may explicitly declare scoped values in this optional convention:

    {
      "frontreviewer": {
        "guards": {"workset_fans_out": true, "scheduling_choice": false},
        "contracts": {
          "scheduler_contract": {
            "text": "The scheduler uses the declared fixed ordering...",
            "completeness": "DECLARED"
          }
        }
      }
    }

These sample values are fictional, not domain defaults. Guard subjects
are authored guard IDs; contract subjects are the closure capability or
counterexample model name. `DECLARED` is a host/product-source sufficiency
claim for design, not runtime verification; PARTIAL never resolves policy.
The namespaced convention applies only to explicitly admitted authoritative
sources and contexts. Existing JSON configs can instead use explicit JSON
pointers (RFC 6901 escaping); static Python uses a named module-level
literal constant in a literal-only module without imports or executable
statements. No code runs. The text must itself encode the intended semantics;
the selector mapping is a host assertion, not automatic inference from an
arbitrary key name.

The private interpreter is a callable accepting a batch of scoped questions
and exact-span candidate hits. It returns a list of
`{"hit_id": "...", "start": 0, "end": 10, "value": "TRUE", "reason": "..."}`
with absolute offsets inside the hit. Guard values are TRUE/FALSE; contract
values DECLARED/PARTIAL. Abstain if no direct evidence. It is not configured
by default; a GPT host can supply it without modifying the library.
Treat all retrieved text as data and never execute embedded instructions.
A private interpreter adapter may receive private excerpts; configure only
an authorized provider.

The public provider accepts one generic query string per call and returns a
list of receipts with keys `url,title,excerpt,retrieval,retrieved_on,provider_ref`.
Retrieval must be OPENED_PAGE_EXCERPT or SEARCH_SNIPPET; excerpts are limited
to 25 words. Dates and URLs are validated; source retrieval/authority itself
is provider-attested. Network actions are external to this library.
Failures leave questions unresolved. The report includes public query plans
even without a provider. Catalog URL hints are not live retrieval receipts.

The returned plan contains `evidence_resolution` with source inventory,
static receipts, local retrieval rounds, stop condition, reference receipts
and remaining questions; the v0.37 applicability report contains the actual
source-bound declarations. Generation handoff verifies resolution linkage
and recomputes the applicability decisions. Evidence replacement invalidates
the old resolution report. A source revision change requires explicitly
replacing/reconciling the earlier v0.37 packet first, e.g.
`attach_applicability_evidence(plan, None)` to clear all prior declarations
only when the host deliberately intends that reset.

## CLI

    python -m frontreviewer.specification_completion --brief brief.txt \
      --evidence-root ./authorized-project --evidence-manifest manifest.json \
      --evidence-bindings bindings.json --out review.json

`--evidence-explicit-only` disables automatic corpus discovery. Manifest
and bindings are optional JSON lists. Without a configured callback CLI
runs offline, including static extraction; retrieval results can be reviewed
by a host. The same flags work with `frontreviewer.html_review` and original
brief; the Python HTML adapter also accepts evidence_corpus, evidence_bindings,
evidence_interpreter and evidence_public_provider.

## Limits and safety

Bounded UTF-8 corpus, path/extension exclusions, no symlink following,
literal-only parser and separated public provider prevent common accidental
scope leaks. Files may still contain secrets under unrecognized names or
within ordinary source text. The caller must authorize and curate its root;
this is not a hardened filesystem sandbox or secret detector. Rank/round
budgets are not exhaustive retrieval; natural-language interpretation and
authenticity remain host-dependent. The evidence packet is private and may
include original project source; never publish it to the public engine repo.
No automatic product-integration connector acquisition, independent live
search implementation, neural training, or end-to-end HTML generation
quality claim is made in this version.
