"""Screen explicitly interpreted public reports against the active principle roster.

Reports are testimony, not independent evidence. This module never changes RULES,
never calls a reported hypothesis a verified principle, and never runs on raw prose.
"""
from dataclasses import asdict
import hashlib
import json
import re
from principia import Rule, infer, rule, assess_candidate
from principia.reasoning import rule_roster_digest
from .reasoning import RULES

SCHEMA = "frontreviewer.report-screen/0.1"
TOKEN = re.compile(r"[a-z][a-z0-9_:-]*")
SHA = re.compile(r"[0-9a-f]{64}")
REF = re.compile(r"([a-z0-9_-]+/[a-z0-9_.-]+)#([1-9][0-9]*)")

def _pair(value):
    if not isinstance(value, (list, tuple)) or len(value) != 2 or any(
        not isinstance(x, str) or not TOKEN.fullmatch(x) for x in value
    ):
        raise ValueError("A pair of concrete semantic tokens is required")
    return tuple(value)

def _key(conditions, expected):
    return hashlib.sha256(json.dumps([conditions, expected], separators=(",", ":")).encode()).hexdigest()

def screen_reports(collection, mappings, *, rules=RULES):
    """Explicit source-linked mappings -> covered reports, conflicts or candidates.

    Mapping fields: source_id, content_sha256, summary, conditions, observed,
    expected, rationale. Pairs are concrete; observed and expected share a property.
    Mappings are human/LLM interpretations, not observations verified by execution.
    Identical antecedents + conclusion are grouped without dropping conditions.
    """
    if collection.get("schema") != "trends.ui-feedback/0.1":
        raise ValueError("Unsupported collection schema")
    roster = tuple(rules)
    receipts = {}
    for receipt in collection["receipts"]:
        ident = receipt["id"]
        match = REF.fullmatch(ident)
        if not match or ident in receipts or receipt["url"] != f"https://github.com/{match[1]}/issues/{match[2]}":
            raise ValueError("Malformed or duplicate receipt identity")
        if match[1] not in collection["confirmed_public_repositories"]:
            raise ValueError("Receipt repository is not confirmed public")
        if not SHA.fullmatch(receipt["content_sha256"]):
            raise ValueError("Receipt digest required")
        receipts[ident] = receipt
    entries, candidates, used = [], {}, set()
    for mapping in mappings:
        ident = mapping["source_id"]
        if ident in used or ident not in receipts:
            raise ValueError("Unknown or repeated mapping source")
        used.add(ident)
        receipt = receipts[ident]
        if mapping["content_sha256"] != receipt["content_sha256"]:
            raise ValueError("Mapping does not match source receipt digest")
        conditions = sorted({_pair(c) for c in mapping["conditions"]})
        observed, expected = _pair(mapping["observed"]), _pair(mapping["expected"])
        if not conditions or any(p.startswith("requires:") or p in ("principle", "review_domain", expected[0]) for p, _ in conditions):
            raise ValueError("Independent contextual premises required")
        if observed[0] != expected[0] or observed == expected or expected[0].startswith("requires:") or expected[0] in ("principle", "review_domain"):
            raise ValueError("Expected and reported actual must differ on the same observation property")
        if not all(isinstance(mapping[k], str) and mapping[k].strip() for k in ("summary", "rationale")):
            raise ValueError("Mapping explanation and rationale required")
        requirements, proofs = infer([("reported_surface", *c) for c in conditions], roster)
        relevant = {v for s, p, v in requirements if s == "reported_surface" and p == "requires:" + expected[0]}
        entry = {"source_id": ident, "source_url": receipt["url"], "content_sha256": receipt["content_sha256"],
                 "evidence_level": "REPORTED_NOT_REPRODUCED", "observed": observed, "expected": expected,
                 "summary": mapping["summary"], "existing_requirements": sorted(relevant),
                 "interpretation_mode": mapping.get("interpretation_mode", "EXPLICIT_AUTHORED")}
        if receipt.get("status") != "REPORTED_NOT_REPRODUCED" or receipt.get("screening_flags") or receipt.get("duplicate_of"):
            entry["status"] = "EXCLUDED_FROM_CANDIDATE_GENERATION"
        elif relevant == {expected[1]}:
            entry["status"] = "COVERED_BY_EXISTING_RULE"
            entry["existing_rule"] = proofs[("reported_surface", "requires:" + expected[0], expected[1])]["rule"]
        elif relevant:
            entry["status"] = "CONFLICT_REVIEW"
        else:
            signature = _key(conditions, expected)
            scoped = [("review_domain", "interface"), *conditions]
            candidate = candidates.setdefault(signature, {
                "id": "H.public." + signature[:20], "state": "REPORTED_HYPOTHESIS",
                "scope": "interface", "conditions": scoped,
                "rule": asdict(rule("H.public." + signature[:20], scoped,
                                    ("requires:" + expected[0], expected[1]), mapping["rationale"])),
                "sources": [], "source_repositories": [], "activation": "NOT_EXECUTED",
                "semantic_validity": "NOT_EVALUATED",
            })
            candidate["sources"].append(ident)
            repo = REF.fullmatch(ident)[1]
            if repo not in candidate["source_repositories"]:
                candidate["source_repositories"].append(repo)
            entry.update(status="REPORTED_HYPOTHESIS", candidate_id=candidate["id"])
        entries.append(entry)
    return {"schema": SCHEMA, "roster_sha256": rule_roster_digest(roster),
            "entries": entries, "candidates": list(candidates.values()),
            "unmapped_sources": sorted(set(receipts) - used),
            "activation": "NOT_EXECUTED",
            "notice": "Matching report mappings are corroborating testimony, not independent evidence or empirical verification."}

def test_report_candidate(candidate, cases, *, rules=RULES):
    """Run explicit synthetic fixtures with Principia, without rule admission."""
    if candidate.get("state") != "REPORTED_HYPOTHESIS" or candidate.get("activation") != "NOT_EXECUTED" or candidate.get("scope") != "interface":
        raise ValueError("Inactive scoped report candidate required")
    active = tuple(rules)
    proposed = Rule(**candidate["rule"])
    if ("?subject", "review_domain", "interface") not in proposed.premises or proposed.id != candidate["id"]:
        raise ValueError("Candidate scope or identity mismatch")
    cases = tuple(cases)
    receipt = assess_candidate(active, proposed, cases)
    # A fixture set must actually exercise the candidate and probe absence of scope.
    if not any(c["kind"] == "positive" and c["new_facts"] for c in receipt["cases"]):
        receipt["status"] = "REJECTED"
        receipt["reason"] = "candidate_not_exercised"
    if not any(c["kind"] == "negative" and all(f[1] != "review_domain" or f[2] != "interface" for f in c["facts"]) for c in cases):
        receipt["status"] = "REJECTED"
        receipt["reason"] = "missing_out_of_scope_negative"
    receipt.update(candidate_id=candidate["id"], roster_sha256=rule_roster_digest(active),
                   fixture_type="AUTHORED_SYNTHETIC", evidence_admission="NOT_PERFORMED")
    return receipt
