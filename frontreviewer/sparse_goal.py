"""Provisional task interpretations for unresolved units of sparse briefs.

The original plan stays intact. A separately supplied host interpretation is
not a source fact and may only extend generation guidance as a conditional
local mock design, never establish applicability or product permission.
"""
from __future__ import annotations
from copy import deepcopy
from .functional_gap_verification import _check,_seal,_text
from .specification_completion import complete_specification,generation_handoff
from .task_semantics import SIGNATURES

SCHEMA="frontreviewer.sparse-goal/0.1"
MAX_HYPOTHESES=8
MAX_PER_UNIT=2

def make_sparse_goal_task(plan):
    generation_handoff(plan)
    semantics=plan.get("task_semantics") or {}
    units=[u for u in semantics.get("unit_coverage",[]) if u["status"]=="UNPARSED"]
    return {"schema":SCHEMA+".task","plan_sha256":plan["plan_sha256"],"original_brief":plan["brief"],
            "unparsed_units":deepcopy(units),"operator_signatures":{k:list(v) for k,v in SIGNATURES.items()},
            "mapping_schema":{"plan_sha256":"exact original plan hash","hypotheses":[{
                "unit":"unparsed unit number","span":"exact original unit span","task":"short hypothetical task clause",
                "reason":"why this would fulfill the original unit","assumptions":["explicit uncertain inferred participant or user goal"],
                "open_domain_questions":["unresolved policy or external dependency; may be empty"]}]},
            "instructions":["Interpret unclear task goals, not product capabilities. Prefer the minimal plausible functional workflow; abstain on names with no usable task context.",
                "Use one complete compositional task clause per interpretation. List all inferred participants or relations as assumptions. Alternatives for the same unit are mutually exclusive; do not combine them.",
                "Never override parsed requests or prohibitions. Do not resolve permissions, real capacity, matching predicates, external integration, money or backend policy. Preserve uncertainty. The engine will derive conditional design obligations for a mock only."]}

def resolve_sparse_goals(plan,packet):
    task=make_sparse_goal_task(plan)
    if (not isinstance(packet,dict) or set(packet)!={"plan_sha256","hypotheses"}
        or packet["plan_sha256"]!=task["plan_sha256"] or not isinstance(packet["hypotheses"],list)
        or len(packet["hypotheses"])>MAX_HYPOTHESES):raise ValueError("Foreign or invalid sparse-goal interpretation")
    units={u["unit"]:u for u in task["unparsed_units"]}
    counts={};seen=set();rows=[]
    for h in packet["hypotheses"]:
        if (not isinstance(h,dict) or set(h)!={"unit","span","task","reason","assumptions","open_domain_questions"}
            or type(h["unit"]) is not int or h["unit"] not in units or h["span"]!=units[h["unit"]]["span"]
            or not _text(h["task"],400) or not _text(h["reason"],600)
            or not isinstance(h["assumptions"],list) or not 1<=len(h["assumptions"])<=8
            or not isinstance(h["open_domain_questions"],list) or len(h["open_domain_questions"])>8
            or any(not _text(x,400) for x in h["assumptions"]+h["open_domain_questions"])):raise ValueError("Hypothesis must be anchored to an unresolved unit with explicit assumptions")
        counts[h["unit"]]=counts.get(h["unit"],0)+1
        sig=(h["unit"],h["task"].casefold().strip())
        if counts[h["unit"]]>MAX_PER_UNIT or sig in seen:raise ValueError("Duplicate or excessive goal hypotheses")
        seen.add(sig)
        sub=complete_specification(h["task"])
        sem=sub["task_semantics"]
        # We intentionally reject mixed, prohibited, conditional or unresolved
        # clauses: those need a different source interpretation, not a fallback.
        if (len(sem["frames"])!=1 or sem["counts"]["unparsed_units"] or sem["omitted_units"] or sem["links"]
            or sem["frames"][0]["polarity"]!="AFFIRMED" or sem["frames"][0]["modality"]!="REQUESTED"
            or sem["frames"][0]["missing_roles"]):
            status="HYPOTHESIS_NOT_MODELED"
        else:status="PROVISIONAL_MOCK_DESIGN" if sub["applicability"]["decisions"] else "HYPOTHESIS_NOT_MODELED"
        rows.append({"id":f"hypothesis:{h['unit']}:{counts[h['unit']]}",**deepcopy(h),"status":status,
                     "derived_plan":sub,
                     "boundary":"All derived requirements are conditional on the host hypothesis; not original intent or product facts."})
    return _seal({"schema":SCHEMA+".report","plan_sha256":plan["plan_sha256"],"packet":deepcopy(packet),"hypotheses":rows,
                  "uninterpreted_units":[u["unit"] for u in task["unparsed_units"] if u["unit"] not in counts],
                  "boundary":"Host interpretation is provisional; alternatives never merge. Domain contracts and original unparsed units remain unresolved."},"goal_sha256")

def check_sparse_goals(plan,report):
    _check(report,"goal_sha256")
    if report["goal_sha256"]!=resolve_sparse_goals(plan,report["packet"])["goal_sha256"]:raise ValueError("Sparse goal report does not reproduce")

def sparse_goal_guidance(plan,report):
    check_sparse_goals(plan,report)
    lines=["\nPROVISIONAL SPARSE GOAL INTERPRETATION — local mock guidance only",
          "Original brief, prohibitions, confirmed scope and domain boundaries take precedence. A hypothesis is not an instruction from the user. Choose at most one mutually exclusive interpretation per unit; if unsuitable, abstain or use a reversible preview. Never invent real product policy or authorization."]
    for h in report["hypotheses"]:
        lines.append(f"- [{h['id']}; {h['status']}] For original unit {h['span']['quote']!r}, possible task {h['task']!r}.")
        lines.extend("  Assumption: "+a for a in h["assumptions"])
        lines.extend("  Unresolved: "+q for q in h["open_domain_questions"])
        if h["status"]!="PROVISIONAL_MOCK_DESIGN":continue
        for d in h["derived_plan"]["applicability"]["decisions"]:
            if d["decision"] in ("REQUIRED_DISTINCTION","CONDITIONAL_OPTION","DOMAIN_CONTRACT_REQUIRED","EXISTING_REQUIREMENT_STRESS"):
                lines.append(f"  If interpretation applies [{d['decision']}; {d['capability'] or d['model']}; {d['action']}]: {d['proposal']}")
                lines.append("    Verify independently: "+d["acceptance_test"])
        for q in h["derived_plan"]["applicability"]["research_queue"]:
            lines.append("  Resolve if applicable: "+q["question"])
    if report["uninterpreted_units"]:lines.append("Uninterpreted original units: "+", ".join(map(str,report["uninterpreted_units"])))
    return "\n".join(lines)
