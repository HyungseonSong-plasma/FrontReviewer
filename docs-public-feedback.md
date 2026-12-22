# Public feedback screening (0.18)

FrontReviewer consumes a `trends.ui-feedback/0.1` collection receipt and explicit
semantic mappings, not an app review corpus or a training dataset.

```python
from frontreviewer.public_feedback import screen_reports, test_report_candidate

result = screen_reports(collection, mappings)
# Each mapping:
# source_id, content_sha256, summary, conditions (pairs),
# observed (property, actual), expected (property, desired), rationale.
# An actual report is testimony. A mapping is an interpretation, not measured truth.
# Candidate technical checks:
# receipt = test_report_candidate(result["candidates"][0], declared_cases)
```

An exact consequence derived by the existing Principia roster is marked covered.
A different existing value on the same property needs conflict review. A missing
entailment produces a scoped, inactive hypothesis with its original conditions.
Identical conditions and expected result group multiple source IDs without
relaxing premises. Flagged or duplicate reports cannot generate hypotheses.
Different wording and different semantic predicates are not automatically
judged equivalent.

Candidates have scope `review_domain=interface`. The technical fixture harness
uses Principia's assessor, requiring positive, negative and regression cases and
an out-of-scope negative. These authored fixtures must not be confused with a
blind benchmark or independent evidence. No candidate is automatically admitted
into the active roster. Independent normative evidence, reproducible observations,
counterexamples and scoped admission remain separate responsibilities.

Only engine code is committed; private user fixtures and pilot collections are
kept outside the repository.

## 0.19: interpretation, interaction and transition plans

- `report_interpretation.interpret_report(item, receipt)`: deterministic,
  conservative role parser and contrast grammar. Emits provisional mappings
  or explicit abstention; the grammar is not a language model and is not
  expected to cover arbitrary UI feedback.
- `semantic_feedback.make_task(item, receipt)` +
  `semantic_feedback.validate_response(task, response)`: general-purpose LLM
  or human interpretation contract. Source bytes and URL are bound, and every
  context condition plus actual and expected must have exact source anchors.
  Raw quotes are discarded from the receipt in favor of offsets and hashes.
  A verified anchor does not prove entailment, correctness, or independence.
  `interpret_batch(tasks, adapter)` accepts an injected callable, with bounded
  work and explicit rejection/abstention; it does not embed or call a model.
- `interaction_review.generate_joint_checks(candidates)`: reuse Principia's
  bounded exact composition of active principles. Find requirements with
  shared concrete context, test exact entailment, flag same-property
  conflicts. Do not merge incompatible same-state conditions; separate
  operation events may yield prospective transition plans when an explicit
  shared draft/save/focus state exists. These are authored/hypothetical test
  plans, not independently established requirements. No candidate is activated.
- `audit_joint_check(check, facts, observations)`: checks supplied context and
  observations; missing observation is unknown, not a defect. It does not
  measure the browser or certify live UI behavior.

The semantic adapter is designed to be called by GPT or another interpreter,
not to learn from a dataset. Exact source anchors protect provenance, not
semantic validity. A separate verified evidence/admission workflow remains
necessary before any new principle can enter the active roster. The active
roster is unchanged in 0.19.
