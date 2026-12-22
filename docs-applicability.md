# Applicability & Decision Engine (v0.37)

## Ownership

- **FrontReviewer functional_closure / Principia** derive scoped structural
  and guarded obligations from interpreted task frames and links.
- **FrontReviewer counterexample_discovery** computes finite modeled contrasts,
  candidate distinctions, covered obligations and unresolved policy choices.
- **FrontReviewer applicability** evaluates whether those derivations apply
  to the particular product under declared evidence. It owns the generic
  proof-path analysis, evidence validation, decision routing and research queue.
  No new Principia package dependency or product-specific rule is required.
- **Host / project owner** identifies actual authoritative product contracts,
  supplies scoped interpretations with exact spans, and resolves contradictory
  or unsupported evidence. Generic industry references inform questions,
  but are not assertions about the actual product.
- **Generation host and independent functional invariant/verification
  engines** implement and verify behavior. Applicability never creates a
  runtime repair or authorizes a consequential real operation.

## Logic

For each scoped capability, compute the antichain of all minimum-by-inclusion
sufficient guard sets from the v0.35 monotone rule matrix (not just the
particular proof exported by v0.35). Each conjunction is a sufficient path;
the paths are alternatives. Distinct guard IDs are independent predicates.

A counterexample path is the conjunction of a sufficient path for each of its
same-context parent capabilities, plus the abstract model's extra premises.
This prevents dropping inherited conditions or implicitly combining independent
contexts. A fixed point with finite guard vocabulary and bounded path sets
terminates; fail closed on path budget excess rather than silently dropping
proofs. A strict structural proof has the empty guard set.

For each scoped guard, declarations may be TRUE, FALSE, UNKNOWN (no eligible
declaration), or CONFLICT (both true and false declared). Within one path:
a false premise refutes it; else a conflict needs reconciliation; else an
unknown premise keeps the path conditional; otherwise the path is supported.
Across paths: any supported path suffices; if an independent conditional
path survives, it can still become applicable; if only conflicted paths
survive, reconcile; only when all paths are refuted may this modeled
derivation be omitted. No-support/no-model is not proof that a product
needs no such function. Neither reference-only evidence nor silence
establishes false or true.

Runtime task conditions stay attached even to supported derivations.
An unresolved task condition cannot be promoted to unconditional design.

## Decisions

| Decision | Design routing |
|---|---|
| REQUIRED_DISTINCTION | Satisfy the logical distinction with the smallest equivalent design; not necessarily a separate UI control. |
| CONDITIONAL_OPTION | Do not add as required; resolve relevant open guards or another independent path. |
| NOT_APPLICABLE_TO_DERIVATION | Omit this modeled derivation only; do not delete an existing feature or override a separate explicit requirement. |
| CONFLICTING_EVIDENCE | Reconcile conflicting guard declarations before using this derivation. |
| TASK_ACTIVATION_UNRESOLVED | Preserve conditional scope; request missing activation context. |
| DOMAIN_CONTRACT_REQUIRED | Applicable design intent, but policy-dependent design remains blocked by missing or partial contract. |
| DOMAIN_CONTRACT_CONFLICT | Reconcile competing policy declarations; never select a synthetic policy. |
| DECLARED_CONTRACT_FOR_DESIGN | Use exact quoted scoped decision provisionally; actual semantics and authorization still unverified. |
| EXISTING_REQUIREMENT_STRESS | Reuse an existing obligation and refine its acceptance scenario, rather than adding a duplicate feature. |
| MODEL_UNRESOLVED | No additional sufficient design proposition established. |

An applicable counterexample conservatively retains its inherited domain
contract questions and adds any transitive contracts on the confirmed parent
proofs. Contract questions are separately declared; proving a guard does not
settle the corresponding policy. Two distinct complete quotations for the
same contract are deferred as potential conflicts (even paraphrases are not
automatically reconciled). A partial quotation never establishes sufficiency.
Structural requirements can still be drafted while actual policy-dependent
behavior is gated. The engine does not infer production permissions,
hardware values, thresholds, or financial definitions.

## API

    from frontreviewer import make_applicability_task
    from frontreviewer.specification_completion import (
        complete_specification, attach_applicability_evidence, generation_handoff
    )
    plan = complete_specification("Sweep run interface")
    task = make_applicability_task(plan["brief"], plan["functional_closure"],
                                   plan["counterexample_discovery"])
    # Host obtains real source material and maps exact scoped assertions.
    # No evidence is required to get the initial conservative decisions.
    plan = attach_applicability_evidence(plan, packet)
    handoff = generation_handoff(plan)

The packet binds original source, closure and counterexample SHA256 hashes.
It contains extra immutable source text (ID, declared kind, SHA256) and
scoped assertions (question ID, source ID, exact character span, value,
interpretation reason). The original brief is implicitly available as
source ID `brief`. Source kinds: USER_REQUIREMENT, PRODUCT_CONTRACT and
REFERENCE_ONLY. Source classes and semantic entailment are host judgments,
not automatically authenticated or logically proven from natural language.
A generic reference cannot settle even an apparently matching guard.
Questions include source-scoped context anchors and exact target IDs.
An evidence packet replaces rather than implicitly merges the previous packet.

The initial plan already has an applicability report even without evidence.
Use the **applicability_decisions**, **applicability_required**,
**applicability_omitted**, **applicability_stress**,
**applicability_declared_contracts**, and **applicability_deferred** lanes
for design routing. The v0.35/v0.36 raw lanes remain available for audit and
backward compatibility, not unconditional generation inputs. The
generation prompt gives the decision lane precedence within its original
task contexts and suppresses refuted candidate proposals. Older independent
catalog, consequence and HTML verification lanes are retained; the host
must coalesce or resolve any overlapping suggestions rather than treating
them as separate feature mandates. Declared design projection information
remains a separate reuse/verification hint, not a proof of actual behavior.

The queue prioritizes conflicts, then the number of affected candidate
obligations. It only requests a domain contract after an applicable proof
exists and activation is understood; it does not request blocked branches'
policies. A question can be relevant to multiple obligations but never
implicitly to a different context.

CLI: use `--applicability-evidence packet.json` with `--brief` in
`python -m frontreviewer.specification_completion` or
`python -m frontreviewer.html_review`. HTML review keeps runtime lanes
independent. Direct `complete_specification(..., applicability_evidence=...)`
is also supported. Integrated handoff reproduces decisions and, for packets
with assertions, reproduces underlying counterexamples from source semantics.
Standalone derivation checks source and report integrity/model traces but
expects inputs from the validated upstream pipeline.

## Boundaries

No model training, external policy inference, automatic web collection,
natural-language entailment engine, automatic source authenticity check,
UI generation optimizer or runtime proof has been added here. The authored
guard/model vocabulary is not exhaustive; unparsed inputs and unmodeled
workflows remain unresolved. A declared contract can be false or incomplete;
the exact anchor gives provenance only. The minimum proof paths are minimum
within this authored matrix, not a globally minimal set of product
requirements. A generic feature may be supported through a different
unmodeled route. The engine does not certify product completeness.
