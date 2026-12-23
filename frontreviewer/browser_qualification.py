"""Exact-source browser requalification and strict release-scope gate.

Recheck an unchanged, previously accepted mock in an independent session.
Never rewrite original evidence/history, substitute simulated receipts, or
upload sources. Missing actual observations block a browser-scope pass.
The browser remains a trusted-local-mock runner, not a general sandbox.
"""
from __future__ import annotations
from collections import Counter
from copy import deepcopy
from .autonomous_refinement import (_validate,prepare_refinement,next_refinement_request,
    submit_refinement)
from .functional_gap_verification import _check,_seal,_sha
from .role_acceptance import bind_role_suite
from .browser_capture import capture_html
from .qualification import qualification_report

SCHEMA="frontreviewer.browser-qualification/0.1"
PASS="BROWSER_SCOPE_PASS"
FAIL="BROWSER_SCOPE_FAILED"
PENDING="BROWSER_SCOPE_PENDING"
EMPTY="NO_DECLARED_RUNTIME_WORKFLOWS"
EXIT_CODES={PASS:0,FAIL:2,PENDING:3,EMPTY:3}

def browser_doctor(*,executable_path=None):
    """Launch/render fixed, authored script marker; package import is not enough."""
    html='<button id="probe">Before</button><script>document.getElementById("probe").textContent="FrontReviewer runtime ready";</script>'
    cap=capture_html(html,executable_path=executable_path,execute_scripts=True,interactive=False)
    # Check the actual serialized element, not the string inside the script.
    valid=(cap["status"]=="CAPTURED" and
           '<button id="probe">FrontReviewer runtime ready</button>' in cap.get("dom",""))
    return _seal({"schema":SCHEMA+".doctor","status":"READY" if valid else "UNAVAILABLE",
        "capture_status":cap["status"],"browser_version":cap.get("browser_version"),
        "reason":None if valid else cap.get("reason","Authored JavaScript result not observed"),
        "source_sha256":_sha(html),"browser_executable_override":executable_path is not None,
        "boundary":"Only fixed local launch, rendering and script execution; no product behavior tested."},"doctor_sha256")

def _runtime_row(case,report,source_sha256,viewport):
    """A PASS/FAIL verdict requires an executed exact-source browser trial."""
    status=report.get("status","UNOBSERVED")
    receipt=report.get("receipt") or {};trial=receipt.get("trial")
    proof=(status in ("PASS","FAIL") and report.get("level")=="LOCAL_BROWSER_UI" and
           receipt.get("status")=="EXECUTED" and isinstance(trial,dict))
    if proof:
        _check(trial,"trial_sha256")
        proof=(trial["source_sha256"]==source_sha256 and trial["case_id"]==case["id"] and
               trial["execution_level"]=="LOCAL_BROWSER_UI" and
               trial["contract_sha256"]==report.get("contract_sha256") and
               bool(receipt.get("browser_version")) and bool(receipt.get("executed_steps")) and
               receipt.get("viewport")==viewport)
    return {"case_id":case["id"],"kind":case["kind"],"status":status if proof else "UNOBSERVED",
            "reason":None if proof else report.get("reason") or receipt.get("reason") or "COMPLETE_LOCAL_BROWSER_RECEIPT_REQUIRED",
            "receipt_status":receipt.get("status"),"browser_version":receipt.get("browser_version"),
            "trial_sha256":trial.get("trial_sha256") if proof else None}

