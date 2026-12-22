"""Generate scoped joint checks from principal consequences, not learned examples.

Exact Principia compositions are flattened into concrete contextual clauses.
Compatible overlapping clauses suggest hypothetical co-applicability scenarios;
these are test plans, NOT newly established requirements or activated rules.
"""
from itertools import combinations
from dataclasses import asdict
import hashlib,json
from principia import Rule, derive_implications, infer
from principia.reasoning import rule_roster_digest
from .reasoning import RULES

SCHEMA="frontreviewer.interaction-review/0.1"
# Intentionally small explicit semantic exclusivity contract. No blanket
# assumption that every predicate is single-valued. Here operation and surface
# denote the current scenario event and subject, not all UI capabilities.
EXCLUSIVE=frozenset(("review_domain","operation","surface","draft_state","draft_ownership","save_result","validation","record_origin","permission","viewport"))
TRANSITION_BRIDGES=frozenset(("draft_state","save_result","focus_origin"))
NONLINK=frozenset(("review_domain","reference","availability","input_modalities","principle"))

def _concrete_requirement(rule):
    return (rule.conclusion[0]=="?subject" and rule.conclusion[1].startswith("requires:") and
            not rule.conclusion[2].startswith("?") and all(s=="?subject" and p!="principle" and
            not p.startswith("requires:") and not p.startswith("?") and not v.startswith("?") for s,p,v in rule.premises))

def _conflict(conditions,exclusive):
    values={}
    for p,v in conditions:
        if p in exclusive:values.setdefault(p,set()).add(v)
    return sorted(p for p,v in values.items() if len(v)>1)

