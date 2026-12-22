# Functional Closure Engine (v0.35)

## Goal and module ownership

v0.34 extracts source-anchored task frames and structural facets.
v0.35 derives capabilities required to complete the interpreted task, including
capabilities not explicitly requested. For example, per-item execution can
imply a workset, item binding, execution arrangement and a scheduler contract.
Conditional implications can then expose alternative execution policy,
concurrency and shared-resource planning. These are not a fixed screen
template or product-specific rules.

- FrontReviewer owns the domain-neutral capability vocabulary, implication
  rules, applicability assumptions, acceptance obligations and UI generation
  handoff.
- Principia owns positive forward chaining, least-fixed-point derivation
  and proof construction. No change to the Principia library is required.
- The host/GPT interprets unsupported language, confirms task meaning,
  resolves applicability and actual contracts, and creates the application.
- The Functional Invariant Engine evaluates independently bound observations
  for applicable invariants after generation. v0.35 does not claim an HTML
  defect, fabricate an observation or convert a design hypothesis directly
  into a verified runtime repair.

## Algorithm

1. Obtain v0.34 task semantics for the original brief. If supplied, reproduce
   the grammar report or its exact-span host mapping to reject forged facet
   facts. Unsupported or partial interpretations remain visible.
2. Each affirmative complete frame gets its own local reasoning context.
   Each explicit link has a separate context with its endpoint facets.
   Same labels or an identical scope string alone do not join operands.
   A potential direct prohibition conflict with identical operation and
   operand mentions is held for resolution rather than assumed false.
3. Run Principia over only source-derived structural facts. Then run a second
   closure with named **hypothetical** applicability atoms. Rule conclusions
   are capability obligations; their presence never establishes that a
   capability is implemented or a domain contract is known.
4. A strict proof takes priority over a guarded proof for the same local
   capability. Otherwise the proof tree records the open assumptions from
   every transitive premise. For example:

       per_item_execution -> workset_membership
       workset_membership + execution_feedback -> execution_arrangement
       execution_arrangement + hypothetical(shared_finite_resource)
           -> resource_plan
       resource_plan -> recipient_resource_binding
       resource_plan + recipient_resource_binding -> budget_and_demand
       budget_and_demand -> allocation_contract (resolve, not assume)
       budget_and_demand + allocation_contract
           + hypothetical(operator_allocation) -> allocation_editor

   The editor inherits the shared-resource assumption as well as the operator
   control assumption. No proposed contract is equivalent to an established
   contract. Principia reports one sufficient proof, not all alternative
   paths or a globally minimal assumption set.
5. Classify each result:

   - PRINCIPLE_REQUIRED: necessary under the interpreted task using a
     structural-only proof. This is not an unconditional requirement for
     every app; original task conditions and scope remain attached.
   - CONDITIONAL_OPTION: proof uses open hypothetical applicability guards.
     Do not enable an actual operation merely because it was proposed.
   - DOMAIN_UNDETERMINED: independent domain contract needed, even if the
     need for a contract has a strict proof. Gate only the affected real
     operation. Conditional blockers retain their applicability guards.

   Unresolved task activation is explicitly distinguished from an
   unconditional task. The engine does not yet resolve guards from evidence.
6. Export scoped acceptance questions, a separate research queue for
   unresolved applicability/contracts, and design-time invariant candidates.
   Invariant candidates require independent policy, applicability and actual
   observation bindings before runtime use.

## Sparse archetype bridge

The existing specification completion module can supply an exact-span
original-brief batch_workset hypothesis when a user says only "Sweep run"
or "batch processing". All conclusions from this bridge depend on the
open workset_fans_out guard. A recognized overlapping frame takes precedence;
a host interpretation (including deliberate abstention) takes precedence
over lexical hypotheses. No generated HTML scope, product name, or unrelated
task archetype is accepted as a positive source fact. This bridge reuses
the earlier bounded archetype adapter; it is not general domain classification.

## Usage

    from frontreviewer import derive_functional_closure
    report = derive_functional_closure("Run each generated specimen")

For sparse brief discovery and generation handoff:

    from frontreviewer.specification_completion import (
        complete_specification, generation_handoff, build_specification_prompt
    )
    plan = complete_specification("Sweep run interface")
    handoff = generation_handoff(plan)
    prompt = build_specification_prompt(plan)

The plan contains functional_closure; the handoff exposes
closure_requirements, closure_options, closure_domain_blockers,
closure_research_queue, and closure_invariant_templates separately. The
specification CLI uses the same integration. Original-brief closure remains
separate from HTML verification even when review_html receives original_brief.
A caller can provide the previously interpreted task semantics and optional
exact-span batch archetype hypotheses to derive_functional_closure.
The report digest binds the source, semantics, archetype hypotheses and rule
roster; digests provide integrity rather than authentication.

## Boundaries

The rule roster is developer-authored and domain-neutral, not trained
from user reviews. It expresses engineering necessity under task hypotheses,
not externally certified industry standards. Existing reviewed standards
catalog entries are included only as reference context where applicable;
a platform reference cannot prove another product's scheduler or API.

Scopes, positive and negative meanings, incomplete frames, unparsed units,
open guards, unknown domain policies and budget omissions are retained.
The engine cannot establish arbitrary-language intent or prove that all
needed capabilities were derived. It does not infer exact UI controls,
permissions, real hardware values, backend APIs, financial calculation policy
or first/last occurrence from the word "when". For a first-event requirement
the occurrence-selection policy must be established separately. Allocation
accounting, reservation conflicts, authorization and solver constraints
require actual domain evidence.

Next: counterexample-driven discovery of new boundary scenarios and
evidence-aware applicability/decision resolution. The release gate remains
INCOMPLETE_SPECIFICATION_AND_VERIFICATION.
