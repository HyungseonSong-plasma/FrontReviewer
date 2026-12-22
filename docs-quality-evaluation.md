# FQS v1 — independent artifact quality evaluation

FrontReviewer owns the UI quality rubric and A/B orchestration. Principia owns
generic canonical identity (used for reproducible receipts). The independent
evaluator owns measurements; no inference finding or repair suggestion from
FrontReviewer automatically earns quality credit. Trends is not involved.
No new module repository or runtime dependency is introduced.

| Category | Points |
|---|---:|
| Requirements | 20 |
| Function | 20 |
| State integrity | 15 |
| Usability | 15 |
| Visual/semantic consistency | 10 |
| Exception handling | 10 |
| Accessibility | 5 |
| Code quality | 5 |

Weights are a transparent engineering policy (not learned or empirically
calibrated). A task-specific rubric must include each category, distinct check
wording, relative weights, an evidence scope, ordered rating anchors, fixed
raters and criticality. Freeze it before prospective generations. Relative
weights divide the category allocation; adding checks cannot increase it.
Rating anchors are equally spaced by policy; multiple raters are averaged
only when every predeclared rater has supplied an observed rating. Critical
checks require every rater's full rating; incomplete critical evidence is
flagged. Ordered anchors are not a validated psychometric scale.

## Missing evidence

For earned points E and verified maximum points C, report [E, E + 100 - C],
coverage C%, and an exact point score only for C=100. An observed-only
percentage is separately labeled; never present it as overall FQS.
Two arms yield interval [B.lower-A.upper, B.upper-A.lower]; matched evidence
delta uses only checks measured in both arms, on the original 100-point
denominator. No conditional claim that unobserved checks passed.

## Python interface

```python
from frontreviewer.quality_score import seal_rubric, score_artifact, compare_scores
from frontreviewer.quality_experiment import (
    freeze_protocol, prepare_blind_pair, evaluate_blind_pair,
    unblind_pair, aggregate_pairs,
)
# rubric: schema/id/weights/checks/boundary (see tests for executable examples)
# protocol: mode, exact task/trial roster and frozen brief/rubric digests
sealed = seal_rubric(rubric)
frozen = freeze_protocol(protocol)
packet, private_key = prepare_blind_pair(frozen, pair_id, rubric, submissions)
# Send packet and alias-named artifact bytes only, NEVER private_key, to evaluators.
evaluation = evaluate_blind_pair(packet, ratings_by_alias)
result = unblind_pair(frozen, packet, private_key, evaluation)
summary = aggregate_pairs(frozen, [result]) # requires all declared pairs
```

An observed rating row contains check_id, evaluator, scope, status, integer
rating, and evidence with artifact_sha256, rubric_sha256 and nonempty
reference. An unobserved row has rating=null and a nonempty evidence.reason.
Evidence scopes distinguish state logic, real browser, blind human UI,
independent code review and independent requirements checks. A state flag
does not prove browser focus, hit area, layout, or accessibility.

## Prospective controlled trial

- Freeze task text, checks, weights, evaluator slots, task/repeat roster,
  model ID, generation settings digest and equal generation budgets before
  either generation. Budget keys: output_tokens, elapsed_ms, tool_calls.
- Use two isolated generation sessions: GPT-only and GPT + FrontReviewer.
  Same exact requirements, base model and generation budget, no human
  correction; the first delivered artifact is the submission. Count all
  internal review/repair loops in the assisted arm's budget. Record actual
  usage where observable (null when unknown). Tool availability is the
  treatment, not a hidden extra budget.
- For each declared pair, supply the arm, artifact hash, brief hash, model,
  settings hash, budget, first_delivery, user_reviews, and usage. Explicit
  controlled mode rejects unequal declared conditions and known overruns.
- Evaluators get the brief, blind packet and separately supplied alias-named
  artifact bytes. Verify the real bytes against the artifact hashes. Keep
  assignment and original metadata private, including filenames and any
  visible author cues. A hash does not guarantee a human actually remained blind.
- Evaluate all slots and unblind only after the evaluation receipt. Report
  task-equal means over predeclared complete trial roster; repeated trials
  of a task must share brief/rubric. No population inference or statistical
  confidence claim from these descriptive scores.
- An earlier artifact vs its repaired derivative uses RETROSPECTIVE_REPAIR
  mode, not GPT_ONLY vs FRONTREVIEWER. A rubric devised after seeing outcomes
  is retrospective even if frozen before re-execution.

Receipts are canonical content digests, not signatures, a trusted timestamp,
or a proof of independent generation/evaluation. Controlled settings and
usage are declarations to be corroborated by run logs; absent usage is not
proof of budget adherence. Real experiment validity still needs isolated
generation, evidence capture, blinding and external raters. The engine does
not call a language model, browse, or judge its own output.

For the v0.25 three-arm experiment and treatment/plan identity constraints,
see [Preventive Intelligence](docs-preventive.md#3-arm-quality-protocol).
