"""Optional exact-source adapter for reviewing a declared design projection.

A host maps abstract information roles to evidence in a draft design text
or HTML source. Unbound roles are not proof of absence; the host must
explicitly delimit and interpret a complete design scope even to report a
declared projection contrast. Neither a contrast nor separation validates
the actual implementation.
"""
from __future__ import annotations

from collections import Counter
from copy import deepcopy
from hashlib import sha256
import json

from . import counterexample_models as models
from .counterexample_discovery import MODELS,SCHEMA as CE_SCHEMA,RULESET_SHA256,_analysis

SCHEMA="frontreviewer.counterexample-design-projection/0.1"
MAX_DESIGN=8*1024*1024
MAX_BINDINGS=384
SOURCE_KINDS=("DESIGN_TEXT","HTML_SOURCE")
COVERAGE=("DECLARED_COMPLETE_SCOPE","PARTIAL_SCOPE")

def _digest(x):
    return sha256(json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode()).hexdigest()

def _source(x):
    return sha256(x.encode()).hexdigest()

def _anchor(source,span,limit,outer=None):
    if not isinstance(span,dict) or set(span)!={"start","end","quote"}:raise ValueError("Exact design span required")
    a,b=span["start"],span["end"]
    if type(a) is not int or type(b) is not int or not 0<=a<b<=len(source) or b-a>limit or span["quote"]!=source[a:b] or not span["quote"].strip():
        raise ValueError("Invalid or foreign design span")
    if outer and not outer["start"]<=a<b<=outer["end"]:raise ValueError("Role evidence outside declared design scope")

def _check_ce(report):
    if (not isinstance(report,dict) or report.get("schema")!=CE_SCHEMA or report.get("ruleset_sha256")!=RULESET_SHA256 or
        report.get("counterexample_sha256")!=_digest({k:v for k,v in report.items() if k!="counterexample_sha256"})):
        raise ValueError("Invalid counterexample report")
    seen=set()
    for c in report["cases"]:
        if c["id"] in seen or c["model"] not in MODELS or _digest(c["analysis"])!=_digest(_analysis(c["model"])):
            raise ValueError("Counterexample model trace does not reproduce")
        seen.add(c["id"])

def make_design_projection_task(counterexamples,design_source,*,source_kind="DESIGN_TEXT"):
    _check_ce(counterexamples)
    if not isinstance(design_source,str) or not design_source.strip() or len(design_source)>MAX_DESIGN or source_kind not in SOURCE_KINDS:
        raise ValueError("Bounded design source and explicit source kind required")
    return {"schema":SCHEMA+".task","counterexample_sha256":counterexamples["counterexample_sha256"],
            "design_sha256":_source(design_source),"source_kind":source_kind,"design_source":design_source,
            "cases":[{"case_id":c["id"],"model":c["model"],"context_id":c["context_id"],"proposal":c["proposal"],
                      "information_roles":c["analysis"]["baseline_fields"]+c["analysis"]["candidate_fields"],
                      "open_guards":c["open_guards"]} for c in counterexamples["cases"] if c["analysis"]["kind"]=="projection"],
            "mapping_schema":{"counterexample_sha256":"exact input report digest","design_sha256":"exact design source hash",
                              "source_kind":"DESIGN_TEXT or HTML_SOURCE",
                              "bindings":[{"case_id":"projection case id","coverage":"DECLARED_COMPLETE_SCOPE or PARTIAL_SCOPE",
                                           "scope_span":"exact span delimiting the relevant design section","reason":"why the mapping coverage is complete or partial",
                                           "roles":{"information_role":"exact design span inside scope"}}]},
            "instructions":["Map semantically supported information, not lexical similarity or a UI label alone.",
                            "A missing role is unknown unless the scoped design contract is explicitly interpreted complete. Even then this is a source interpretation, not an observed gap.",
                            "Do not activate guards, choose domain policies, or claim observed behavior. Policy cases cannot be resolved by field mapping."]}

