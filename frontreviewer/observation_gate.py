"""Map independently executed probes onto derived obligations.

An adapter must provide actual observations and evidence; this module neither
runs the UI nor certifies the evidence's semantic correctness. Missing probes
are unobserved, never automatically failures or passes.
"""
import argparse
import json
from pathlib import Path
from collections import Counter
from .reasoning import audit, RULES

def evaluate_observations(facts, probes, *, rules=RULES):
    if not isinstance(probes, list):
        raise ValueError("probes must be a list")
    observations, mapped, unavailable, ids = [], {}, [], set()
    normalized = []
    for p in probes:
        if not isinstance(p, dict):
            raise ValueError("probe must be an object")
        for k in ("id", "subject", "property", "status"):
            if not isinstance(p.get(k), str) or not p[k].strip():
                raise ValueError(f"probe {k} must be a nonempty string")
        if p["id"] in ids:
            raise ValueError("duplicate probe ID")
        ids.add(p["id"])
        if not isinstance(p.get("evidence"), dict) or not p["evidence"]:
            raise ValueError("probe evidence required")
        # Sequential probes must establish their declared prerequisites before
        # a downstream mismatch can become a finding. Preserve the evidence and
        # abstain rather than attributing an upstream failure to a second rule.
        if p["status"] not in ("observed", "unobserved"):
            raise ValueError("invalid probe status")
        if p["status"] == "unobserved" and "observed" in p:
            raise ValueError("unobserved probe cannot claim an observation")
        prerequisites = p.get("preconditions", [])
        if not isinstance(prerequisites, list):
            raise ValueError("probe preconditions must be a list")
        seen_preconditions = set()
        blocked = []
        for pre in prerequisites:
            if (not isinstance(pre, dict) or not isinstance(pre.get("id"), str)
                    or not pre["id"].strip() or pre["id"] in seen_preconditions
                    or pre.get("status") not in ("satisfied", "not_satisfied", "unobserved")
                    or not isinstance(pre.get("evidence"), dict) or not pre["evidence"]):
                raise ValueError("invalid measured probe precondition")
            seen_preconditions.add(pre["id"])
            if pre["status"] != "satisfied":
                blocked.append(pre["id"])
        if blocked:
            p = dict(p)
            p.pop("observed", None)
            p["status"] = "unobserved"
            p["blocked_by_preconditions"] = blocked
        normalized.append(p)
        if p["status"] == "unobserved":
            if "observed" in p:
                raise ValueError("unobserved probe cannot claim an observation")
            unavailable.append(p)
            continue
        if p["status"] != "observed" or not isinstance(p.get("observed"), str) or not p["observed"].strip():
            raise ValueError("observed probe requires a nonempty semantic observation")
        subject, prop = p["subject"], p["property"]
        observations.append((subject, prop, p["observed"]))
        mapped.setdefault((subject, prop), []).append(p["id"])
    result = audit(facts, observations, rules)
    keys = {(r["subject"], r["property"]) for r in result["requirements"]}
    for r in result["requirements"]:
        r["probe_ids"] = mapped.get((r["subject"], r["property"]), [])
    counts = dict(Counter(r["status"] for r in result["requirements"]))
    hard = any(counts.get(k, 0) for k in ("mismatch", "requirement_conflict", "observation_conflict"))
    unresolved = counts.get("unobserved", 0) or not keys
    return {**result, "gate": "blocked" if hard else "conditional" if unresolved else "semantic_pass",
            "counts": counts, "unavailable_probes": unavailable,
            "unmapped_probe_ids": [p["id"] for p in probes if (p["subject"], p["property"]) not in keys],
            "probes": normalized, "boundary": "Mapped executable observations only; evidence and visual quality not independently certified."}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="JSON with facts and probes")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    packet = json.loads(args.input.read_text())
    report = evaluate_observations(packet["facts"], packet["probes"])
    with args.out.open("x", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)
        f.write("\n")
    print(report["gate"], report["counts"])
    return 1 if report["gate"] == "blocked" else 2 if report["gate"] == "conditional" else 0

if __name__ == "__main__":
    raise SystemExit(main())
