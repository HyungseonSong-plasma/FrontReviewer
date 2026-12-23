"""Review an HTML file directly; keep authored intent and observations distinct."""
from __future__ import annotations
import argparse,json
from pathlib import Path
from .html_extractor import extract_html,sha,HTML_RULES
from .browser_capture import capture_html,SCHEMA as CAPTURE_SCHEMA
from .observation_gate import evaluate_observations
from .benchmark_runner import preview_roster
from .reasoning import RULES

SCHEMA="frontreviewer.html-review/0.1"
METHODS={
    "selection_target":"sample noninteractive row hit points in fresh contexts",
    "keyboard_selection":"exercise selection using keyboard and check resulting state and focus",
    "nested_action_isolation":"probe nested controls against task-defined effect",
    "focus_restoration":"observe linked overlay opening, dismissal and resulting focus",
    "control_reachability":"measure reachability across viewports and scrolling",
}

def _subject_index(inventory):
    index={}
    for r in inventory["facts"]:
        index[r["fact"][0]]=r["evidence"]["selector"]
    for k in ("controls","regions","contexts","forms","selectable_rows","overlays"):
        for r in inventory[k]:index[r["subject"]]=r["selector"]
    return index

def _check_capture(html,capture):
    if not isinstance(capture,dict) or capture.get("schema")!=CAPTURE_SCHEMA or capture.get("input_sha256")!=sha(html):
        raise ValueError("Capture must be bound to exact input HTML")
    if capture.get("status") not in {"CAPTURED","UNAVAILABLE"}:raise ValueError("Unknown capture status")
    if not all(isinstance(capture.get(k,[]),list) for k in ("runtime_facts","runtime_probes")):raise ValueError("Invalid capture packet")
    if capture["status"]=="UNAVAILABLE":
        if any(capture.get(k) for k in ("dom","measurements","runtime_facts","runtime_probes","native_validity")):raise ValueError("Unavailable capture cannot contain observations")
        return None
    dom=capture.get("dom")
    if not isinstance(dom,str) or sha(dom)!=capture.get("dom_sha256"):raise ValueError("DOM digest mismatch")
    measurements=capture.get("measurements",{})
    if not isinstance(measurements,dict):raise ValueError("Invalid measurements")
    inventory=extract_html(dom,source_kind="RENDERED_DOM",measurements=measurements)
    subjects=_subject_index(inventory)
    for r in capture.get("runtime_facts",[])+capture.get("runtime_probes",[]):
        if not isinstance(r,dict):raise ValueError("Invalid runtime entry")
        f=r.get("fact")
        if f is not None:
            if not isinstance(f,list) or len(f)!=3 or not all(isinstance(v,str) and v for v in f):raise ValueError("Invalid runtime fact")
            subject=f[0]
        else:subject=r.get("subject")
        e=r.get("evidence")
        if not isinstance(subject,str) or subject not in subjects or not isinstance(e,dict) or e.get("source_sha256")!=capture["dom_sha256"]:
            raise ValueError("Runtime entry must reference a subject and exact DOM digest")
        if e.get("selector")!=subjects[subject]:raise ValueError("Runtime entry must reference its DOM selector")
    if "native_validity" in capture:
        from .native_validity import candidates
        from collections import Counter
        session=capture["native_validity"]
        if not isinstance(session,dict) or not isinstance(session.get("trials"),list):raise ValueError("Invalid native validity packet")
        known={c["id"]:c for c in candidates(inventory)}
        seen=set()
        for t in session["trials"]:
            if not isinstance(t,dict) or not isinstance(t.get("id"),str) or t["id"] not in known or t["id"] in seen:raise ValueError("Unknown or duplicate native trial")
            seen.add(t["id"]);c=known[t["id"]];e=t.get("evidence")
            if t.get("status") not in {"pass","mismatch","unobserved"} or t.get("subject")!=c["subject"] or t.get("property")!="native_validity" or not isinstance(e,dict) or e.get("source_sha256")!=c["source_sha256"] or e.get("selector")!=c["selector"] or e.get("vector")!=c["vector"]:raise ValueError("Native trial identity or evidence mismatch")
            if t["status"] in {"pass","mismatch"}:
                after=e.get("after",{})
                flag=after.get(c["vector"]["expected_validity_flag"]) if isinstance(after,dict) else None
                if e.get("test_value_accepted") is not True or type(flag) is not bool or type(after.get("valid")) is not bool or (t["status"]=="pass")!=(flag and after["valid"] is False):
                    raise ValueError("Native result does not match supplied measurements")
        if session.get("counts")!=dict(Counter(t["status"] for t in session["trials"])):raise ValueError("Native counts mismatch")
    return inventory

