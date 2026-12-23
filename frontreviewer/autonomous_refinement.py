"""Bounded generate -> independent review -> repair -> regression decision loop.

The generator/refiner is an injected host (e.g. GPT). It supplies HTML ONLY.
The immutable original plan, fixed independent suite, review engine, optional
independent observation adapters and acceptance policy are separate. No
provider API calls, network access or real backend operations are implicit.
"""
from __future__ import annotations

from collections import Counter,defaultdict
from copy import deepcopy

from .functional_gap_verification import _check,_seal,_sha,_digest
from .html_extractor import Document,subject,_is_control
from .html_review import review_html
from .browser_capture import capture_html
from .specification_completion import generation_handoff,build_specification_prompt,complete_specification
from .refinement_suite import make_refinement_suite,check_suite,evaluate_suite
from .counterexample_design_projection import review_design_projection
from .sparse_goal import check_sparse_goals,sparse_goal_guidance
from .role_acceptance import make_role_suite,check_role_suite,make_role_binding_task,evaluate_role_suite

SCHEMA="frontreviewer.autonomous-refinement/0.1"
MAX_ROUNDS=8
MAX_HTML=2*1024*1024
SOURCE_PROPERTIES={"id_integrity","reference_integrity","source_name"}
UNRESOLVED="UNOBSERVED"
POLICY_KEYS={"max_repairs","max_rejections","capture_browser","viewport","dependency_parser"}
DEFAULT_POLICY={"max_repairs":4,"max_rejections":2,"capture_browser":False,
                "viewport":[1280,800],"dependency_parser":"off"}

def _policy(policy):
    if policy is None:policy={}
    if not isinstance(policy,dict) or not set(policy)<=POLICY_KEYS:raise ValueError("Unknown refinement policy")
    p={**DEFAULT_POLICY,**deepcopy(policy)}
    if (type(p["max_repairs"]) is not int or not 0<=p["max_repairs"]<=MAX_ROUNDS or
        type(p["max_rejections"]) is not int or not 1<=p["max_rejections"]<=MAX_ROUNDS or
        type(p["capture_browser"]) is not bool or not isinstance(p["viewport"],list) or len(p["viewport"])!=2 or
        any(type(x) is not int or not 240<=x<=4096 for x in p["viewport"]) or
        p["dependency_parser"] not in ("auto","node_internal","off")):
        raise ValueError("Invalid bounded refinement policy")
    return p

def _html(html):
    if not isinstance(html,str) or not html.strip() or len(html.encode("utf-8"))>MAX_HTML:
        raise ValueError("Nonempty bounded standalone HTML required")
    return html

def prepare_refinement(brief=None,*,plan=None,cases=(),suite=None,policy=None,role_cases=(),goal_resolution=None):
    """Freeze original task and independent expectations before generation."""
    if plan is None:plan=complete_specification(brief)
    elif brief is not None and brief!=plan.get("brief"):raise ValueError("Original brief mismatch")
    h=generation_handoff(plan)
    if h["original_brief"] is None:raise ValueError("Original brief required")
    if suite is not None and cases:raise ValueError("Supply cases or fixed suite")
    if suite is None:suite=make_refinement_suite(plan,list(cases))
    else:check_suite(plan,suite)
    extension={}
    if role_cases:extension["role_suite"]=make_role_suite(plan,list(role_cases))
    if goal_resolution is not None:
        check_sparse_goals(plan,goal_resolution);extension["goal_resolution"]=deepcopy(goal_resolution)
    return _seal({"schema":SCHEMA,"plan":deepcopy(plan),"suite":deepcopy(suite),"policy":_policy(policy),**extension,
                  "attempts":[],"accepted_index":None,"stop_reason":None,"consecutive_rejections":0,
                  "release_gate":"INCOMPLETE_PRODUCT_VERIFICATION","boundary":"Host generates HTML; this orchestrator accepts only evidenced progress under a fixed local suite and preserved coverage. It never claims production completeness."},"session_sha256")

