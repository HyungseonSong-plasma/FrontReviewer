"""Source-scoped applicability decisions for design obligations, never runtime authorization.

Recompute all minimal guard paths from the generic closure matrix. A negative
premise defeats only paths that require it. Unknown and contradictory evidence
are kept independent of false. Host-declared product evidence is not externally
authenticated by this module.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from copy import deepcopy
from hashlib import sha256
from itertools import product
from functools import lru_cache
import json

from .functional_closure import MATRIX, GUARDS as FC_GUARDS, RULESET_SHA256 as FC_SHA, _closure as proof_closure
from .counterexample_discovery import MODELS, GUARDS as CE_GUARDS, RULESET_SHA256 as CE_SHA, _proof_caps

SCHEMA="frontreviewer.applicability/0.1"
SOURCE_KINDS=("PRODUCT_CONTRACT","USER_REQUIREMENT","REFERENCE_ONLY")
MAX_SOURCES=48
MAX_SOURCE_CHARS=500_000
MAX_ASSERTIONS=4096
MAX_PATHS=4096
GUARDS={**FC_GUARDS,**CE_GUARDS}

def _digest(x):
    return sha256(json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode()).hexdigest()

def _source_hash(s):
    return sha256(s.encode()).hexdigest()

RULESET_SHA256=_digest({"version":"AD.0.1","closure":FC_SHA,"counterexamples":CE_SHA,
                       "source_kinds":SOURCE_KINDS,"strategy":"minimal-sufficient-guard-antichains; no false by silence; conflicting declarations never settle policy"})

def _minimal(paths):
    result=[]
    unique=set(paths)
    if len(unique)>MAX_PATHS*4:raise ValueError("Applicability candidate path budget exceeded")
    for p in sorted(unique,key=lambda x:(len(x),tuple(sorted(x)))):
        if not any(q<=p for q in result):
            result.append(p)
            if len(result)>MAX_PATHS:raise ValueError("Applicability proof path budget exceeded")
    return tuple(result)

def _combine(groups,extra=()):
    acc=(frozenset(extra),)
    for group in groups:
        if not group:return ()
        if len(acc)*len(group)>MAX_PATHS*4:raise ValueError("Applicability path combination budget exceeded")
        acc=_minimal(a|b for a,b in product(acc,group))
    return acc

@lru_cache(maxsize=1024)
def _paths(tokens):
    """All minimal sufficient conjunctions, for this finite monotone matrix."""
    found={t:(frozenset(),) for t in tokens}
    # Fixed point is monotone on upward-closed guard valuations, even if an
    # antichain drops a previously stored non-minimal conjunction.
    for _ in range(len(MATRIX)+1):
        changed=False
        for _,premises,target,guards in MATRIX:
            k="cap:"+target
            paths=_combine([found.get(p,()) for p in premises],guards)
            new=_minimal((*found.get(k,()),*paths))
            if new!=found.get(k,()):
                found[k]=new;changed=True
        if not changed:return {k[4:]:v for k,v in found.items() if k.startswith("cap:")}
    raise ValueError("Applicability guard closure did not converge")

def _context_key(r):
    return (r["context_kind"],r["context_id"])

def _question_id(context,kind,subject):
    return "ad:"+_digest([*context,kind,subject])[:28]

def _question(context,kind,subject,question):
    return {"id":_question_id(context,kind,subject),"context_kind":context[0],
            "context_id":context[1],"kind":kind,"subject":subject,"question":question}

def _structure(closure,ce):
    contexts={(c["kind"],c["id"]):c for c in closure["contexts"]}
    paths={k:_paths(tuple(c["tokens"])) for k,c in contexts.items()}
    rows={r["id"]:r for r in closure["requirements"]}
    cases={r["id"]:r for r in ce["cases"]}
    if len(rows)!=len(closure["requirements"]) or len(cases)!=len(ce["cases"]):
        raise ValueError("Duplicate applicability target")
    expected={(k,cap) for k,ps in paths.items() for cap in ps}
    if expected!={(_context_key(r),r["capability"]) for r in rows.values()}:
        raise ValueError("Closure capabilities do not reproduce from applicability matrix")
    all_paths={r["id"]:paths[_context_key(r)][r["capability"]] for r in rows.values()}
    for cid,c in cases.items():
        m=MODELS[c["model"]]
        parents=[rows[x] for x in c["trigger_requirement_ids"]]
        if sorted(r["capability"] for r in parents)!=sorted(m["parents"]) or any(_context_key(r)!=_context_key(c) for r in parents):
            raise ValueError("Foreign counterexample parent")
        all_paths[cid]=_combine([all_paths[r["id"]] for r in parents],m["guards"])
    questions={}
    for r in (*rows.values(),*cases.values()):
        context=_context_key(r)
        for g in set().union(*all_paths[r["id"]]):
            q=_question(context,"GUARD",g,GUARDS[g]);questions[q["id"]]=q
        if r.get("disposition")=="DOMAIN_UNDETERMINED":
            q=_question(context,"CONTRACT",r["id"],r["domain_dependency"]);questions[q["id"]]=q
        if r.get("status")=="DOMAIN_POLICY_UNDETERMINED":
            q=_question(context,"CONTRACT",r["id"],r["proposal"]);questions[q["id"]]=q
    return rows,cases,all_paths,questions

def make_applicability_task(brief,closure,counterexamples):
    """Construct bounded host interpretation questions; establish no truth."""
    from .counterexample_design_projection import _check_ce
    _check_ce(counterexamples)
    if (not isinstance(brief,str) or not isinstance(closure,dict) or
        closure.get("ruleset_sha256")!=FC_SHA or
        closure.get("closure_sha256")!=_digest({k:v for k,v in closure.items() if k!="closure_sha256"}) or
        _source_hash(brief)!=closure["source_sha256"] or counterexamples["closure_sha256"]!=closure["closure_sha256"]):
        raise ValueError("Foreign applicability source")
    rows,cases,paths,questions=_structure(closure,counterexamples)
    return {"schema":SCHEMA+".task","source_sha256":closure["source_sha256"],
            "closure_sha256":closure["closure_sha256"],"counterexample_sha256":counterexamples["counterexample_sha256"],
            "contexts":[{"context_kind":c["kind"],"context_id":c["id"],"scope":c["scope"],
                         "source_spans":deepcopy(c["source_spans"]),"activation":deepcopy(c["activation"])}
                        for c in closure["contexts"]],
            "targets":[{"id":r["id"],"capability":r["capability"],"model":r.get("model"),
                        "context_kind":r["context_kind"],"context_id":r["context_id"],"guard_paths":[sorted(p) for p in paths[r["id"]]]}
                       for r in (*rows.values(),*cases.values())],
            "questions":sorted(questions.values(),key=lambda q:q["id"]),
            "instructions":["Map only direct, scoped assertions in original user requirements or actual product contracts. Generic standards are reference-only until product applicability is established.",
                            "Use TRUE/FALSE for guard questions; DECLARED/PARTIAL for contract questions. DECLARED means the quoted text supplies the requested design decision, not verified actual behavior.",
                            "Do not treat missing information, absence of UI, synthetic examples, or a prior generated plan as negative evidence. Leave unknown rather than guess.",
                            "Interpret each question in its own context. Do not implicitly share assertions across contexts. Preserve conflicting declarations.",
                            "All source classes and semantic mappings are host declarations; exact anchors prove provenance, not authenticity or entailment."],
            "packet_schema":{"source_sha256":"exact brief hash","closure_sha256":"exact closure hash",
                             "counterexample_sha256":"exact counterexample hash",
                             "sources":[{"id":"unique ID except brief","kind":"PRODUCT_CONTRACT | USER_REQUIREMENT | REFERENCE_ONLY","text":"exact document text","sha256":"SHA256 of UTF-8 text"}],
                             "assertions":[{"question_id":"exact scoped question ID","source_id":"brief or document ID","span":{"start":"inclusive","end":"exclusive","quote":"exact source text"},
                                            "value":"TRUE | FALSE (guard); DECLARED | PARTIAL (contract)","reason":"bounded host interpretation, not a replacement for source"}]}}

def _evidence(brief,task,packet,questions):
    keys=("source_sha256","closure_sha256","counterexample_sha256")
    if packet is None:packet={**{k:task[k] for k in keys},"sources":[],"assertions":[]}
    if not isinstance(packet,dict) or set(packet)!=set(keys)|{"sources","assertions"} or any(packet[k]!=task[k] for k in keys):
        raise ValueError("Malformed or foreign applicability evidence packet")
    if not isinstance(packet["sources"],list) or len(packet["sources"])>MAX_SOURCES or not isinstance(packet["assertions"],list) or len(packet["assertions"])>MAX_ASSERTIONS:
        raise ValueError("Applicability evidence budget exceeded")
    sources={"brief":{"id":"brief","kind":"USER_REQUIREMENT","text":brief,"sha256":task["source_sha256"]}}
    for s in packet["sources"]:
        if (not isinstance(s,dict) or set(s)!={"id","kind","text","sha256"} or
            not isinstance(s["id"],str) or not 0<len(s["id"])<=120 or s["id"] in sources or
            s["kind"] not in SOURCE_KINDS or not isinstance(s["text"],str) or
            not s["text"].strip() or len(s["text"])>MAX_SOURCE_CHARS or _source_hash(s["text"])!=s["sha256"]):
            raise ValueError("Invalid applicability evidence source")
        sources[s["id"]]=s
    grouped=defaultdict(list)
    for a in packet["assertions"]:
        if (not isinstance(a,dict) or set(a)!={"question_id","source_id","span","value","reason"} or
            not isinstance(a["question_id"],str) or a["question_id"] not in questions or
            not isinstance(a["source_id"],str) or a["source_id"] not in sources or
            not isinstance(a["reason"],str) or not 0<len(a["reason"].strip())<=1500):
            raise ValueError("Invalid applicability assertion")
        q=questions[a["question_id"]];s=sources[a["source_id"]]
        if a["value"] not in (("TRUE","FALSE") if q["kind"]=="GUARD" else ("DECLARED","PARTIAL")):
            raise ValueError("Invalid assertion value for question type")
        span=a["span"]
        if not isinstance(span,dict) or set(span)!={"start","end","quote"}:raise ValueError("Exact evidence span required")
        x,y=span["start"],span["end"]
        if type(x) is not int or type(y) is not int or not 0<=x<y<=len(s["text"]) or y-x>6000 or span["quote"]!=s["text"][x:y] or not span["quote"].strip():
            raise ValueError("Invalid source evidence span")
        # A reference-only source cannot settle product guards or contracts.
        grouped[q["id"]].append({**deepcopy(a),"source_kind":s["kind"],"source_sha256":s["sha256"],
                                "eligible":s["kind"]!="REFERENCE_ONLY"})
    answers={}
    for qid,q in questions.items():
        assertions=grouped[qid]
        eligible=[a for a in assertions if a["eligible"]]
        if q["kind"]=="GUARD":
            values={a["value"] for a in eligible}
            status="CONFLICT" if len(values)>1 else next(iter(values),"UNKNOWN")
        else:
            # Do not silently choose between differently worded declared
            # answers, even if they might be semantically equivalent.
            declarations={a["span"]["quote"].strip() for a in eligible if a["value"]=="DECLARED"}
            status="CONFLICT" if len(declarations)>1 else ("DECLARED" if declarations else ("PARTIAL" if eligible else "UNKNOWN"))
        answers[qid]={**q,"status":status,"assertions":assertions}
    return deepcopy(packet),answers

def _evaluate_paths(paths,context,answers):
    states={g:answers[_question_id(context,"GUARD",g)]["status"] for g in set().union(*paths)}
    supported=[];viable=[];blocked=[];conflicted=[]
    for p in paths:
        if any(states[g]=="FALSE" for g in p):blocked.append(p)
        elif all(states[g]=="TRUE" for g in p):supported.append(p)
        elif any(states[g]=="CONFLICT" for g in p):conflicted.append(p)
        else:viable.append(p)
    # Alternative pathways are disjunctions, not one giant conjunct.
    status=("SUPPORTED" if supported else "CONDITIONAL" if viable else
            "CONFLICT" if conflicted else "REFUTED" if blocked else "NO_PATH")
    pending=set().union(*(viable+conflicted)) if not supported else set()
    return {"status":status,"guard_paths":[sorted(p) for p in paths],
            "supported_paths":[sorted(p) for p in supported],"viable_paths":[sorted(p) for p in viable],
            "conflicted_paths":[sorted(p) for p in conflicted],"refuted_paths":[sorted(p) for p in blocked],
            "guard_states":states,
            "pending_questions":[_question_id(context,"GUARD",g) for g in sorted(pending) if states[g] in ("UNKNOWN","CONFLICT")]}

def decide_applicability(brief,closure,counterexamples,packet=None):
    """Decision routing, subject to reproduced upstream plans at integration."""
    task=make_applicability_task(brief,closure,counterexamples)
    rows,cases,paths,questions=_structure(closure,counterexamples)
    packet,answers=_evidence(brief,task,packet,questions)
    evaluations={r["id"]:_evaluate_paths(paths[r["id"]],_context_key(r),answers) for r in (*rows.values(),*cases.values())}
    decisions=[];needed=defaultdict(set)
    scope_contexts={(c["kind"],c["id"]):c for c in closure["contexts"]}
    rows_by_context=defaultdict(dict)
    for row in rows.values():rows_by_context[_context_key(row)][row["capability"]]=row
    confirmed_proofs={}
    for context,c in scope_contexts.items():
        confirmed=tuple(sorted(q["subject"] for q in answers.values() if
            (q["context_kind"],q["context_id"])==context and q["kind"]=="GUARD" and q["status"]=="TRUE" and q["subject"] in FC_GUARDS))
        confirmed_proofs[context]=proof_closure(tuple(c["tokens"]),confirmed)
    for r in (*rows.values(),*cases.values()):
        rid=r["id"];context=_context_key(r);ev=evaluations[rid];case=rid in cases
        ownq=_question_id(context,"CONTRACT",rid)
        contract_ids=([ownq] if ownq in answers else [])
        if case:
            # Inherited blockers may have alternative paths too; retain a
            # contract unless its own derivation is explicitly refuted.
            for x in r["domain_contracts"]:
                dep=x["requirement_id"]
                if dep not in rows or _context_key(rows[dep])!=context:raise ValueError("Foreign domain contract")
                if evaluations[dep]["status"]!="REFUTED":contract_ids.append(_question_id(context,"CONTRACT",dep))
            # A confirmed alternative guard path may have a different
            # proof than the one originally exported by v0.35. Include
            # transitive contracts from the actual confirmed proof as well.
            if ev["status"]=="SUPPORTED":
                selected=confirmed_proofs[context]
                caps=set().union(*(_proof_caps(selected[rows[x]["capability"]]) for x in r["trigger_requirement_ids"]))
                for cap in caps:
                    dep=rows_by_context[context][cap]
                    if dep["disposition"]=="DOMAIN_UNDETERMINED":
                        contract_ids.append(_question_id(context,"CONTRACT",dep["id"]))
            contract_ids=sorted(set(contract_ids))
        unresolved=[qid for qid in contract_ids if answers[qid]["status"]!="DECLARED"]
        activation_unknown=any(a["kind"]=="UNRESOLVED_TASK_CONDITION" for a in r["activation"])
        status=ev["status"]
        if status=="REFUTED":decision="NOT_APPLICABLE_TO_DERIVATION";action="OMIT_THIS_DERIVATION_ONLY"
        elif status=="CONFLICT":decision="CONFLICTING_EVIDENCE";action="DEFER_AND_RECONCILE"
        elif status!="SUPPORTED":decision="CONDITIONAL_OPTION";action="DO_NOT_ADD_AS_REQUIRED"
        elif activation_unknown:decision="TASK_ACTIVATION_UNRESOLVED";action="PRESERVE_CONDITION_REQUEST_CONTEXT"
        elif case and r["status"]=="ABSTRACT_MODEL_UNRESOLVED":decision="MODEL_UNRESOLVED";action="NO_NEW_REQUIREMENT"
        elif any(answers[qid]["status"]=="CONFLICT" for qid in unresolved):
            decision="DOMAIN_CONTRACT_CONFLICT";action="RECONCILE_POLICY_EVIDENCE_BEFORE_DESIGN"
        elif unresolved:
            decision="DOMAIN_CONTRACT_REQUIRED";action="GATE_POLICY_DEPENDENT_DESIGN"
        elif ownq in answers:
            decision="DECLARED_CONTRACT_FOR_DESIGN";action="USE_QUOTED_CONTRACT_PROVISIONALLY"
        elif case and r["status"]=="COVERAGE_STRESS_CASE":
            decision="EXISTING_REQUIREMENT_STRESS";action="REUSE_EXISTING_OBLIGATION_AND_TEST"
        elif case and r["status"]!="DESIGN_REFINEMENT_CANDIDATE":
            decision="MODEL_UNRESOLVED";action="NO_NEW_REQUIREMENT"
        else:
            decision="REQUIRED_DISTINCTION";action="SATISFY_WITH_MINIMAL_EQUIVALENT_DESIGN"
        pending=list(ev["pending_questions"])
        if status=="SUPPORTED" and not activation_unknown:pending.extend(unresolved)
        for qid in pending:needed[qid].add(rid)
        decisions.append({"id":rid,"lane":"COUNTEREXAMPLE" if case else "CLOSURE","context_kind":context[0],
                          "context_id":context[1],"scope":r["scope"],"capability":r["capability"],
                          "model":r.get("model"),"decision":decision,"action":action,"applicability":ev,
                          "activation":deepcopy(r["activation"]),"contract_questions":contract_ids,
                          "unresolved_contract_questions":unresolved,"pending_questions":sorted(set(pending)),
                          "proposal":r["proposal"],"acceptance_test":r["acceptance_test"],
                          "implementation_status":"NOT_OBSERVED","repair_eligible":False,
                          "actual_operation_authorized":False})
    queue=[{**answers[qid],"affected_ids":sorted(ids),"affected_count":len(ids)} for qid,ids in needed.items()]
    queue.sort(key=lambda q:(q["status"]!="CONFLICT",-q["affected_count"],q["id"]))
    body={"schema":SCHEMA,"ruleset_sha256":RULESET_SHA256,"source_sha256":task["source_sha256"],
          "closure_sha256":task["closure_sha256"],"counterexample_sha256":task["counterexample_sha256"],
          "evidence_packet":packet,"decisions":decisions,"answers":sorted(answers.values(),key=lambda q:q["id"]),
          "research_queue":queue,"counts":{"targets":len(decisions),"questions":len(answers),
              "by_decision":dict(Counter(d["decision"] for d in decisions)),
              "reference_only_assertions":sum(not a["eligible"] for q in answers.values() for a in q["assertions"])},
          "release_gate":"INCOMPLETE_SPECIFICATION_AND_VERIFICATION",
          "boundary":"Required means a distinction under the interpreted task and host-declared applicable conditions, not a mandatory screen or verified product fact. False refutes only the modeled derivation. Unknown is not false. Source authority/entailment remain host judgments. Contract declarations are design inputs, not actual policy verification, real-operation permission, or runtime repair."}
    return {**body,"applicability_sha256":_digest(body)}

def check_applicability(brief,closure,counterexamples,report):
    if not isinstance(report,dict) or report.get("schema")!=SCHEMA:raise ValueError("Invalid applicability report")
    expected=decide_applicability(brief,closure,counterexamples,report.get("evidence_packet"))
    if _digest(report)!=_digest(expected):raise ValueError("Applicability decisions do not reproduce")