def _audit(inventory,roster,extra_facts=(),extra_probes=()):
    evidence=inventory["facts"]+list(extra_facts)
    facts=[x["fact"] for x in evidence]
    # Domain marker scopes preview candidates; it asserts no business intent.
    facts += [[subject,"review_domain","interface"] for subject in _subject_index(inventory)]
    return evaluate_observations(facts,inventory["probes"]+list(extra_probes),rules=tuple(roster)+HTML_RULES)

def _plan(inventory,audit):
    subjects=_subject_index(inventory)
    return [{"subject":r["subject"],"selector":subjects.get(r["subject"]),"property":r["property"],
             "expected":r["expected"],"method":METHODS.get(r["property"],"establish intent and obtain an independent observation"),
             "status":"NEEDS_OBSERVATION"} for r in audit["requirements"] if r["status"]=="unobserved"]

def _intent_demands(inventory):
    out=[]
    for c in inventory["contexts"]:
        k=c["kind"]
        if k=="form":need="purpose, persistence boundary, validation and effects"
        elif k=="dialog":need="opening, dismiss/commit effects, focus and restoration"
        elif k=="menu_trigger":need="menu opening, navigation and dismissal behavior"
        elif k=="dialog_trigger":need="linked dialog opening/closing and focus"
        else:continue
        out.append({"subject":c["subject"],"selector":c["selector"],"context":k,"needs":need})
    return out

def match_model_markers(declared_models,inventory):
    """Exact authored identifier matches, not inferred context or verified effects."""
    results=[]
    for model in declared_models:
        operations=set(model["operation_ids"]);fields=set(model["field_ids"])
        links=[]
        for c in inventory["controls"]:
            markers=c.get("declared_markers",{})
            for marker,kind,ids in (("data-action","operation",operations),("data-field","field",fields)):
                if markers.get(marker) in ids:
                    links.append({"subject":c["subject"],"selector":c["selector"],"kind":kind,
                                  "model_id":markers[marker],"marker":marker,"hidden_by_markup":c["hidden_by_markup"]})
        visible_actions={l["model_id"] for l in links if l["kind"]=="operation" and not l["hidden_by_markup"]}
        visible_fields={l["model_id"] for l in links if l["kind"]=="field" and not l["hidden_by_markup"]}
        candidates=[]
        for c in model["contexts"]:
            actions=set(c["required_actions"]);fields=set(c["required_fields"])
            am=sorted(actions&visible_actions);fm=sorted(fields&visible_fields);total=len(actions)+len(fields)
            if am or fm:
                candidates.append({"context_id":c["id"],"matched_actions":am,"matched_fields":fm,
                                   "matched_count":len(am)+len(fm),"declared_count":total,
                                   "unmatched_identifiers_not_defects":sorted((actions-visible_actions)|(fields-visible_fields))})
        candidates.sort(key=lambda c:(-c["matched_count"],c["context_id"]))
        results.append({"model_source":model["source"],"inventory_sha256":inventory["source_sha256"],"links":links,
                        "context_candidates":candidates,"status":"EXACT_MARKER_LINKS_CONTEXT_NOT_CONFIRMED",
                        "boundary":"Exact authored marker matches only; optional, compound, hidden or unmarked controls may not be linked. No action effect or context identity is established."})
    return results