def _validate(session):
    _check(session,"session_sha256")
    if session.get("schema")!=SCHEMA or session["policy"]!=_policy(session["policy"]) or len(session["attempts"])>MAX_ROUNDS+1:
        raise ValueError("Invalid refinement session")
    check_suite(session["plan"],session["suite"])
    if "role_suite" in session:check_role_suite(session["plan"],session["role_suite"])
    if "goal_resolution" in session:check_sparse_goals(session["plan"],session["goal_resolution"])
    accepted=None
    for i,a in enumerate(session["attempts"]):
        if a["number"]!=i or _sha(a["html"])!=a["source_sha256"]:
            raise ValueError("Invalid candidate history")
        _check(a["review"],"review_sha256")
        _check(a["review"]["suite"],"suite_report_sha256")
        if a["review"]["source_sha256"]!=a["source_sha256"] or a["review"]["suite"]["source_sha256"]!=a["source_sha256"] or a["review"]["suite"]["suite_sha256"]!=session["suite"]["suite_sha256"]:
            raise ValueError("Candidate review belongs to another source or suite")
        if "role_suite" in session:
            r=a["review"].get("role_suite")
            _check(r,"role_report_sha256");_check(r["binding"],"role_binding_sha256")
            if (r["source_sha256"]!=a["source_sha256"] or r["binding"]["source_sha256"]!=a["source_sha256"] or
                r["role_suite_sha256"]!=session["role_suite"]["role_suite_sha256"] or r["binding"]["role_suite_sha256"]!=r["role_suite_sha256"]):
                raise ValueError("Role report belongs to another source or suite")
        if a["parent_sha256"]!=(session["attempts"][accepted]["source_sha256"] if accepted is not None else None):
            raise ValueError("Candidate parent did not match accepted source")
        expected=None if accepted is None else _compare(session["attempts"][accepted]["review"],a["review"])
        if a["comparison"]!=expected or a["accepted"]!=(expected is None or expected["accept"]):
            raise ValueError("Refinement transition does not reproduce")
        if a["accepted"]:accepted=i
    if accepted!=session["accepted_index"]:raise ValueError("Accepted revision history mismatch")

def _node_keys(html):
    doc=Document(html)
    if doc.truncated:raise ValueError("Incomplete source identity inventory")
    nodes=[n for n in doc.nodes if not doc.in_inert(n)]
    ids=Counter(n.attrs.get("id") for n in nodes if n.attrs.get("id"))
    markers=Counter((k,n.attrs[k]) for n in nodes for k in ("data-action","data-field","data-review-id") if n.attrs.get(k))
    by={};surfaces={}
    for n in nodes:
        uid=n.attrs.get("id")
        if uid and ids[uid]==1:key="id:"+uid
        else:
            stable=next(((k,n.attrs[k]) for k in ("data-review-id","data-action","data-field") if n.attrs.get(k) and markers[(k,n.attrs[k])]==1),None)
            key="marker:"+stable[0]+":"+stable[1] if stable else "path:"+n.path
        by[subject(n)]=key
        if _is_control(n) and not doc.hidden_markup(n):
            surfaces[key]={"selector":n.path,"tag":n.tag,"role":n.attrs.get("role"),"type":n.attrs.get("type"),
                           "declared_contract":{k:n.attrs[k] for k in ("name","data-action","data-field","required","aria-required","min","max","step","minlength","maxlength","pattern","multiple","readonly","href") if k in n.attrs},
                           "enabled_markup":not ("disabled" in n.attrs or n.attrs.get("aria-disabled")=="true" or
                               any(x.tag=="fieldset" and "disabled" in x.attrs for x in doc.ancestors(n)))}
    return by,surfaces

def _row(key,lane,status,detail,*,fingerprint=None):
    return {"id":lane+":"+key,"lane":lane,"status":status,"fingerprint":fingerprint or _digest([lane,key]),"detail":detail}