def review_design_projection(counterexamples,design_source,mapping,*,source_kind="DESIGN_TEXT"):
    task=make_design_projection_task(counterexamples,design_source,source_kind=source_kind)
    if (not isinstance(mapping,dict) or set(mapping)!={"counterexample_sha256","design_sha256","source_kind","bindings"}
        or any(mapping[k]!=task[k] for k in ("counterexample_sha256","design_sha256","source_kind"))
        or not isinstance(mapping["bindings"],list) or len(mapping["bindings"])>MAX_BINDINGS):
        raise ValueError("Foreign or malformed projection mapping")
    allowed={c["case_id"]:c for c in task["cases"]}
    by={c["id"]:c for c in counterexamples["cases"]}
    seen=set()
    rows=[]
    for b in mapping["bindings"]:
        if (not isinstance(b,dict) or set(b)!={"case_id","coverage","scope_span","reason","roles"}
            or not isinstance(b["case_id"],str) or b["case_id"] not in allowed or b["case_id"] in seen
            or b["coverage"] not in COVERAGE or not isinstance(b["reason"],str) or not b["reason"].strip() or len(b["reason"])>1000
            or not isinstance(b["roles"],dict) or not set(b["roles"])<=set(allowed[b["case_id"]]["information_roles"])):
            raise ValueError("Invalid scoped design projection binding")
        _anchor(design_source,b["scope_span"],20000)
        for span in b["roles"].values():_anchor(design_source,span,1600,b["scope_span"])
        seen.add(b["case_id"])
        c=by[b["case_id"]];meta=MODELS[c["model"]]
        fields=allowed[b["case_id"]]["information_roles"]
        present=[k for k in fields if k in b["roles"]]
        remaining=[k for k in fields if k not in b["roles"]]
        # All roster projection models fit the bounded candidate field budget;
        # re-evaluate the actual declared subset, not a hard-coded baseline.
        result=models.analyze_projection(getattr(models,meta["world_builder"])(),present,remaining,getattr(models,meta["oracle"]))
        if result["status"]=="DEGENERATE_MODEL":
            status="DEGENERATE_MODEL"
        elif result["status"]=="NO_CONTRAST_IN_MODEL":
            status="BOUND_INFORMATION_SEPARATES_MODEL"
        elif b["coverage"]=="PARTIAL_SCOPE":
            status="PARTIAL_PROJECTION_UNRESOLVED"
        elif result["status"]=="SEPARABLE_CONTRAST":
            status="DECLARED_PROJECTION_CONTRAST"
        else:status="DECLARED_PROJECTION_MODEL_UNRESOLVED"
        rows.append({"case_id":c["id"],"model":c["model"],"scope":c["scope"],"context_id":c["context_id"],
                     "status":status,"binding":deepcopy(b),"bound_fields":present,"unbound_fields":remaining,
                     "analysis":result,"candidate_extensions":result["minimum_extensions"] if status=="DECLARED_PROJECTION_CONTRAST" else [],
                     "proposal":c["proposal"],"open_guards":deepcopy(c["open_guards"]),"activation":deepcopy(c["activation"]),
                     "domain_contracts":deepcopy(c["domain_contracts"]),"implementation_status":"NOT_OBSERVED","repair_eligible":False})
    body={"schema":SCHEMA,"counterexample_sha256":counterexamples["counterexample_sha256"],"source_kind":source_kind,
          "design_sha256":task["design_sha256"],"source_sha256":counterexamples["source_sha256"],
          "rows":rows,"unbound_case_ids":[k for k in allowed if k not in seen],
          "policy_case_ids":[c["id"] for c in counterexamples["cases"] if c["analysis"]["kind"]=="policy"],
          "counts":{"bound_cases":len(rows),"unbound_cases":len(allowed)-len(seen),
                    "by_status":dict(Counter(r["status"] for r in rows))},
          "release_gate":"INCOMPLETE_SPECIFICATION_AND_VERIFICATION",
          "boundary":"Exact design spans support a host interpretation of represented information, not proof of complete code semantics. A declared contrast is a design candidate only. Separation in the finite model is not actual correct behavior. Policies and guards remain unresolved; unbound roles are not confirmed absent."}
    return {**body,"design_projection_sha256":_digest(body)}

def check_design_projection(counterexamples,report):
    _check_ce(counterexamples)
    if (not isinstance(report,dict) or report.get("schema")!=SCHEMA or
        report.get("counterexample_sha256")!=counterexamples["counterexample_sha256"] or
        report.get("source_sha256")!=counterexamples["source_sha256"] or
        report.get("design_projection_sha256")!=_digest({k:v for k,v in report.items() if k!="design_projection_sha256"})):
        raise ValueError("Changed or foreign design projection")
