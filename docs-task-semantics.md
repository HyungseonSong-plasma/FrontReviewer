# Task Semantic Engine (v0.34)

## Module boundary

FrontReviewer owns the task-frame vocabulary, source interpretation adapter,
participant and scope checks, prompt integration, and the mapping from task
frames to structural facets. Principia owns symbolic rule evaluation and
proofs. GPT/host supplies semantic interpretation for unsupported natural
language and later generates the UI. No task-specific training examples,
model weights or external services are required by the deterministic parser.

This release is the structural input layer for a future Functional Closure
Engine, not the closure engine itself. Structural facets are not inferred
feature requirements or authoritative domain contracts.

## Semantic representation

A task frame is a small hyperedge: an operator with named participant roles,
not a match against a product category. For example:

    Compare planned demand with observed supply

creates a compare frame with separate left and right role mentions.
"Run each specimen" exposes explicit per-item quantification; "Run specimens"
does not establish the number of tasks or their scheduling mode. A temporal
predicate preserves its literal event predicate (e.g. "reaches") without
deciding equality, threshold direction, first/last match, time bounds or
data coverage. A management goal does not imply mutation permissions or CRUD.

Frames include unique id, owning scope, clause span, predicate span, role
spans, polarity, and modality. An optional explicitly mentioned actor can
also be attached. Unresolved referential mentions (e.g. "its readings") are
not identity joins. A conditional link connects two completely parsed
clauses only if both occur in an explicit conditional relation; an ordering
relation is not implicitly a dataflow edge. Independent scopes are never
joined on matching labels alone. Principia proofs establish structural
facets for positive fully specified frames and supported links.

## Usage

    from frontreviewer.task_semantics import (
        extract_task_semantics, make_task_semantic_task
    )
    report = extract_task_semantics("Compare planned load with observed load")

For complex requests the host calls make_task_semantic_task with the original
brief, interprets its bounded signature, and supplies the exact-source mapping:

    report = extract_task_semantics(brief, mapping=mapping)

The mapping must include source_sha256, frames and links. Each span contains
start (inclusive), end (exclusive), and quote matching the source exactly.
Predicate, roles and frame link endpoints are validated; missing roles,
unknown modality and prohibitions cannot produce positive structural facets.
A host mapping replaces the grammar interpretation, including an empty
mapping that intentionally abstains. Provenance is not semantic truth;
a digest is an integrity check, not authentication.

The grammar handles a limited set of English and Korean operator/argument
forms and explicit conditionals. It does not handle arbitrary paraphrases,
coreference, embedded negation, discourse, mixed language or domain context
reliably. Complex, quoted and ambiguous constructions can abstain. Source
units with some frame are not a claim of complete semantic coverage; units
without frames and budget omissions are retained. A product name alone is
not enough to establish its function. The host can resolve against trusted
project context instead of forcing a guess.

## Integration

- complete_specification(brief, task_semantic_mapping=...) derives the
  task_semantics report and exposes it to generation_handoff and
  build_specification_prompt. The prior unknown_goal field still refers to
  the legacy task-archetype catalog; business_goal_status is separate.
- python -m frontreviewer.specification_completion --brief brief.txt
  --out report.json accepts an optional --task-semantics mapping.json.
- review_html(html, original_brief=..., task_semantic_mapping=...) and
  the HTML-review CLI --brief / --task-semantics preserve original intent
  separately from generated markup. The original-brief consequence lane
  supplies provisional design hypotheses; only the HTML-source consequence
  lane is used to establish HTML verification obligations.
- Directly recognized prohibitions suppress lexical archetype matches fully
  contained within the prohibited frame. This is not a full logic of
  negation; preserve all original user requirements.

## Next stage

The next layer should derive function candidates from frame/link facets,
compose them recursively within scope, carry applicability conditions and
derive independent acceptance obligations. Do not treat lexical recognition,
frame extraction or a proof over interpreted facts as validated intent,
a complete specification, or observed implementation correctness.