def _audit_rows(audit,keys,*,lane,allowed=None,probe_ids=None):
    rows=[]
    for r in audit["requirements"]:
        if allowed is not None and r["property"] not in allowed:continue
        if probe_ids is not None and not set(r["probe_ids"])&probe_ids:continue
        key=keys.get(r["subject"])
        if key is None:continue
        status={"pass":"PASS","mismatch":"FAIL"}.get(r["status"],UNRESOLVED)
        rows.append(_row(key+":"+r["property"],lane,status,
                         {"property":r["property"],"subject":r["subject"],"identity":key,"expected":r["expected"],
                          "observed":r["observed"],"rationale":r["proof"].get("rationale") if isinstance(r.get("proof"),dict) else None,
                          "original_status":r["status"]},
                         fingerprint=_digest([lane,key,r["property"],r["expected"]])))
    return rows

def _verified_rows(report,evidence):
    rows=[]
    for lane,key,contracts_key,pass_status,fail_status in (
        ("FUNCTIONAL","functional_gap_verification","functional_contracts","VERIFIED_SCENARIO","OBSERVED_FUNCTIONAL_GAP"),
        ("INVARIANT","functional_invariants","invariant_contracts","VERIFIED_INVARIANT_SCENARIO","OBSERVED_INVARIANT_VIOLATION")):
        r=report[key];contracts={b["case_id"]:b for b in evidence.get(contracts_key,[])}
        repairs={x["case_id"]:x for x in r["repair_candidates"]}
        for c in r["cases"]:
            b=contracts.get(c["id"])
            # Keep only cases with a frozen host interpretation, including
            # unresolved outcomes so that loss of evidence remains visible.
            if b is None:continue
            interpretation=b.get("applicability") or {}
            fp=_digest([lane,c["id"],interpretation.get("decision"),b.get("checks"),b.get("roles"),b.get("policy"),b.get("kind")])
            status="PASS" if c["status"]==pass_status else "FAIL" if c["status"]==fail_status else UNRESOLVED
            rows.append(_row(c["id"],lane,status,{"original_status":c["status"],"owner":c.get("owner"),
                 "capability":c.get("capability") or c.get("kind"),"repair":repairs.get(c["id"]),
                 "observations":c.get("observations",c.get("trials",[]))},fingerprint=fp))
    return rows

