# Standard Discovery Engine (v0.28)

FrontReviewer can now supplement its curated specification catalog with
**session-scoped, source-qualified discovery**. The engine is not a search
engine or a crawler, and a discovered source never automatically becomes
a permanent standard or principle.

## Architecture and ownership

- `standard_discovery.py` (FrontReviewer): privacy-scoped query planning,
  provider receipt ingestion, authority and evidence classification,
  source-bound candidate screening, conflict holding and temporary
  specification overlay.
- Host (GPT or application): interprets task scopes, supplies public topic
  abstractions, searches and opens public sources with a configured provider,
  and interprets short excerpts into original engineering proposals.
- Principia: derives the exclusive classification from typed policy facts
  and supplies a proof. It does not read source prose or infer source truth.
- `specification_completion.py` (FrontReviewer): merges the qualified
  discovery overlay into the existing specification, preserves domain
  blockers and applies it to the generation handoff.
- `preventive.py` (FrontReviewer): consumes an optional discovery report
  when constructing the combined preventive generation prompt.
- `standard_catalog.py` is unchanged. Principia and Trends are unchanged.

## Host integration

```python
from frontreviewer.standard_discovery import prepare_discovery_generation

result = prepare_discovery_generation(
    brief,
    scope_adapter,          # maps task to anchored public-topic hypotheses
    search_open_provider,   # only receives {"id": opaque_id, "query": public_query}
    interpretation_adapter,# maps opened receipts to scoped candidates
)
generation_prompt = result["generation_prompt"]["prompt"]
```

For a host already using preventive generation, pass
`discovery_report=result["report"]` to `prepare_generation`. Alternatively
pass it to `complete_specification(brief, discovery_report=...)`.

Provider requests are built from generic, host-attested topic abstractions.
An opaque request identifier and abstract search query are the only data
passed to the search/open provider. The engine does not independently
recognize every private term, so the host must not put product names,
personal identifiers, or confidential details into the public abstraction.
The original brief and evidence anchors remain in the local plan.

The provider supplies short, opened-page excerpts (or explicitly marked
search snippets) with source URLs, sections, retrieval dates and provider
references. Each page is limited to one 25-word excerpt per scope, reused
verbatim across scopes. Query/receipt/anchor checksums identify evidence;
they do not authenticate provider retrieval.

## Screening

| Condition | Disposition |
| --- | --- |
| Known normative source + direct, required clause + applicable scope | STANDARD_BASELINE (provisional) |
| Applicable recognized design/implementation guidance + recommended reversible design | PRACTICE_DEFAULT |
| Optional wording, transferred platform pattern or unresolved applicability/dependency | CONDITIONAL_OPTION |
| Consequential domain/security decision even with credible sources | DOMAIN_UNDETERMINED |
| Unknown authority, snippet-only or inadequate opened evidence | INSUFFICIENT_EVIDENCE |
| Conflicting candidate proposals | CONFLICT_UNRESOLVED |

URL classification uses exact known hosts and limited published paths.
It is an initial reviewed authority roster, not a universal registry or
authentication of all content on that host. New authorities go into a
review queue to establish source ownership, publication status/version and
relevance. Unverified authorities and snippets cannot qualify a candidate.
There is no automatic catalog activation. Repeated page receipts cannot
increase evidence support, and a proposition cannot cite another scope's
evidence. The imperative-word check is only a conservative syntax guard,
not a natural-language entailment proof. The semantic host must interpret
obligation strength and qualifiers correctly.

The overlay contains only provisionally usable decisions or explicit
domain blockers; conflicts, inadequate evidence and collisions with
existing capability IDs are held. The generation handoff keeps the
user's original brief, source IDs and verification requirements. A
standard clause applies only in its actual scope, and no rule can attest a
real product workflow, production readiness or standards conformance.

## Live pilot: previously unsupported sparse brief

Input: a short generic request for a file import interface. The local
v0.27 archetype hints do not recognize that goal. The host produced a public
topic and executed the six generated queries with a web search tool.
Primary pages from WHATWG, GOV.UK, and OWASP were opened; a File API search
snippet alone was held. Exact short source excerpts and host-authored
interpretations were passed through the Python policy. The qualified
session overlay supplied a recovery practice, optional file-type hint,
and unresolved backend upload/security contract. It did not invent file
formats, a file-size limit or actual authorization behavior. No UI was
generated or benchmarked in this pilot.

The code supports replaceable providers rather than bundling specific
credentials or assuming internet access. Provider failure is reported
per request; partial verified evidence can still be screened. Future
work includes automated authority qualification from corroborating
official publication records, additional referenced task families and
independent semantic entailment/runtime validation.
