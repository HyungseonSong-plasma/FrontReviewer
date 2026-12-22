# Source-qualified specification completion (v0.27)

A short request is a goal, not a complete specification. The completion
engine fills the reversible, transferable portion of missing design
requirements and records the domain-dependent portion as an unresolved
contract. It does not train on prior user feedback.

## Module boundaries

- `standard_catalog.py` (FrontReviewer) is a dated, reviewed source
  registry plus narrow, source-qualified design rules. A formal standard,
  implementation guideline, reference practice and platform reference
  retain distinct authority classes.
- `specification_completion.py` (FrontReviewer) interprets task scopes,
  calls Principia for derivation and proof, assigns dispositions, produces
  a structured draft/conditional/blocker handoff and targeted evidence
  requests.
- `html_extractor.py` and `functional_completion.py` (FrontReviewer)
  supply existing declared workflow evidence and observed source markup.
  They do not infer a backend from a control.
- Principia owns generic inference. No domain-specific changes there.
- The generation host retains the user's brief and consumes the combined
  prompt, produces the artifact and tests the acceptance criteria.

## Dispositions

| Disposition | What the generation host can do |
| --- | --- |
| STANDARD_BASELINE | Apply the applicable named criteria. No full conformance claim. |
| PRACTICE_DEFAULT | Adopt a reversible design default unless the brief or context contradicts it. |
| CONDITIONAL_OPTION | Explore an appropriate mock concept; do not activate consequential operations unless the dependency is established. Omit irrelevant concepts. |
| DOMAIN_UNDETERMINED | Preserve known requirements, leave missing domain values unspecified and gate only the affected action. Continue independent UI work. |

An external platform reference transfers the abstract design concept,
not the platform's API, numeric limits, state names, parallel capabilities
or permission model. For example, work count and parallelism are distinct
in documented batch schedulers, but those documents cannot establish the
capabilities of an unrelated simulation solver.

## Minimal brief, not a fully enumerated feature list

`python -m frontreviewer.specification_completion --brief brief.txt --out plan.json`

An optional `--html app.html` provides existing project evidence.
`--scopes scopes.json` accepts exact-span task-archetype hypotheses
from a semantic host. Use `make_specification_task(brief)` to prepare
its bounded vocabulary and schema. Semantic scope assignments remain
unverified interpretations; source spans prove provenance, not truth.
With no mapping, the local implementation uses narrow Korean/English
archetype hints. Fully unspecified goals remain unresolved rather than
inventing an app. The engine also works with HTML alone.

The API `complete_specification` returns a plan with source URLs, authority
classes, criteria, original brief, evidence, proof, decision class,
dependency and acceptance test. `generation_handoff` separates draft
requirements from conditional concepts and domain blockers.
`build_specification_prompt` creates a standalone generation input.
`preventive.prepare_generation` now includes this plan in the actual
combined generation prompt, in addition to the existing principle plan.
`review_html` adds an independent specification lane without altering
previous UI diagnostics or the quality score.

The research queue identifies what evidence is needed, preferring existing
product contracts and official documentation. Public search must not
disclose confidential briefs. The initial registry contains eight
reviewed primary sources. It is intentionally curated, not live-crawling;
new sources and rule families require applicability review and catalog
versioning. A plan digest is a reproducibility checksum, not a signature
or authentication of semantic claims. No external domain decision is
auto-certified. Release status remains INCOMPLETE_VERIFICATION.

## Verification

Tests use sparse requests in multiple families, unstructured ambiguity,
explicit read-only intent, source-bound semantic hypotheses, source forms
and modal declarations, standard/reference distinction, generated research
requests, and altered plan rejection. They do not benchmark GPT quality,
verify all WCAG criteria, or certify a real solver.