def _review(session,html,*,execution_authorizer=None,executable_path=None,observation_provider=None,design_provider=None,role_binding_provider=None):
    plan=session["plan"];p=session["policy"];viewport=tuple(p["viewport"]);h=_sha(html)
    authorized=execution_authorizer is not None and execution_authorizer(h,html) is True
    capture=None
    if p["capture_browser"]:
        capture=capture_html(html,viewport=viewport,executable_path=executable_path,execute_scripts=authorized,interactive=authorized)
    # Original task/evidence stays frozen in plan; generated source must not
    # replace the original semantic interpretation or establish product facts.
    kwargs={"capture":capture,"dependency_parser":p["dependency_parser"]}
    base=review_html(html,**kwargs)
    evidence={}
    if observation_provider is not None:
        # This separately trusted host binds observations to each fresh
        # candidate. Never let generator submit expected values or receipts.
        evidence=observation_provider({"source_sha256":h,"html":html,"review":deepcopy(base),"original_plan_sha256":plan["plan_sha256"]})
        allowed={"functional_contracts","functional_trials","invariant_semantic_obligations","invariant_contracts","invariant_trials","functional_binding_snapshots"}
        if not isinstance(evidence,dict) or not set(evidence)<=allowed or any(not isinstance(v,(tuple,list)) for v in evidence.values()):
            raise ValueError("Invalid independent observation adapter output")
        # Local browser receipts are admitted only after exact-source opt-in.
        if not authorized and (any(t.get("execution_level")=="LOCAL_BROWSER_UI" for t in evidence.get("functional_trials",[]))
                               or any(t.get("level")=="LOCAL_BROWSER_UI" for t in evidence.get("invariant_trials",[]))):
            raise ValueError("Local script observations require exact-candidate authorization")
        base=review_html(html,**kwargs,**evidence)
    keys,surfaces=_node_keys(html)
    controls={keys[c["subject"]]:c for c in base["source_inventory"]["controls"] if c["subject"] in keys}
    for key,s in surfaces.items():
        c=controls.get(key,{})
        s["name_candidate"]=c.get("name_candidate","")
    source_audit=base["source_audit"] or base["selected_audit"]
    rows=_audit_rows(source_audit,keys,lane="MARKUP",allowed=SOURCE_PROPERTIES)
    if capture and capture["status"]=="CAPTURED":
        rendered_keys,rendered_surfaces=_node_keys(capture["dom"])
        rendered_controls={rendered_keys[c["subject"]]:c for c in base["rendered_inventory"]["controls"] if c["subject"] in rendered_keys}
        # Keep visible rendered controls as a separate preservation lane.
        # Measurements speak to the captured viewport, not every viewport.
        for key,s in rendered_surfaces.items():
            m=capture["measurements"].get(s["selector"])
            if not m:continue
            rect=m.get("rect",{})
            if (m.get("display")=="none" or m.get("visibility") in ("hidden","collapse") or
                m.get("opacity")=="0" or not rect.get("width",0)>0 or not rect.get("height",0)>0):continue
            surfaces["rendered:"+key]={**s,"name_candidate":rendered_controls.get(key,{}).get("name_candidate",""),
                                     "enabled_markup":s["enabled_markup"] and m.get("disabled") is not True}
        # Runtime audit rows only when linked to an actual runtime probe;
        # ordinary markup checks on a DOM snapshot are not interaction passes.
        runtime_ids={x["id"] for x in capture["runtime_probes"] if x["status"]=="observed"}
        rows.extend(_audit_rows(base["selected_audit"],rendered_keys,lane="RUNTIME_AUDIT",probe_ids=runtime_ids))
        for t in capture.get("native_validity",{}).get("trials",[]):
            key=rendered_keys.get(t["subject"])
            if key:
                vector=t["evidence"]["vector"]
                rows.append(_row(key+":"+_digest(vector)[:16],"NATIVE_VALIDITY",
                     {"pass":"PASS","mismatch":"FAIL"}.get(t["status"],UNRESOLVED),
                     {"selector":t["evidence"]["selector"],"vector":vector,"evidence":t["evidence"]}))
    rows.extend(_verified_rows(base,evidence))
    suite=evaluate_suite(html,session["suite"],authorized=authorized,executable_path=executable_path,viewport=viewport)
    for c in suite["cases"]:
        rows.append(_row(c["id"],"FIXED_SUITE",c["status"],c,fingerprint=_digest([session["suite"]["suite_sha256"],c["id"]])))
    role_report=None
    if "role_suite" in session:
        semantic_suite=session["role_suite"]
        task=make_role_binding_task(html,semantic_suite)
        mapping=role_binding_provider(deepcopy(task)) if role_binding_provider is not None else None
        role_report=evaluate_role_suite(html,semantic_suite,mapping,authorized=authorized,executable_path=executable_path,viewport=viewport)
        for c in role_report["cases"]:
            rows.append(_row(c["id"],"ROLE_ACCEPTANCE",c["status"],c,fingerprint=_digest([semantic_suite["role_suite_sha256"],c["id"]])))
    projection=None
    if design_provider is not None and plan.get("counterexample_discovery"):
        from .counterexample_design_projection import make_design_projection_task
        task=make_design_projection_task(plan["counterexample_discovery"],html,source_kind="HTML_SOURCE")
        mapping=design_provider(deepcopy(task))
        if mapping is not None:
            projection=review_design_projection(plan["counterexample_discovery"],html,mapping,source_kind="HTML_SOURCE")
            applicable={d["id"] for d in plan["applicability"]["decisions"] if d["decision"]=="REQUIRED_DISTINCTION"}
            for r in projection["rows"]:
                if r["case_id"] not in applicable:continue
                status={"DECLARED_PROJECTION_CONTRAST":"FAIL","BOUND_INFORMATION_SEPARATES_MODEL":"PASS"}.get(r["status"],UNRESOLVED)
                rows.append(_row(r["case_id"],"DESIGN_PROJECTION",status,{"original_status":r["status"],"proposal":r["proposal"],
                    "bound_fields":r["bound_fields"],"candidate_extensions":r["candidate_extensions"],
                    "boundary":"Host-declared finite design contrast/separation only; not observed behavior."}))
    by={r["id"]:r for r in rows}
    if len(by)!=len(rows):raise ValueError("Duplicate refinement evaluation identity")
    covered_targets={t for c in session["suite"]["cases"] for t in c["target_ids"]}
    if "role_suite" in session:covered_targets.update(t for c in session["role_suite"]["cases"] for t in c["target_ids"])
    required={r["id"] for r in plan.get("applicability",{}).get("decisions",[]) if r["decision"]=="REQUIRED_DISTINCTION"}
    coverage=plan.get("functional_closure",{}).get("task_coverage",{})
    pending={"browser_requested_unavailable":int(p["capture_browser"] and (capture is None or capture["status"]!="CAPTURED")),
             "original_unparsed_units":coverage.get("unparsed_units",0)+coverage.get("omitted_units",0),
             "original_unmodeled_contexts":len(plan.get("counterexample_discovery",{}).get("contexts_without_model",[])),
             "original_required_targets_without_suite_link":len(required-covered_targets),
             "original_applicability":len(plan.get("applicability",{}).get("research_queue",[])),
             "unresolved_checks":sum(r["status"]==UNRESOLVED for r in rows),
             "source_probe_plan":len(base["probe_plan"]),
             "functional_unverified_cases":sum(c["status"] not in ("VERIFIED_SCENARIO","OBSERVED_FUNCTIONAL_GAP","NOT_APPLICABLE_TO_MOCK") for c in base["functional_gap_verification"]["cases"]),
             "invariant_unverified_cases":sum(c["status"] not in ("VERIFIED_INVARIANT_SCENARIO","OBSERVED_INVARIANT_VIOLATION","NOT_APPLICABLE_TO_MOCK") for c in base["functional_invariants"]["cases"]),
             "omitted_verification_cases":base["functional_gap_verification"]["omitted_cases"]+base["functional_invariants"]["omitted_cases"]}
    if "goal_resolution" in session:
        pending["provisional_goal_interpretations"]=len(session["goal_resolution"]["hypotheses"])
    # Preserve meaningful provenance compactly; full source-specific raw trials
    # remain in independent adapter packets and fixed suite receipts.
    return _seal({"schema":SCHEMA+".review","source_sha256":h,"checks":rows,"surfaces":surfaces,
                  "counts":dict(Counter(r["status"] for r in rows)),"pending":pending,
                  "capture_status":capture["status"] if capture else "NOT_REQUESTED",
                  **({"capture_evidence":{k:capture[k] for k in ("input_sha256","dom_sha256","browser_version","capture_origin","viewport","execute_scripts","interactive","reason") if k in capture}} if capture else {}),
                  "scripts_present":bool(base["source_inventory"]["scripts"]),"script_execution_authorized":authorized,
                  "suite":suite,**({"role_suite":role_report} if role_report is not None else {}),"projection":projection,"observation_evidence":evidence,
                  "boundary":"MARKUP is a source diagnostic; DESIGN_PROJECTION a declared finite model contrast; fixed and observed runtime cases cover only exact tested local paths. Missing evidence is unknown."},"review_sha256")

