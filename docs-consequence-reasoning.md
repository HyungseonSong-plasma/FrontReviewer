# Consequence Reasoning (v0.29)

A task's UI is incomplete when changes in one owning state can invalidate
or change a dependent state and the downstream workflow has no coherent
response. This is a cross-state capability problem, not a navigation or
button consistency test.

## Module ownership

- `consequence_reasoning.py` (FrontReviewer): typed dependency graph,
  source-bound semantic adapters, rule roster, fixed-point graph driver,
  conditional route tracking, capability candidates, acceptance probes
  and generation handoff.
- `functional_completion.py` and `html_extractor.py` (FrontReviewer):
  supply declared workset and bounded-resource workflows.
- `specification_completion.py` (FrontReviewer): pre-generation scope
  hypotheses, existing source context and consequence handoff.
- Principia: derives local edge transition and capability proof from
  explicit typed facts. It does not extract the graph or execute application
  state. Trends and Principia are unchanged.

## Directed changes

A node represents a state (or a proposed state) with an owning page and
workflow scope. Edges represent typed dependency semantics, not clicks or
navigation. A scenario starts with a possible state effect. For each edge,
Principia derives the applicable transition and capability requirements.
The graph driver advances the possible impact until a finite fixed point,
deduplicating node/effect/dependency-set states. Multiple conditional
routes are preserved separately; an unconditional route is not erased by
a conditional alternative. The report retains representative paths and
edge evidence, rather than enumerating every identical path through cycles.
The graph/scenario/transition budgets explicitly mark incomplete closure.

| Relation | Typical consequence |
| --- | --- |
| identity reference | reconcile references and overrides against new identity |
| derived value | recompute or mark stale |
| capacity allocation | recheck known shared allocation policy |
| requires valid state | revalidate before commit and communicate readiness |
| result provenance | preserve historic input revision rather than overwrite |
| state projection | update representation without writing authoritative state |
| permission scope | recheck actual authority contract |

Draft-only changes do not propagate through committed-state dependencies.
A presentation impact does not trigger an authoritative value mutation.
Independent scopes cannot be pooled. Domain conditions remain conditional:
the graph cannot establish solver behavior, real resource limits or
authorization by itself.

## Integration paths

- `graph_from_inventory(inventory)`: derives a workset, resource budget,
  execution plan and downstream commit dependency from the declared
  generated-collection/shared-resource family. An available explicit
  save-settings effect identifies the commit; arbitrary navigation does not.
- `graph_from_specification(plan)`: derives provisional batch workset or
  collection inspection state paths from existing scoped design concepts.
  It does not invent cross-scope links or assert those capabilities exist.
- `make_graph_task(source)` + `graph_from_mapping(source, mapping)`:
  exact-span host semantic graph for other domains, with explicit evidence,
  ownership and conditional dependencies. Offsets are source provenance,
  not proof of semantic correctness.

```python
from frontreviewer.consequence_reasoning import graph_from_mapping, analyze_consequences
from frontreviewer.specification_completion import complete_specification, build_specification_prompt

# Host supplies an anchored mapping of nodes, directed edges and change scenarios.
graph = graph_from_mapping(brief, mapping)
report = analyze_consequences(graph)
spec = complete_specification(brief, consequence_graph=graph)
prompt = build_specification_prompt(spec)["prompt"]
```

`review_html` now includes consequence reasoning automatically. The
specification generation handoff and existing preventive generation
prompt include the cross-state requirements. A declared policy is not
runtime verified and should be tested rather than duplicated. Missing
declarations are not proof of a runtime defect; actual implementation
requires inspection or execution probes. All release gates remain
incomplete until verification.

## Validation

Use generic multi-hop record/derived-state examples, both conditional
and unconditional paths, cycles, draft isolation, projection boundaries,
unrelated scopes, permission dependencies and historical result revision.
Sparse briefs can yield a provisional downstream dependency graph, but
more diverse unstructured domains require a host semantic mapping.
The source graph is not a general JavaScript data-flow analysis.
