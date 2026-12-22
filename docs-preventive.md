# Preventive Intelligence — v0.25

The objective is fewer design defects **before** the first delivered HTML.
This is a principle compiler, not training, a keyword classifier, or a
self-rated quality metric.

## Module boundary

```text
Host GPT / human semantic adapter (external)
    original brief -> source-anchored semantic mapping
                         |
FrontReviewer           v
  preventive.py  -- mapping task, validation, scope, design plan, prompt
  reasoning.py  -- UI domain principle roster (shared by review and prevention)
  quality_experiment.py -- paired or 3-arm quality protocol
       | inference / proof / canonical identity
       v
Principia (separate pinned package; no changes)
       ^
External reviewer / runtime provides observed quality evidence separately.
```

Trends is not involved. HTML extraction and corrective review remain in
FrontReviewer. A plan cannot attest that its instructions were implemented.

## Workflow

1. `make_intent_task(brief, source_id)` emits the actual active root
   vocabulary, instructions, exact brief digest, and rule-roster digest.
2. The host model reads the brief and returns a **semantic mapping**, not a
   defect list. Each scope is a component or workflow with unique identity.
   Each fact is an allowed root predicate/value and exact source spans
   (unique exact quote, or explicit Unicode code point offsets if repeated, start inclusive/end exclusive), labeled
   STATED or INTERPRETED. This label is self-declared, not calibrated
   confidence. Abstentions must have reasons. No learned data or API
   credentials are needed.
3. `compile_plan(task, mapping)` validates source anchors, rejects direct
   principle/requirement facts, detects incompatible single-valued facts,
   runs the shared Principia rules per scope, and emits trace-bound
   obligations. Conflicting scopes/properties are blocked. Observations
   are empty: do NOT report any candidate as a defect found or a test passed.
4. `build_generation_prompt(task, mapping, plan)` reproduces the original
   brief byte-for-byte (UTF-8), plus scoped obligations and premise references.
   It verifies the plan by recompiling. Missing premise hints are reported
   separately, never promoted into generation requirements. Ambiguous
   interpretation is conditional, not an authorization or a new product
   requirement.
5. The host GPT generates a first artifact; optionally run normal corrective
   review before delivery. Independent FQS evaluates the final artifact.

The adapter must preserve source meaning, including negations, alternatives
and scope, and abstain when not established. Exact span verification does
not prove semantic correctness or prevent an adapter from misunderstanding
a quote. Human review of every mapping is not required by the API, but the
caller should defer uncertain/high-impact choices rather than assert them.
Separate scopes cannot accidentally combine conditions through this compiler;
within a scope, correct grouping remains the adapter's responsibility.

### Python host API

```python
from frontreviewer.preventive import prepare_generation

def semantic_adapter(task):
    # Host GPT or an authored integration returns the task's MAP_SCHEMA.
    # This callback is intentionally not a hard-coded model/API service.
    return my_host_model(task)

result = prepare_generation(brief_text, semantic_adapter, source_id="job-1")
design_plan = result["plan"]
generation_prompt = result["generation"]["prompt"]
# Send the prompt to the generation host. The compiler does not call it.
```

The one-call integration invokes the semantic adapter once. Invalid mapping
fails closed; a valid abstention emits no constraints. If no attached host
model is available, a caller can author the mapping explicitly.

### CLI

```sh
python -m frontreviewer.preventive task brief.md --source-id job-1 --out task.json
# A semantic adapter reads task.json and creates mapping.json.
python -m frontreviewer.preventive compile task.json mapping.json --out plan.json --prompt-out generation.txt
```

## Generalized rules from observed defects

The shared active FrontReviewer roster has three authored generalizations,
each with explicit premises and positive/negative regression cases:

- Exact calendar date integrity: editable calendar value and commit
  operation -> reject nonexistent calendar dates, not just malformed text.
- Transaction error isolation: independent forms and validation feedback ->
  each error belongs to its responsible transaction.
- Post-commit selection observability: filtered record editor with
  commit-target visibility and an explicitly filter-affecting mutation ->
  reveal the resulting active record or explain how to locate it.

These rules do not assert the new premises automatically. They are
engineering policies motivated by earlier tests, not newly learned universal
laws or empirically calibrated performance claims. The rules use the same
Principia inference as corrective review. Legacy extractors do not infer the
new typed contexts silently. No inactive candidate is activated by the
compiler.

## 3-arm quality protocol

`quality_experiment.py` adds `CONTROLLED_ABC` while retaining v0.24 modes.
Each predeclared trial has three submissions for the same exact brief, rubric,
model, settings and total budget:

| Arm | Preventive plan/prompt | Corrective review receipts |
|---|---|---|
| GPT_ONLY | null | empty |
| PREVENTIVE | predeclared exact digests | empty |
| INTEGRATED | same predeclared exact digests | at least one digest |

In ABC each item in `pairs` also declares `preventive_plan_sha256` and
`preventive_prompt_sha256` from a real preventive compile. Each submission
adds those fields and `review_receipts` (unique SHA-256 strings).
The legacy `prepare_blind_pair`, `evaluate_blind_pair`, `unblind_pair`,
`aggregate_pairs` functions handle the full three-arm trial roster in ABC
mode. Assignment metadata stays separate from the blind evaluator packet.
All three results must be supplied. First delivery and no user reviews
remain mandatory; internal review runs must count toward the integrated
arm's total generation budget. Actual usage is nullable; absence is not
proof of adherence.

ABC reports separate contrasts: preventive gain B−A, incremental integrated
policy gain C−B, and total gain C−A, each with matched evidence and
unobserved-score bounds. An independently generated C has sampling variation
as well as corrective treatment; C−B is a descriptive policy comparison,
not an isolated causal effect. Repeat controlled tasks and log actual runs,
time/tokens/tools and retained review reports. Do not sum matched-evidence
contrasts that have different observed check sets. Predeclared task means
are descriptive, not statistical confidence intervals.

The compiler and receipt hashes do not prove that a particular model used
the prompt or ran the cited corrective reviews; confirm against external
run logs. A valid ABC protocol does not create independent GPT generations,
browser evidence or external raters.