def _compare(previous,current):
    old={x["id"]:x for x in previous["checks"]};new={x["id"]:x for x in current["checks"]}
    regressions=[];lost=[];changed=[];resolved=[];new_failures=[]
    for key,r in old.items():
        if r["status"] not in ("PASS","FAIL"):continue
        after=new.get(key)
        if after is None or after["status"]==UNRESOLVED:lost.append(key);continue
        if after["fingerprint"]!=r["fingerprint"]:changed.append(key);continue
        if r["status"]=="PASS" and after["status"]!="PASS":regressions.append(key)
        elif r["status"]=="FAIL" and after["status"]=="PASS":resolved.append(key)
    for key,r in new.items():
        if r["status"]=="FAIL" and (key not in old or old[key]["status"]!="FAIL"):
            new_failures.append(key)
    # A previously observed semantic role cannot silently rebind to a
    # different existing surface to make the same relational test pass.
    prior_role_rows=(previous.get("role_suite") or {}).get("binding",{}).get("rows",{})
    next_role_rows=(current.get("role_suite") or {}).get("binding",{}).get("rows",{})
    for case_id,roles in prior_role_rows.items():
        if old.get("ROLE_ACCEPTANCE:"+case_id,{}).get("status") not in ("PASS","FAIL"):continue
        for role,binding in roles.items():
            if binding["status"]!="BOUND":continue
            new_binding=next_role_rows.get(case_id,{}).get(role,{})
            if new_binding.get("status")!="BOUND" or new_binding.get("selector")!=binding["selector"]:
                changed.append("ROLE_ACCEPTANCE:"+case_id+":"+role)
    surface_losses=[]
    if previous["capture_status"]=="CAPTURED" and current["capture_status"]!="CAPTURED":
        lost.append("BROWSER_CAPTURE_SCOPE")
    if previous["capture_status"]=="CAPTURED" and previous["script_execution_authorized"] and not current["script_execution_authorized"]:
        lost.append("BROWSER_SCRIPT_EXECUTION_SCOPE")
    for key,s in previous["surfaces"].items():
        t=current["surfaces"].get(key)
        if t is None:surface_losses.append({"identity":key,"reason":"REMOVED_OR_HIDDEN"})
        elif any(s[k]!=t[k] for k in ("tag","role","type")) or s["enabled_markup"] and not t["enabled_markup"]:
            surface_losses.append({"identity":key,"reason":"CONTROL_KIND_OR_REACHABILITY_CHANGED"})
        elif s["name_candidate"] and not t["name_candidate"]:
            surface_losses.append({"identity":key,"reason":"NAME_LOST"})
        elif s["name_candidate"] and s["name_candidate"]!=t["name_candidate"]:
            surface_losses.append({"identity":key,"reason":"CONTROL_NAME_OR_IDENTITY_CHANGED"})
        elif any(t.get("declared_contract",{}).get(k)!=v for k,v in s.get("declared_contract",{}).items()):
            surface_losses.append({"identity":key,"reason":"EXISTING_DECLARED_CONTROL_CONTRACT_CHANGED"})
    added_surfaces=sorted(set(current["surfaces"])-set(previous["surfaces"]))
    # A markup-only repair is not a license to add unrelated functionality.
    # An actual observed functional or declared design resolution may need a
    # new control, so retain that as an observed change rather than ban it.
    unauthorized_additions=added_surfaces if resolved and all(old[k]["lane"]=="MARKUP" for k in resolved) else []
    reasons={"regressions":sorted(regressions),"lost_observations":sorted(lost),"changed_expectations":sorted(changed),
             "new_failures":sorted(new_failures),"surface_losses":surface_losses,"unsupported_control_additions":unauthorized_additions,"added_surfaces":added_surfaces,"resolved":sorted(resolved)}
    return {**reasons,"accept":bool(resolved) and not any(reasons[k] for k in ("regressions","lost_observations","changed_expectations","new_failures","surface_losses","unsupported_control_additions"))}