def review_html(html,*,capture=None,screened=None,rules=RULES,dependency_parser="auto",dependency_focus=(),functional_contracts=(),functional_trials=(),functional_binding_snapshots=(),invariant_semantic_obligations=(),invariant_contracts=(),invariant_trials=(),original_brief=None,task_semantic_mapping=None,counterexample_design_mapping=None,applicability_evidence=None,evidence_corpus=None,evidence_bindings=(),evidence_interpreter=None,evidence_public_provider=None):
    """Source-only by default. Explicitly supplied capture is not authenticated.

    A source diagnostic is not proof that a dynamic page has the same defect
    after execution. Imported browser packets are provenance declarations.
    """
    source=extract_html(html)
    rendered=_check_capture(html,capture) if capture is not None else None
    selected=rendered if rendered is not None else source
    extra_facts=capture.get("runtime_facts",[]) if rendered is not None else []
    extra_probes=capture.get("runtime_probes",[]) if rendered is not None else []
    active=_audit(selected,rules,extra_facts,extra_probes)
    source_audit=_audit(source,rules) if rendered is not None else active
    provisional=bool(source["scripts"]) and rendered is None
    native_counts=capture.get("native_validity",{}).get("counts",{}) if rendered is not None else {}
    status="SOURCE_ONLY" if rendered is None else ("RENDERED_WITH_PROBES" if extra_probes or native_counts.get("pass") or native_counts.get("mismatch") else "RENDERED_SNAPSHOT")
    plan=_plan(selected,active)
    report={"schema":SCHEMA,"status":status,"input_sha256":source["source_sha256"],"source_inventory":source,
            "rendered_inventory":rendered,"selected_audit":active,"source_audit":source_audit if rendered is not None else None,
            "runtime_fact_evidence":extra_facts,
            "native_validity":capture.get("native_validity") if rendered is not None else None,
            "browser_status":capture["status"] if capture is not None else "NOT_REQUESTED",
            "capture_metadata":{k:v for k,v in capture.items() if k not in {"dom","measurements","runtime_facts","runtime_probes","native_validity"}} if capture is not None else None,
            "source_only_dynamic":provisional,"source_mismatch_classification":"SOURCE_DIAGNOSTIC_NOT_RUNTIME_VERDICT" if source["scripts"] else "MARKUP_DIAGNOSTIC",
            "probe_plan":plan,"intent_demands":_intent_demands(selected),
            "model_marker_links":match_model_markers(source["declared_models"],selected),
            "declared_model_plan":[{"source":m["source"],"context":c,"status":"DECLARED_NEEDS_DOM_MAPPING_AND_OBSERVATION"} for m in source["declared_models"] for c in m["contexts"]],
            "release_gate":"INCOMPLETE_COVERAGE",
            "summary":{"source":source["summary"],"rendered":rendered["summary"] if rendered is not None else None,
                       "selected_check_counts":active["counts"],"required_unobserved":len(plan),"intent_demands":len(_intent_demands(selected)),
                       "runtime_observed_probes":sum(p["status"]=="observed" for p in extra_probes),"native_validity_counts":native_counts},
            "boundary":"Source and snapshot markup diagnostics are not full browser accessibility or business-workflow verification. Imported capture data is structurally bound, not independently authenticated. Missing evidence is not a pass. No rule activation or source repair."}
    if screened is not None:
        preview=_audit(selected,preview_roster(screened,rules=rules),extra_facts,extra_probes)
        report["inactive_preview"]={"audit":preview,"probe_plan":_plan(selected,preview),"activation":"NOT_EXECUTED"}
    from .scenario_planner import generate_html_plan
    report["scenario_plan"]=generate_html_plan(report)
    from .adapter_binding import discover_dom_bindings,read_embedded_adapter
    report["adapter_candidates"]=discover_dom_bindings(selected)
    try:report["embedded_adapter"]=read_embedded_adapter(html)
    except (ValueError,TypeError,KeyError,RecursionError) as exc:
        report["embedded_adapter"]={"status":"INVALID_DECLARATION","reason":type(exc).__name__}
    from .functional_completion import infer_functional_gaps
    report["functional_completion"]=infer_functional_gaps(source)
    from .specification_completion import complete_specification
    from .dependency_discovery import discover_dependencies,build_dependency_graph
    report["dependency_discovery"]=discover_dependencies(html,parser_mode=dependency_parser)
    static_graph=build_dependency_graph(html,report["dependency_discovery"],focus=dependency_focus) if html.strip() else None
    report["specification_completion"]=complete_specification(brief=original_brief,task_semantic_mapping=task_semantic_mapping,inventory=source,functional_report=report["functional_completion"],static_dependency_graph=static_graph)
    report["static_consequence_reasoning"]=report["specification_completion"].get("static_consequence_reasoning")
    report["consequence_reasoning"]=report["specification_completion"]["consequence_reasoning"]
    from .functional_gap_verification import make_verification_plan,verify_functional_gaps
    from .specification_completion import attach_functional_verification
    fp=make_verification_plan(source["source_sha256"],report["consequence_reasoning"],report["static_consequence_reasoning"])
    fv=verify_functional_gaps(fp,functional_contracts,functional_trials)
    report["functional_verification_plan"]=fp
    from .automatic_functional_binding import discover_functional_bindings,snapshot
    binding_snapshots=list(functional_binding_snapshots)
    if rendered is not None and capture.get("dom"):
        binding_snapshots.append(snapshot(html,capture["dom"],name="browser-capture",origin="LOCAL_BROWSER_UI_CAPTURE"))
    report["automatic_functional_binding"]=discover_functional_bindings(html,fp,report["dependency_discovery"],snapshots=binding_snapshots)
    report["functional_gap_verification"]=fv
    report["specification_completion"]=attach_functional_verification(report["specification_completion"],fp,fv)
    from .specification_completion import attach_automatic_binding
    report["specification_completion"]=attach_automatic_binding(report["specification_completion"],fp,report["automatic_functional_binding"])
    from .functional_invariant_engine import make_invariant_plan,evaluate_invariants
    from .specification_completion import attach_invariant_report
    ip=make_invariant_plan(html,fp,semantic_obligations=invariant_semantic_obligations)
    ir=evaluate_invariants(ip,invariant_contracts,invariant_trials)
    report["functional_invariant_plan"]=ip;report["functional_invariants"]=ir
    report["specification_completion"]=attach_invariant_report(report["specification_completion"],ip,ir)
    if applicability_evidence is not None:
        from .specification_completion import attach_applicability_evidence
        report["specification_completion"]=attach_applicability_evidence(report["specification_completion"],applicability_evidence)
    if evidence_corpus is not None:
        from .evidence_resolution import resolve_evidence
        report["specification_completion"]=resolve_evidence(report["specification_completion"],evidence_corpus,bindings=evidence_bindings,interpreter=evidence_interpreter,public_provider=evidence_public_provider)
    elif evidence_bindings or evidence_interpreter is not None or evidence_public_provider is not None:
        raise ValueError("Evidence resolution adapters require corpus")
    if counterexample_design_mapping is not None:
        from .specification_completion import attach_counterexample_design_projection
        report["specification_completion"]=attach_counterexample_design_projection(report["specification_completion"],html,counterexample_design_mapping,source_kind="HTML_SOURCE")
    return report

