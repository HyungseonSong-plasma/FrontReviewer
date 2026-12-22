"""Bind explicit project-specific requirements without polluting reusable rules.

A contract is an authored product requirement, not a hypothesis inferred from
a report or an automatic interpretation of prose. Only facts scoped to that
project can trigger its rule. This is a separate local audit lane.
"""
import hashlib
import json
import re
from dataclasses import asdict
from principia import rule
from .observation_gate import evaluate_observations

SCHEMA="frontreviewer.project-contracts/0.1"
TOKEN=re.compile(r"[a-z][a-z0-9_:-]*")

def pair(x):
    if not isinstance(x,(tuple,list)) or len(x)!=2 or any(not isinstance(v,str) or not TOKEN.fullmatch(v) for v in x):raise ValueError("Concrete semantic pair required")
    return tuple(x)

def compile_project_contracts(project_id,contracts):
    if not isinstance(project_id,str) or not TOKEN.fullmatch(project_id):raise ValueError("Project identity required")
    contracts=tuple(contracts)
    if len(contracts)>1000:raise ValueError("Contract budget exceeded")
    compiled=[];ids=set()
    for c in contracts:
        if not isinstance(c,dict) or set(c)!={"id","conditions","requirement","source","rationale"}:
            raise ValueError("Invalid explicit contract shape")
        if not isinstance(c["id"],str) or not TOKEN.fullmatch(c["id"]) or c["id"] in ids:raise ValueError("Duplicate/invalid contract ID")
        ids.add(c["id"])
        if not all(isinstance(c[k],str) and c[k].strip() for k in ("source","rationale")):
            raise ValueError("Normative source and rationale required")
        p,v=pair(c["requirement"]);context=tuple(pair(x) for x in c["conditions"])
        if not context or len(context)!=len(set(context)) or p.startswith("requires:") or p in {"project_scope","principle"} or any(k in {"project_scope","principle",p} or k.startswith("requires:") for k,_ in context):
            raise ValueError("Explicit non-circular contract context required")
        # Lead with an exact project scope, never infer a domain policy globally.
        identity=hashlib.sha256(json.dumps([project_id,c["id"],context,(p,v),c["source"]],separators=(",",":")).encode()).hexdigest()[:24]
        r=rule("project:"+identity,[("project_scope",project_id),*context],("requires:"+p,v),c["rationale"])
        compiled.append(dict(contract_id=c["id"],project_id=project_id,source=c["source"],rule=asdict(r),activation="LOCAL_ONLY"))
    return {"schema":SCHEMA,"project_id":project_id,"rules":compiled,"global_activation":"NOT_EXECUTED",
            "boundary":"Explicit normative interpretation required; not semantic proof or generalizable principle."}

def audit_project_contracts(project_id,contracts,facts,probes):
    from principia import Rule
    pack=compile_project_contracts(project_id,contracts)
    # Do not inject scope on behalf of the caller; observations outside the
    # declared project should remain unmapped.
    report=evaluate_observations(facts,probes,rules=tuple(Rule(**x["rule"]) for x in pack["rules"]))
    return {"pack":pack,"report":report,"global_activation":"NOT_EXECUTED"}