def next_refinement_request(session):
    _validate(session)
    if session["stop_reason"] is not None:return None
    accepted=session["accepted_index"]
    # Expose interface binding selectors, not independent expected values or
    # hidden test vectors in the initial generation request.
    selectors=sorted({c["selector"] for c in session["suite"]["cases"] if c["kind"]=="SOURCE_PRESENCE"}|
        {s["selector"] for c in session["suite"]["cases"] if c["kind"]=="WORKFLOW" for s in c["steps"]}|
        {s["value_selector"] for c in session["suite"]["cases"] if c["kind"]=="WORKFLOW" for s in c["steps"] if "value_selector" in s})
    body={"schema":SCHEMA+".request","session_sha256":session["session_sha256"],"phase":"GENERATE" if accepted is None else "REPAIR",
          "attempt":len(session["attempts"]),"original_brief":session["plan"]["brief"],
          "generation_prompt":build_specification_prompt(session["plan"])["prompt"],
          "binding_selectors":selectors,"parent_sha256":None,"html":None,"findings":[],"preserve":[],"last_rejection":None,
          "instructions":["Return standalone HTML only. Use inline local assets and mock data; never invoke a real backend or send private data to external services.",
                          "Use the frozen original brief and applicability decisions. Do not implement refuted derivations, invent domain policy, alter test definitions, or claim verified product operation.",
                          "Repair only evidenced gaps or declared design contrasts; preserve previously passing behavior, existing control identities and independent state." ]}
    if "goal_resolution" in session:
        body["generation_prompt"]+="\n"+sparse_goal_guidance(session["plan"],session["goal_resolution"])
    if accepted is not None:
        prev=session["attempts"][accepted];rows=prev["review"]["checks"]
        body.update(parent_sha256=prev["source_sha256"],html=prev["html"])
        for r in rows:
            if r["status"]=="FAIL":
                detail=deepcopy(r["detail"])
                # For fixed suites expose failing scenario intent/roles, not
                # the raw private expected values, test vector or source hash.
                if r["lane"]=="FIXED_SUITE":
                    detail={k:detail[k] for k in ("intent","kind","failed_roles","reason") if k in detail}
                    case=next(c for c in session["suite"]["cases"] if c["id"]==r["detail"]["id"])
                    if case["kind"]=="WORKFLOW":
                        detail["failed_measurements"]={k:case["checks"][k]["measurement"] for k in detail.get("failed_roles",[]) if k in case["checks"]}
                    else:
                        detail["selector"]=case["selector"]
                        detail["observed_count"]=r["detail"]["observed"]["count"]
                elif r["lane"]=="ROLE_ACCEPTANCE":
                    case=next(c for c in session["role_suite"]["cases"] if c["id"]==detail["id"])
                    detail={k:detail[k] for k in ("intent","kind","reason","level") if k in detail}
                    if case["kind"]=="SOURCE_ROLE":
                        detail["missing_role_intent"]=next(iter(case["surfaces"].values()))["intent"]
                    else:
                        detail["failed_measurements"]=[x["measurement"] for x in case["effects"]
                            if x["id"] in r["detail"].get("failed_relations",[])]
                body["findings"].append({"id":r["id"],"lane":r["lane"],"detail":detail})
            elif r["status"]=="PASS":body["preserve"].append({"id":r["id"],"lane":r["lane"]})
        if session["attempts"] and not session["attempts"][-1]["accepted"]:
            body["last_rejection"]=session["attempts"][-1]["comparison"]
        body["protected_controls"]=deepcopy(prev["review"]["surfaces"])
    return _seal(body,"request_sha256")

