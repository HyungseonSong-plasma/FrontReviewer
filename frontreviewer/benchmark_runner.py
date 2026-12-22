"""Label-separated FrontReviewer discovery benchmark and repair request planner.

Manifests specify check slots, not truth. The reviewer sees only facts and
observations; scoring is separately performed by Principia with sealed labels.
Candidates are evaluated in a separate preview roster; no activation occurs.
"""
from collections import Counter
from principia import Rule, project_audit, prediction_receipt
from principia.benchmark import validate_manifest
from principia.reasoning import rule_roster_digest
from .observation_gate import evaluate_observations
from .reasoning import RULES

SCHEMA = "frontreviewer.discovery-benchmark/0.1"

def preview_roster(screened, *, rules=RULES):
    active=tuple(rules)
    if screened.get("schema")!="frontreviewer.report-screen/0.1" or screened.get("activation")!="NOT_EXECUTED" or screened.get("roster_sha256")!=rule_roster_digest(active):
        raise ValueError("Candidate screen not bound to the unchanged active roster")
    extra=[]
    for c in screened.get("candidates",[]):
        if c.get("state")!="REPORTED_HYPOTHESIS" or c.get("scope")!="interface" or c.get("activation")!="NOT_EXECUTED":
            raise ValueError("Only inactive scoped report candidates can be previewed")
        r=Rule(**c["rule"])
        if r.id!=c["id"] or ("?subject","review_domain","interface") not in r.premises or not r.conclusion[1].startswith("requires:"):
            raise ValueError("Invalid or unscoped candidate")
        extra.append(r)
    roster=active+tuple(extra)
    if len({r.id for r in roster})!=len(roster):raise ValueError("Duplicate rule identifiers")
    return roster

def run_benchmark(manifest,cases,*,rules=RULES,screened=None):
    """Run all required cases; fail closed on extra/missing case inputs.

    Case shape: {domain, case, facts, probes}. No labels/expected results
    can be supplied to this function. Manifest desired values are used only
    for scoring projection, never as inference facts.
    """
    checks=validate_manifest(manifest)
    expected={(r["domain"],r["case"]) for r in checks.values()}
    case_index={}
    for case in cases:
        if not isinstance(case,dict) or set(case)!={"domain","case","facts","probes"}:
            raise ValueError("Case contract must not contain labels or expected results")
        k=(case["domain"],case["case"])
        if k in case_index:raise ValueError("Duplicate case input")
        case_index[k]=case
    if set(case_index)!=expected:raise ValueError("Case roster mismatch")
    active=tuple(rules)
    roster=active if screened is None else preview_roster(screened,rules=active)
    engine="FrontReviewer/active" if screened is None else "FrontReviewer/inactive-candidate-preview"
    predictions=[]; unscored=[]; reports=[]; repairs=[]
    active_ids={r.id for r in active}
    for (domain,case_id),case in sorted(case_index.items()):
        report=evaluate_observations(case["facts"],case["probes"],rules=roster)
        projected=project_audit(manifest,domain,case_id,report)
        predictions.extend(projected["predictions"])
        unscored.extend([[domain,case_id,*r] for r in projected["unscored_requirements"]])
        reports.append({"domain":domain,"case":case_id,"report":report})
        # A mismatch is a repair request, not a source-code modification.
        for r in report["requirements"]:
            if r["status"]!="mismatch":continue
            def trace_rules(node):
                result={node["rule"]} if "rule" in node else set()
                for child in node.get("premises",[]):result.update(trace_rules(child))
                return result
            ids=trace_rules(r["proof"])
            repairs.append({"domain":domain,"case":case_id,"subject":r["subject"],"property":r["property"],
                            "expected":r["expected"],"observed":r["observed"],
                            "proof":r["proof"],"probe_ids":r.get("probe_ids",[]),
                            "basis":"ACTIVE" if ids<=active_ids else "INACTIVE_PREVIEW",
                            "action":"REQUEST_REPAIR","activation":"NOT_EXECUTED"})
    receipt=prediction_receipt(manifest,engine,predictions,unscored_requirements=unscored)
    return {"schema":SCHEMA,"mode":engine,"roster_sha256":rule_roster_digest(roster),
            "active_roster_sha256":rule_roster_digest(active),"prediction":receipt,
            "reports":reports,"repair_requests":repairs,
            "request_counts":dict(Counter(r["basis"] for r in repairs)),
            "activation":"NOT_EXECUTED","boundary":"No held-back labels consumed; source changes are external to this evaluator."}