def generate_joint_checks(candidates=(), *, rules=RULES, include_active_only=False, max_checks=120,max_pairs=20000,max_transitions=60,exclusive_properties=EXCLUSIVE):
    if type(max_checks) is not int or not 1<=max_checks<=1000 or type(max_pairs) is not int or not 1<=max_pairs<=100000 or type(max_transitions) is not int or not 0<=max_transitions<=1000:
        raise ValueError("Positive bounded check budgets required")
    active=tuple(rules)
    composed=derive_implications(active,max_steps=4,max_candidates=512,max_comparisons=300000)
    # Keep exact active and composed clauses. Their consequences must also be
    # demonstrable in the unmodified active roster.
    clauses=[];seen=set();proposed=[]
    def add(r,kind,origin,sources=()):
        if not _concrete_requirement(r):return
        terms=tuple(sorted({(p,v) for _,p,v in r.premises}))
        key=(kind,terms,r.conclusion)
        if key in seen:return
        seen.add(key);clauses.append(dict(rule=r,kind=kind,origin=origin,sources=list(sources),terms=terms))
    for r in active:add(r,"ACTIVE",{"rule":r.id})
    for x in composed["candidates"]:
        add(Rule(**x["rule"]),"ACTIVE_COMPOSITION",x["proof"])
    candidates=tuple(candidates)
    if len(candidates)>256:raise ValueError("Candidate budget exceeded")
    for c in candidates:
        if c.get("state")!="REPORTED_HYPOTHESIS" or c.get("activation")!="NOT_EXECUTED" or c.get("scope")!="interface":
            raise ValueError("Inactive interface candidate required")
        r=Rule(**c["rule"])
        if r.id!=c["id"] or ("?subject","review_domain","interface") not in r.premises or not _concrete_requirement(r):
            raise ValueError("Unscoped or nonconcrete candidate")
        proposed.append(r);add(r,"INACTIVE_REPORT",{"rule":r.id},c.get("sources",[]))
    if len({r.id for r in active+tuple(proposed)})!=len(active)+len(proposed):
        raise ValueError("Duplicate rule identifier")
    pairs=0; checks=[]; transitions=[]; signatures=set(); transition_signatures=set(); truncated=False; rejected_context=0
    # Prioritize proposals over active-only checks, and pairs sharing more
    # non-generic conditions, without claiming applicability from that overlap.
    todo=[]
    for a,b in combinations(clauses,2):
        if not include_active_only and all(x["kind"]!="INACTIVE_REPORT" for x in (a,b)):continue
        common=set(a["terms"])&set(b["terms"])
        link=sorted(x for x in common if x[0] not in NONLINK)
        if not link or a["rule"].conclusion==b["rule"].conclusion:continue
        todo.append((-len(link),a["rule"].id,b["rule"].id,a,b,link))
    todo.sort(key=lambda x:x[:3])
    for _,_,_,a,b,link in todo:
        if pairs>=max_pairs or len(checks)>=max_checks:truncated=True;break
        pairs+=1
        context=sorted(set(a["terms"])|set(b["terms"]))
        incompatible=_conflict(context,exclusive_properties)
        if incompatible:
            rejected_context+=1
            # Two different operations on the same draft/pending save cannot be
            # asserted as one simultaneous fact set. Preserve them as separate
            # prospective stages if an explicit state bridge actually overlaps.
            bridge=sorted(x for x in link if x[0] in TRANSITION_BRIDGES)
            stages_key=tuple(sorted((x["terms"],x["rule"].conclusion) for x in (a,b)))
            if ("operation" in incompatible and bridge and
                not set(incompatible)-{"operation","surface"} and
                stages_key not in transition_signatures and len(transitions)<max_transitions):
                transition_signatures.add(stages_key)
                stages=[]
                for x in (a,b):
                    p,v=x["rule"].conclusion[1:]
                    staged=tuple([x["rule"]]) if x["kind"]=="INACTIVE_REPORT" else ()
                    known,proof=infer([("scenario",p0,v0) for p0,v0 in x["terms"]],active+staged)
                    if ("scenario",p,v) not in known:break
                    stages.append({"conditions":x["terms"],"requirement":{"property":p.removeprefix("requires:"),"expected":v,"proof":proof[("scenario",p,v)]},
                                   "origin":{"kind":x["kind"],"proof":x["origin"],"sources":x["sources"]}})
                if len(stages)==2:
                    ident=hashlib.sha256(json.dumps(stages_key,separators=(",",":")).encode()).hexdigest()[:24]
                    transitions.append({"id":"T."+ident,"status":"TRANSITION_EXPERIMENT_PROPOSED","shared_state":bridge,
                                        "stages":stages,"sequence_order":"NOT_ESTABLISHED",
                                        "activation":"NOT_EXECUTED","scope_applicability":"HYPOTHETICAL_NOT_OBSERVED",
                                        "next_action":"Try both feasible event orders; re-establish shared state and scope before each stage. Do not assume state survives a legitimate commit or discard."})
            continue
        ra,rb=a["rule"].conclusion,b["rule"].conclusion
        reqs=tuple(sorted({(ra[1],ra[2]),(rb[1],rb[2])}))
        signature=(tuple(context),reqs)
        if signature in signatures:continue
        signatures.add(signature)
        facts=[("scenario",p,v) for p,v in context]
        chosen=tuple(x["rule"] for x in (a,b) if x["kind"]=="INACTIVE_REPORT")
        known,proofs=infer(facts,active+chosen)
        if not all(("scenario",p,v) in known for p,v in reqs):continue
        values={}
        for s,p,v in known:
            if s=="scenario" and p.startswith("requires:"):values.setdefault(p,set()).add(v)
        clashes={p:sorted(vs) for p,vs in sorted(values.items()) if len(vs)>1 and p in {x[0] for x in reqs}}
        identifier=hashlib.sha256(json.dumps(signature,separators=(",",":")).encode()).hexdigest()[:24]
        checks.append({"id":"J."+identifier,"status":"POTENTIAL_REQUIREMENT_CONFLICT" if clashes else "JOINT_CHECK_PROPOSED",
                       "conditions":context,"shared_context":link,"requirements":[{"property":p.removeprefix("requires:"),"expected":v,
                       "proof":proofs[("scenario",p,v)]} for p,v in reqs],
                       "origins":[{"kind":x["kind"],"proof":x["origin"],"sources":x["sources"]} for x in (a,b)],
                       "conflicts":clashes,"scope_applicability":"HYPOTHETICAL_NOT_OBSERVED","activation":"NOT_EXECUTED",
                       "semantic_novelty":"NOT_CLAIMED","next_action":"Measure both requirements on the same live UI state and exercise the relevant transitions."})
    return {"schema":SCHEMA,"status":"BUDGET_REACHED" if truncated else "BOUNDED_CHECKS",
            "active_roster_sha256":rule_roster_digest(active),"exact_composition_count":len(composed["candidates"]),
            "composition_status":composed["status"],"candidate_count":len(proposed),"compared_pairs":pairs,
            "rejected_exclusive_contexts":rejected_context,"checks":checks,"transition_checks":transitions,"activation":"NOT_EXECUTED"}

def audit_joint_check(check,facts,observations):
    """Evaluate the proposed conjunction against explicit same-subject facts.
    No observation -> unknown. This is not a browser action or causal validation.
    """
    if check.get("status")=="POTENTIAL_REQUIREMENT_CONFLICT":
        return {"status":"CONFLICT_REVIEW","decision":"NOT_ACTIVATED"}
    known=set(tuple(x) for x in facts)
    if not set(tuple(x) for x in check["conditions"])<=known:
        return {"status":"CONTEXT_NOT_ESTABLISHED","decision":"NOT_ACTIVATED"}
    rows=[]
    for req in check["requirements"]:
        actual=sorted({v for p,v in observations if p==req["property"]})
        status="UNOBSERVED" if not actual else "OBSERVATION_CONFLICT" if len(actual)>1 else "MATCH" if actual==[req["expected"]] else "MISMATCH"
        rows.append({"property":req["property"],"expected":req["expected"],"observed":actual,"status":status})
    return {"status":"NEEDS_REVIEW" if any(r["status"]!="MATCH" for r in rows) else "DECLARED_OBSERVATIONS_MATCH",
            "requirements":rows,"decision":"NOT_ACTIVATED","observation_provenance":"CALLER_DECLARED_NOT_MEASURED"}