def submit_refinement(session,html,*,request_sha256,execution_authorizer=None,executable_path=None,observation_provider=None,design_provider=None,role_binding_provider=None):
    """Review exact candidate; atomically retain last accepted source on refusal."""
    request=next_refinement_request(session)
    if request is None or request["request_sha256"]!=request_sha256:raise ValueError("Stale, foreign or stopped refinement request")
    html=_html(html);h=_sha(html);index=len(session["attempts"])
    body={k:deepcopy(v) for k,v in session.items() if k!="session_sha256"}
    if any(a["source_sha256"]==h for a in session["attempts"]):
        body["stop_reason"]="REPEATED_CANDIDATE"
        return _seal(body,"session_sha256")
    result=_review(session,html,execution_authorizer=execution_authorizer,executable_path=executable_path,
                   observation_provider=observation_provider,design_provider=design_provider,role_binding_provider=role_binding_provider)
    prior=session["accepted_index"]
    comparison=None if prior is None else _compare(session["attempts"][prior]["review"],result)
    accepted=prior is None or comparison["accept"]
    body["attempts"].append({"number":index,"parent_sha256":request["parent_sha256"],"request_sha256":request_sha256,
                             "source_sha256":h,"html":html,"review":result,"comparison":comparison,"accepted":accepted})
    if accepted:
        body["accepted_index"]=index;body["consecutive_rejections"]=0
        fail=result["counts"].get("FAIL",0)
        if not fail:
            unresolved=any(result["pending"].values()) or not (session["suite"]["cases"] or session.get("role_suite",{}).get("cases")) or (result["scripts_present"] and not result["script_execution_authorized"])
            body["stop_reason"]="AWAITING_EVIDENCE" if unresolved else "NO_ACTIONABLE_GAPS_IN_TESTED_SCOPE"
    else:
        body["consecutive_rejections"]+=1
        if body["consecutive_rejections"]>=session["policy"]["max_rejections"]:body["stop_reason"]="REJECTION_BUDGET"
    if body["stop_reason"] is None and index>=session["policy"]["max_repairs"]:body["stop_reason"]="REPAIR_BUDGET"
    return _seal(body,"session_sha256")