def browser_scope_report(session):
    """Report only the latest accepted revision and its frozen runtime cases."""
    _validate(session)
    idx=session["accepted_index"]
    accepted=session["attempts"][idx] if idx is not None else None
    source=accepted["source_sha256"] if accepted else None
    review=accepted["review"] if accepted else {}
    cases=[]
    for key,kind,lane in (("suite","WORKFLOW","FIXED_SUITE"),("role_suite","RELATIONAL_WORKFLOW","ROLE_ACCEPTANCE")):
        reports={r["id"]:r for r in (review.get(key) or {}).get("cases",[])}
        cases.extend({"lane":lane,**_runtime_row(c,reports.get(c["id"],{}),source,session["policy"]["viewport"])}
                    for c in (session.get(key) or {}).get("cases",[]) if c["kind"]==kind)
    counts=dict(Counter(c["status"] for c in cases))
    capture=review.get("capture_status","NOT_REQUESTED")
    other_failures=[c["id"] for c in review.get("checks",[]) if c["status"]=="FAIL"
                    and c["id"] not in {r["lane"]+":"+r["case_id"] for r in cases}]
    capture_evidence=review.get("capture_evidence") or {}
    capture_proof=(capture=="CAPTURED" and capture_evidence.get("input_sha256")==source and
                   capture_evidence.get("capture_origin")=="LOCAL_PLAYWRIGHT_CHROMIUM" and
                   capture_evidence.get("execute_scripts") is True and bool(capture_evidence.get("browser_version")) and
                   capture_evidence.get("viewport")==dict(zip(("width","height"),session["policy"]["viewport"])))
    other_pending=[c["id"] for c in review.get("checks",[]) if c["status"]=="UNOBSERVED" and
                   c["lane"] in ("FIXED_SUITE","ROLE_ACCEPTANCE") and
                   c["id"] not in {r["lane"]+":"+r["case_id"] for r in cases}]
    if counts.get("FAIL") or other_failures:gate=FAIL
    elif not cases:gate=EMPTY
    elif (not accepted or not capture_proof or other_pending or not review.get("script_execution_authorized")
          or counts.get("PASS",0)!=len(cases)):gate=PENDING
    else:gate=PASS
    return _seal({"schema":SCHEMA+".scope","session_sha256":session["session_sha256"],"source_sha256":source,
                  "capture_status":capture,"capture_evidence":review.get("capture_evidence"),"capture_proof_complete":bool(capture_proof),
                  "cases":cases,"counts":{k:counts.get(k,0) for k in ("PASS","FAIL","UNOBSERVED")},
                  "other_observed_failures":other_failures,"other_declared_unobserved":other_pending,"browser_gate":gate,"exit_code":EXIT_CODES[gate],
                  "product_release_gate":"INCOMPLETE_PRODUCT_VERIFICATION",
                  "boundary":"Exact declared workflows at the recorded viewport(s); does not certify all application behavior, backend policy or visual quality."},"browser_scope_sha256")

def recheck_browser(session,html,*,trusted_source_sha256,role_mapping=None,executable_path=None,
                    observation_provider=None,design_provider=None):
    """Replay the exact accepted source under the same independent oracles.

    A fresh session can also be supplied before its first candidate. For an
    accepted revision, both source and any established role bindings must match.
    The original session remains unchanged. Its prior non-browser evidence is
    not replayed as new evidence: independent providers must be supplied again
    if the caller needs them. A fresh result can be continued by the host.
    """
    _validate(session);source=_sha(html)
    if trusted_source_sha256!=source:raise ValueError("Exact candidate SHA-256 must be explicitly authorized")
    idx=session["accepted_index"]
    prior=session["attempts"][idx] if idx is not None else None
    if prior is not None and prior["source_sha256"]!=source:raise ValueError("Recheck only the exact accepted mock; use normal refinement for a changed candidate")
    role_suite=session.get("role_suite")
    if role_suite:
        if role_mapping is None:raise ValueError("Independent exact-source semantic role mapping required")
        bound=bind_role_suite(html,role_suite,role_mapping)
        if prior is not None:
            old=prior["review"]["role_suite"]["binding"]
            # Do not exchange existing observations for unrelated controls
            # when retrying a previously unavailable browser.
            for cid,roles in old["rows"].items():
                for role,row in roles.items():
                    if row["status"]=="BOUND":
                        new=bound["rows"].get(cid,{}).get(role,{})
                        if new.get("status")!="BOUND" or new.get("selector")!=row["selector"]:
                            raise ValueError("Recheck cannot change established role binding")
    elif role_mapping is not None:raise ValueError("No role suite to bind")
    policy={**session["policy"],"capture_browser":True}
    fresh=prepare_refinement(plan=session["plan"],suite=session["suite"],policy=policy,
                             role_cases=(role_suite or {}).get("cases",[]),goal_resolution=session.get("goal_resolution"))
    request=next_refinement_request(fresh)
    fresh=submit_refinement(fresh,html,request_sha256=request["request_sha256"],
        execution_authorizer=lambda digest,source_text:digest==trusted_source_sha256,
        executable_path=executable_path,role_binding_provider=(lambda task:deepcopy(role_mapping)) if role_suite else None,
        observation_provider=observation_provider,design_provider=design_provider)
    scope=browser_scope_report(fresh)
    # Record missing previously observed lanes distinctly. Never present a
    # browser-only retry as if every old independent semantic receipt survived.
    old_checks={c["id"] for c in prior["review"]["checks"] if c["status"] in ("PASS","FAIL")} if prior else set()
    new_checks={c["id"] for c in fresh["attempts"][0]["review"]["checks"] if c["status"] in ("PASS","FAIL")}
    return _seal({"schema":SCHEMA+".recheck","prior_session_sha256":session["session_sha256"],
                  "prior_source_sha256":prior["source_sha256"] if prior else None,"source_sha256":source,
                  "fresh_session":fresh,"browser_scope":scope,"qualification":qualification_report(fresh),
                  "next_request":next_refinement_request(fresh),"prior_observations_not_reestablished":sorted(old_checks-new_checks),
                  "boundary":"Independent requalification, not a replacement of the original history; only new exact-source observations are used."},"browser_recheck_sha256")