def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("html",type=Path)
    parser.add_argument("--out",required=True,type=Path)
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument("--browser",action="store_true")
    mode.add_argument("--capture",type=Path)
    parser.add_argument("--browser-executable")
    parser.add_argument("--viewport",default="1280x800")
    parser.add_argument("--execute-scripts",action="store_true",help="Only for trusted local HTML")
    parser.add_argument("--interactive",action="store_true",help="Opt in to bounded local row/dialog actions")
    parser.add_argument("--native-only",action="store_true",help="Use interactive budget for native validity probes only")
    parser.add_argument("--capture-out",type=Path)
    parser.add_argument("--screened",type=Path,help="Optional inactive candidate roster screen")
    parser.add_argument("--dependency-parser",choices=("auto","node_internal","off"),default="auto")
    parser.add_argument("--dependency-focus",action="append",default=[])
    parser.add_argument("--functional-evidence",type=Path,help="Bound contracts and raw trial receipts for this exact HTML")
    parser.add_argument("--binding-snapshots",type=Path,help="Source-bound markup snapshots (each with explicit provenance)")
    parser.add_argument("--brief",type=Path,help="Original user brief; generated HTML is not treated as task intent")
    parser.add_argument("--task-semantics",type=Path,help="Exact-source host task semantic mapping for the brief")
    parser.add_argument("--evidence-root",type=Path,help="Authorized local project evidence root")
    parser.add_argument("--evidence-manifest",type=Path,help="Optional list of declared source scopes")
    parser.add_argument("--evidence-bindings",type=Path,help="Optional scoped static literal selectors")
    parser.add_argument("--evidence-explicit-only",action="store_true",help="Read only manifest files")
    parser.add_argument("--applicability-evidence",type=Path,help="Original-brief scoped applicability evidence packet")
    parser.add_argument("--counterexample-design",type=Path,help="Host mapping of abstract counterexample information roles to this HTML source")
    parser.add_argument("--invariant-evidence",type=Path,help="Source-anchored semantic obligations, invariant contracts, and raw trial receipts")
    a=parser.parse_args(argv)
    if not a.browser and (a.execute_scripts or a.interactive or a.browser_executable or a.capture_out or a.native_only):parser.error("Browser options require --browser")
    if a.interactive and not a.execute_scripts:parser.error("--interactive requires --execute-scripts")
    if a.native_only and not a.interactive:parser.error("--native-only requires --interactive")
    html=a.html.read_text(encoding="utf-8")
    capture=None
    if a.browser:
        try:viewport=tuple(map(int,a.viewport.lower().split("x")))
        except ValueError:parser.error("Viewport must be WIDTHxHEIGHT")
        capture=capture_html(html,viewport=viewport,executable_path=a.browser_executable,execute_scripts=a.execute_scripts,interactive=a.interactive,native_only=a.native_only)
        if a.capture_out:
            with a.capture_out.open("x",encoding="utf8") as f:json.dump(capture,f,ensure_ascii=False,indent=2)
    elif a.capture:capture=json.loads(a.capture.read_text(encoding="utf8"))
    fe=json.loads(a.functional_evidence.read_text(encoding="utf8")) if a.functional_evidence else {}
    ie=json.loads(a.invariant_evidence.read_text(encoding="utf8")) if a.invariant_evidence else {}
    if any((a.evidence_manifest,a.evidence_bindings,a.evidence_explicit_only)) and a.evidence_root is None:
        parser.error("Evidence options require --evidence-root")
    corpus=None
    if a.evidence_root:
        from .evidence_resolution import read_project_corpus
        corpus=read_project_corpus(a.evidence_root,json.loads(a.evidence_manifest.read_text(encoding="utf8")) if a.evidence_manifest else [],discover=not a.evidence_explicit_only)
    report=review_html(html,capture=capture,screened=json.loads(a.screened.read_text(encoding="utf8")) if a.screened else None,dependency_parser=a.dependency_parser,dependency_focus=a.dependency_focus,functional_contracts=fe.get("contracts",[]),functional_trials=fe.get("trials",[]),functional_binding_snapshots=json.loads(a.binding_snapshots.read_text(encoding="utf8")) if a.binding_snapshots else [],invariant_semantic_obligations=ie.get("semantic_obligations",[]),invariant_contracts=ie.get("contracts",[]),invariant_trials=ie.get("trials",[]),original_brief=a.brief.read_text(encoding="utf8") if a.brief else None,task_semantic_mapping=json.loads(a.task_semantics.read_text(encoding="utf8")) if a.task_semantics else None,counterexample_design_mapping=json.loads(a.counterexample_design.read_text(encoding="utf8")) if a.counterexample_design else None,applicability_evidence=json.loads(a.applicability_evidence.read_text(encoding="utf8")) if a.applicability_evidence else None,evidence_corpus=corpus,evidence_bindings=json.loads(a.evidence_bindings.read_text(encoding="utf8")) if a.evidence_bindings else [])
    with a.out.open("x",encoding="utf8") as f:json.dump(report,f,ensure_ascii=False,indent=2);f.write("\n")
    print(report["status"],report["summary"]["selected_check_counts"],"coverage:",report["release_gate"])
    # 2 means this audit alone never certifies full product quality.
    return 1 if (report["selected_audit"]["gate"]=="blocked" and not report["source_only_dynamic"]) or report["summary"]["native_validity_counts"].get("mismatch") else 2

if __name__=="__main__":raise SystemExit(main())
