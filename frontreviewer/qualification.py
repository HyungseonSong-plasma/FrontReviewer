"""Separate measurements for sparse-brief role-based qualification.

Never pool markup, simulated and observed runtime results into a quality
score; a missing browser or unbound semantic role cannot become a pass.
"""
from collections import Counter
from .autonomous_refinement import _validate,refinement_result
from .functional_gap_verification import _seal

SCHEMA="frontreviewer.qualification/0.1"

def _stage(a):
    if a is None:return None
    r=a["review"];role=(r.get("role_suite") or {}).get("cases",[])
    lanes={}
    for lane in ("SOURCE_ROLE","RELATIONAL_WORKFLOW"):
        items=[c for c in role if c["kind"]==lane]
        lanes[lane]={state:sum(c["status"]==state for c in items) for state in ("PASS","FAIL","UNOBSERVED")}
    return {"source_sha256":a["source_sha256"],"capture_status":r["capture_status"],"lanes":lanes,
            "role_cases":[{k:c[k] for k in ("id","kind","status","level","reason") if k in c} for c in role],
            "other_review_lanes":{lane:dict(Counter(c["status"] for c in r["checks"] if c["lane"]==lane))
                for lane in sorted({c["lane"] for c in r["checks"] if c["lane"]!="ROLE_ACCEPTANCE"})},
            "pending":r["pending"]}

def qualification_report(session):
    _validate(session)
    result=refinement_result(session)
    first=_stage(session["attempts"][0] if session["attempts"] else None)
    last=_stage(session["attempts"][session["accepted_index"]] if session["accepted_index"] is not None else None)
    if last is None or not last["role_cases"]:gate="NO_QUALIFICATION_EVIDENCE"
    else:
        source=last["lanes"]["SOURCE_ROLE"];runtime=last["lanes"]["RELATIONAL_WORKFLOW"]
        if source["FAIL"] or runtime["FAIL"]:gate="OBSERVED_OR_DECLARED_SCOPE_GAP"
        elif (not runtime["PASS"] or runtime["UNOBSERVED"] or source["UNOBSERVED"] or
            last["capture_status"]=="UNAVAILABLE"):gate="PENDING_RUNTIME_OR_BINDING_EVIDENCE"
        elif any(c["kind"]=="RELATIONAL_WORKFLOW" and c["level"]!="LOCAL_BROWSER_UI" for c in last["role_cases"]):
            gate="PENDING_RUNTIME_OR_BINDING_EVIDENCE"
        elif result["remaining_findings"]:gate="OTHER_REVIEW_GAPS"
        else:gate="LOCAL_DECLARED_SCOPE_OBSERVED_PASS"
    goals=session.get("goal_resolution",{}).get("hypotheses",[])
    return _seal({"schema":SCHEMA,"session_sha256":session["session_sha256"],"original_brief":session["plan"]["brief"],
                  "original_unparsed_units":session["plan"].get("task_semantics",{}).get("counts",{}).get("unparsed_units",0),
                  "original_required_distinctions":sum(d["decision"]=="REQUIRED_DISTINCTION" for d in session["plan"].get("applicability",{}).get("decisions",[])),
                  "provisional_hypotheses":[{"id":g["id"],"status":g["status"],"required_if_hypothesis_applies":sum(d["decision"]=="REQUIRED_DISTINCTION" for d in g["derived_plan"]["applicability"]["decisions"]),
                      "domain_contract_questions":sum(d["decision"]=="DOMAIN_CONTRACT_REQUIRED" for d in g["derived_plan"]["applicability"]["decisions"])} for g in goals],
                  "first":first,"accepted_final":last,"attempts":result["attempts"],"rejected_revisions":result["rejected_revisions"],
                  "stop_reason":result["stop_reason"],"qualification_gate":gate,"product_release_gate":result["release_gate"],
                  "request_isolation":"ROLE_ORACLE_WITHHELD" if session.get("role_suite") else "NO_ROLE_ORACLE",
                  "legacy_suite_selectors_exposed":bool(session["suite"]["cases"]),
                  "boundary":"Request-level isolation is not evidence of separate blind human/model authorship. Only exact declared scope is assessed; no aggregate quality score or product release authorization."},"qualification_sha256")