def run_refinement(session,*,generator,refiner=None,execution_authorizer=None,executable_path=None,observation_provider=None,design_provider=None,role_binding_provider=None):
    """Bounded callback orchestration; the independent reviewer is built-in.

    Callback failures return the last accepted session (no assertion of
    completion). Resume via explicit requests/submissions if needed.
    """
    _validate(session)
    while (request:=next_refinement_request(session)) is not None:
        callback=generator if request["phase"]=="GENERATE" else refiner or generator
        try:html=callback(deepcopy(request))
        except Exception:
            body={k:deepcopy(v) for k,v in session.items() if k!="session_sha256"};body["stop_reason"]="GENERATOR_UNAVAILABLE"
            return _seal(body,"session_sha256")
        try:
            session=submit_refinement(session,html,request_sha256=request["request_sha256"],execution_authorizer=execution_authorizer,
                                      executable_path=executable_path,observation_provider=observation_provider,design_provider=design_provider,role_binding_provider=role_binding_provider)
        except Exception as exc:
            # A malformed candidate or unavailable verifier cannot overwrite
            # the last accepted revision. Explicit step API still raises.
            body={k:deepcopy(v) for k,v in session.items() if k!="session_sha256"}
            body["stop_reason"]="CANDIDATE_REVIEW_FAILED";body["stop_detail"]=type(exc).__name__
            return _seal(body,"session_sha256")
    return session

def refinement_result(session):
    _validate(session)
    index=session["accepted_index"];accepted=session["attempts"][index] if index is not None else None
    return {"schema":SCHEMA+".result","session_sha256":session["session_sha256"],"stop_reason":session["stop_reason"],"stop_detail":session.get("stop_detail"),
            "accepted_source_sha256":accepted["source_sha256"] if accepted else None,"html":accepted["html"] if accepted else None,
            "attempts":len(session["attempts"]),"accepted_revisions":sum(a["accepted"] for a in session["attempts"]),
            "rejected_revisions":sum(not a["accepted"] for a in session["attempts"]),
            "final_check_counts":accepted["review"]["counts"] if accepted else {},
            "remaining_findings":[r for r in accepted["review"]["checks"] if r["status"]=="FAIL"] if accepted else [],
            "pending":accepted["review"]["pending"] if accepted else {},
            "release_gate":"INCOMPLETE_PRODUCT_VERIFICATION",
            "boundary":"Best accepted source within explicit bounded checks only; no claim of complete user intent, visual quality, production behavior or release readiness."}
