"""Semantic contracts, not a learned rule list.

A product model declares facts about operations, values and tasks. The engine
derives interface obligations before rendering. A finding is traceable to its
premise and principle. No product names or comments participate in inference.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, asdict
from pathlib import Path
import json
import math
from typing import Any
from .presentation import validate_presentation, derive_presentation, synthesize_presentation


class ModelError(ValueError):
    pass


@dataclass(frozen=True)
class Obligation:
    id: str
    principle: str
    context: str
    subject: str
    predicate: str
    expected: Any
    premise: str
    severity: str = "error"


def load_model(path: str | Path) -> dict:
    model = json.loads(Path(path).read_text(encoding="utf-8"))
    validate_model(model)
    return model


def _unique(items, label):
    if len(items) != len(set(items)):
        raise ModelError(f"Duplicate {label}")


def validate_model(model: dict) -> None:
    if model.get("schema_version") != 1:
        raise ModelError("schema_version must be 1")
    if not all(isinstance(model.get(key), dict) for key in ("operations", "fields", "contexts")):
        raise ModelError("operations, fields and contexts must be objects")
    ops, fields, contexts = (model[k] for k in ("operations", "fields", "contexts"))
    if not contexts:
        raise ModelError("At least one context is required")
    for key, o in ops.items():
        if o.get("availability") not in {"available", "unavailable", "unknown"}:
            raise ModelError(f"{key}: availability must be explicit")
        if not o.get("label") or not o.get("role") or not o.get("evidence"):
            raise ModelError(f"{key}: missing label, semantic role or evidence")
        if o["availability"] == "available" and not o.get("effect"):
            raise ModelError(f"{key}: available operation requires an effect")
    for key, f in fields.items():
        if f.get("kind") not in {"number", "text", "choice", "file", "boolean", "display", "collection"}:
            raise ModelError(f"{key}: unsupported field kind")
        if not f.get("label") or not f.get("source") or not f.get("evidence"):
            raise ModelError(f"{key}: missing label, source or evidence")
        if f["kind"] == "number" and "unit" not in f:
            raise ModelError(f"{key}: numeric unit must be explicit, even if dimensionless")
        if f.get("kind") == "choice" and not f.get("choices"):
            raise ModelError(f"{key}: choice field needs alternatives")
        if f.get("bounds") is not None:
            b = f["bounds"]
            if (not isinstance(b, list) or len(b) != 2 or
                not all(isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) for x in b) or b[0] > b[1]):
                raise ModelError(f"{key}: invalid numeric bounds")
    for cid, ctx in contexts.items():
        if not ctx.get("goal"):
            raise ModelError(f"{cid}: missing user goal")
        for required, optional, catalog in (("actions", "optional_actions", ops), ("fields", "optional_fields", fields)):
            refs = ctx.get(required, []) + ctx.get(optional, [])
            _unique(refs, f"{cid} {required}")
            if set(refs) - set(catalog):
                raise ModelError(f"{cid}: unknown {required}: {sorted(set(refs)-set(catalog))}")
        sweep = ctx.get("sweep_fields", [])
        _unique(sweep, f"{cid} sweep_fields")
        for f in sweep:
            if f not in ctx.get("fields", []) or fields[f]["kind"] != "number":
                raise ModelError(f"{cid}: sweep requires a required numeric field: {f}")
    validate_presentation(model, ModelError)
    for inv in model.get("invariants", []):
        if inv.get("kind") != "sum":
            raise ModelError("v0.1 supports only sum invariants")
        members = inv.get("members", [])
        if not members:
            raise ModelError("Sum invariant requires members")
        _unique(members, "sum members")
        if set(members) - set(fields) or any(fields[m]["kind"] != "number" for m in members):
            raise ModelError("Sum invariant must reference declared numeric fields")
        if not isinstance(inv.get("target"), (int, float)) or not math.isfinite(inv["target"]):
            raise ModelError("Sum target must be finite")
        if not isinstance(inv.get("tolerance", 1e-6), (int,float)) or not math.isfinite(inv.get("tolerance", 1e-6)) or inv.get("tolerance", 1e-6) < 0:
            raise ModelError("Sum tolerance must be finite and nonnegative")


def derive(model: dict) -> list[Obligation]:
    """Deduce scoped obligations from explicit facts; unknowns remain visible."""
    validate_model(model)
    result = []
    def emit(principle, cid, subject, pred, expected, premise, severity="error"):
        result.append(Obligation(f"{cid}:{subject}:{pred}", principle, cid, subject, pred, expected, premise, severity))
    for cid, ctx in model["contexts"].items():
        for ref in ctx.get("actions", []) + ctx.get("optional_actions", []):
            op = model["operations"][ref]
            subject = f"action:{ref}"
            required = ref in ctx.get("actions", [])
            premise = f"Goal: {ctx['goal']}; {ref}: {op['evidence']}"
            if required:
                emit("completeness", cid, subject, "present", True, premise)
            available = op["availability"] == "available"
            emit("accuracy", cid, subject, "enabled", available, premise)
            emit("accuracy", cid, subject, "availability", op["availability"], premise)
            emit("consistency", cid, subject, "role", op["role"], premise)
            if available:
                emit("causality", cid, subject, "effect", op["effect"], premise)
            elif required:
                emit("completeness", cid, subject, "feasible", False, premise)
            elif op["availability"] == "unknown":
                emit("accuracy", cid, subject, "knowledge", "unknown", premise, "notice")
        for ref in ctx.get("fields", []) + ctx.get("optional_fields", []):
            field = model["fields"][ref]
            subject = f"field:{ref}"
            premise = f"Goal: {ctx['goal']}; {ref}: {field['evidence']}"
            if ref in ctx.get("fields", []):
                emit("completeness", cid, subject, "present", True, premise)
            emit("accuracy", cid, subject, "source", field["source"], premise)
            emit("accuracy", cid, subject, "kind", field["kind"], premise)
            if field["kind"] == "number":
                emit("accuracy", cid, subject, "unit", field["unit"], premise)
                emit("context", cid, subject, "parts", (["select", "value", "start", "end", "count"] if ctx.get("sweep_mode") == "exclusive_interval" else ["enabled", "start", "end", "count"]) if ref in ctx.get("sweep_fields", []) else ["value"], premise)
                if ref in ctx.get("sweep_fields", []) and field.get("bounds") is None:
                    emit("accuracy", cid, subject, "knowledge", "bounds unknown", premise, "notice")
            if field["kind"] == "choice":
                emit("accuracy", cid, subject, "choices", field["choices"], premise)
        allowed = [f"action:{r}" for r in ctx.get("actions", []) + ctx.get("optional_actions", [])] + [f"field:{r}" for r in ctx.get("fields", []) + ctx.get("optional_fields", [])]
        emit("purpose", cid, "*", "allowed_subjects", allowed, f"Declared scope of goal: {ctx['goal']}")
        for inv in model.get("invariants", []):
            if set(inv["members"]) <= set(ctx.get("fields", [])):
                emit("accuracy", cid, "*", f"sum:{','.join(inv['members'])}", inv, "Declared data invariant")
    presentation_subjects = []
    for principle, subject, pred, expected, premise in derive_presentation(model):
        emit(principle, "__presentation__", subject, pred, expected, premise, "notice" if pred=="knowledge" else "error")
        if subject not in presentation_subjects:
            presentation_subjects.append(subject)
    if model.get("presentation"):
        emit("purpose", "__presentation__", "*", "allowed_subjects", presentation_subjects,
             "Declared presentation scope")
    return result


def synthesize(model: dict) -> dict:
    """Construct a semantic UI projection; deliberately does not choose geometry."""
    validate_model(model)
    design = {"schema_version": 1, "contexts": {}}
    for cid, ctx in model["contexts"].items():
        nodes = {}
        for ref in ctx.get("actions", []) + ctx.get("optional_actions", []):
            op = model["operations"][ref]
            nodes[f"action:{ref}"] = {"label": op["label"], "enabled": op["availability"] == "available",
                "availability": op["availability"], "role": op["role"], "token": op["role"],
                "effect": op.get("effect")}
        for ref in ctx.get("fields", []) + ctx.get("optional_fields", []):
            field = model["fields"][ref]
            node = {k: deepcopy(v) for k,v in field.items() if k != "evidence"}
            if field["kind"] == "number":
                node["parts"] = (["select", "value", "start", "end", "count"] if ctx.get("sweep_mode") == "exclusive_interval" else ["enabled", "start", "end", "count"]) if ref in ctx.get("sweep_fields", []) else ["value"]
            nodes[f"field:{ref}"] = node
        design["contexts"][cid] = {"nodes": nodes}
    if model.get("presentation"):
        design["presentation"] = synthesize_presentation(model)
    return design


def verify(model: dict, design: dict, samples: dict | None = None) -> dict:
    """Verify declared semantic design and optional sample values. Missing
    measurements are unverified, never silently accepted as proof."""
    obligations = derive(model)
    findings = []
    checks = []
    samples = samples or {}
    contexts = design.get("contexts", {})
    if not model.get("presentation") and design.get("presentation", {}).get("nodes"):
        findings.append({"id":"presentation:unmodeled","principle":"purpose","severity":"error","message":"Unmodeled presentation controls"})
    for cid in sorted(set(contexts)-set(model["contexts"])):
        findings.append({"id": f"{cid}:unknown", "principle": "purpose", "severity": "error", "message": "Unmodeled context"})
    for o in obligations:
        nodes = (design.get("presentation", {}) if o.context == "__presentation__" else contexts.get(o.context, {})).get("nodes", {})
        node = nodes.get(o.subject)
        observed = None
        status = "pass"
        if o.predicate == "present":
            observed = node is not None
            status = "pass" if observed else "fail"
        elif o.predicate == "allowed_subjects":
            observed = sorted(set(nodes)-set(o.expected))
            status = "fail" if observed else "pass"
        elif o.predicate == "knowledge":
            status = "unresolved"
        elif o.predicate == "feasible":
            observed = False
            status = "unresolved"
        elif o.predicate.startswith("sum:"):
            members = o.expected["members"]
            values = samples.get(o.context, {})
            xs = [values.get(m) for m in members]
            if any(not isinstance(x, (int,float)) or isinstance(x,bool) or not math.isfinite(x) for x in xs):
                status = "unverified"
            else:
                observed = sum(xs)
                status = "pass" if math.isclose(observed,o.expected["target"],abs_tol=o.expected.get("tolerance",1e-6),rel_tol=0) else "fail"
        elif node is None:
            status = "not_applicable" # required presence is checked separately
        else:
            observed = node.get(o.predicate)
            status = "pass" if observed == o.expected else "fail"
        check = {**asdict(o), "observed": observed, "status": status}
        checks.append(check)
        if status in {"fail", "unresolved", "unverified"}:
            findings.append({**check, "severity": "notice" if status=="unverified" else o.severity})
    # Consistency across all contexts, scoped to matching semantic roles.
    roles = {}
    for cid, context in contexts.items():
        for subject, node in context.get("nodes", {}).items():
            if not subject.startswith("action:"):
                continue
            role, token = node.get("role"), node.get("token")
            if not role or not token:
                findings.append({"id": f"{cid}:{subject}:style", "principle":"consistency","severity":"error","message":"Action requires role and style token"})
                continue
            roles.setdefault(role, set()).add(token)
    for role, tokens in roles.items():
        if len(tokens)>1:
            findings.append({"id": f"role:{role}:tokens","principle":"consistency","severity":"error","observed":sorted(tokens),"message":"Same semantic role uses inconsistent style tokens"})
    errors = sum(f["severity"]=="error" for f in findings)
    return {"gate": "blocked" if errors else "conditional" if findings else "semantic_pass",
            "obligation_count": len(obligations), "errors": errors,
            "notice_count": len(findings)-errors, "findings": findings, "checks": checks,
            "scope": "Declared semantic contract only; no rendered DOM, visual or backend verification."}
