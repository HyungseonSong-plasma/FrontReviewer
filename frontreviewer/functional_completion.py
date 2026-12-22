"""Infer missing workflow capabilities from connected, declared page context.

FrontReviewer owns semantic adaptation and capability design. Principia owns
forward chaining. A contract gap is not proof of a missing runtime feature.
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path
from principia import rule, audit
from .html_extractor import extract_html

RULES = (
    rule("FC.collection_capacity", [("workload","generated_collection"),("destination","bounded_shared_resources")],
         ("principle","workset_execution_contract"), "A generated workset consuming finite shared resources needs a coherent execution contract."),
    *tuple(rule("FC."+name,[("principle","workset_execution_contract")],("requires:"+name,"resolved"),reason)
           for name,reason in (
               ("execution_policy","Determine ordering and concurrency; a fixed documented policy may suffice."),
               ("allocation_scope","Distinguish shared capacity and resource consumption per work item."),
               ("work_item_identity","Associate each allocation with a specific generated item."),
               ("capacity_feasibility","Validate the combined allocation of simultaneously active items."),
               ("plan_reconciliation","Reconcile item-bound settings when the generated set changes."),
               ("plan_commit","Apply the complete plan coherently and avoid leaking abandoned edits."),
           )),
)
DESIGN = {
    "execution_policy": ("Resolve serial, parallel or mixed ordering; expose a choice only if supported.",
                         "Check ordering and concurrency in each supported execution mode."),
    "allocation_scope": ("Represent total budget separately from a per-item policy and optional overrides.",
                         "Change one item and verify unrelated items and the budget retain their meaning."),
    "work_item_identity": ("Derive item identifiers from the upstream workset; bind overrides to the workset revision.",
                           "Verify generated item list and committed mappings agree."),
    "capacity_feasibility": ("Compute simultaneous demand versus shared capacity, not just each item's limit.",
                             "Test individually valid allocations whose concurrent sum exceeds capacity."),
    "plan_reconciliation": ("Invalidate or explicitly migrate prior allocations when workset membership or identity changes.",
                            "Change the upstream count or parameters and verify old allocations cannot silently attach to new items."),
    "plan_commit": ("Commit a valid plan as a unit; preserve prior settings on cancel and isolate project ownership.",
                    "Test invalid apply, cancel and project switching."),
}

def _target(op, contexts):
    if op.get("availability") != "available":
        return None
    target = op.get("target_context")
    if isinstance(target,str) and target in contexts:
        return target
    effect=op.get("effect")
    if isinstance(effect,str) and effect.startswith("open_") and effect[5:] in contexts:
        return effect[5:]
    return None

def infer_functional_gaps(inventory):
    """Return goal-linked capability obligations with proof and implementation tests.

    Does not infer semantics from product names, identifier substrings or labels.
    On unstructured HTML this lane remains unresolved, not clean/passing.
    """
    workflows=[]
    for model in inventory.get("declared_models",[]):
        contexts={c["id"]:c for c in model["contexts"]}
        fields=model.get("field_specs",{})
        for c in contexts.values():
            if not (c.get("sweep_fields") or c.get("workload")=="generated_collection"):
                continue
            for action in c.get("required_actions",[])+c.get("optional_actions",[]):
                op=model["operation_specs"].get(action,{})
                dest=_target(op,contexts)
                if dest is None or dest==c["id"]: continue
                target=contexts[dest]
                field_ids=target.get("required_fields",[])+target.get("optional_fields",[])
                caps=[fid for fid in field_ids if fields.get(fid,{}).get("kind")=="number" and
                      (fields[fid].get("source") in ("illustrative_hardware","resource_capacity") or
                       fields[fid].get("semantic_role")=="resource_capacity")]
                if not caps: continue
                subject="workflow:"+c["id"]+":"+action+":"+dest
                facts=[(subject,"workload","generated_collection"),(subject,"destination","bounded_shared_resources")]
                result=audit(facts,[],RULES,rule_order="declared")
                declared=target.get("functional_capabilities",{})
                declared=declared if isinstance(declared,dict) else {}
                obligations=[]
                for r in result["requirements"]:
                    name=r["property"]
                    name=name.removeprefix("requires:")
                    entry=declared.get(name)
                    valid=isinstance(entry,dict) and isinstance(entry.get("policy"),str) and bool(entry["policy"].strip())
                    proposal,probe=DESIGN[name]
                    obligations.append({"capability":name,"status":"DECLARED_NEEDS_RUNTIME_VERIFICATION" if valid else "MISSING_FROM_DECLARED_CONTRACT",
                                        "declared_policy":entry["policy"] if valid else None,"proposal":None if valid else proposal,
                                        "verification":probe,"proof":r["proof"]})
                workflows.append({"source":model["source"],"upstream":{"id":c["id"],"goal":c["goal"],"sweep_fields":c.get("sweep_fields",[])},
                                  "edge":{"action":action,"effect":op.get("effect"),"target":dest},
                                  "downstream":{"id":dest,"goal":target["goal"],"capacity_fields":caps},
                                  "capabilities":obligations,
                                  "parallel_backend":"UNVERIFIED","implementation_boundary":"Represent a draft plan; no claim of backend scheduling support. Fixed or automatic policies can discharge requirements.",
                                  "handoff":"Implement missing capabilities in the owning downstream page; bind upstream workset identity, then run the listed acceptance probes."})
    return {"schema":"frontreviewer.functional-completion/0.1","status":"CANDIDATES_DERIVED" if workflows else "NO_SUPPORTED_WORKFLOW_EVIDENCE",
            "workflows":workflows,"contract_gap_count":sum(x["status"]=="MISSING_FROM_DECLARED_CONTRACT" for w in workflows for x in w["capabilities"]),
            "boundary":"Only supported declared workflow families are inferred. Missing declarations are candidates, not runtime defects; no arbitrary source rewrite or backend execution."}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("html",type=Path);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    a.out.write_text(json.dumps(infer_functional_gaps(extract_html(a.html.read_text(encoding="utf8"))),indent=2),encoding="utf8")

if __name__=="__main__":main()
