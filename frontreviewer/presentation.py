"""Derive presentation obligations from task semantics, not review phrases.

A compact dialog, an adaptable task surface, purposeful copy and per-record
decision facts are generic concepts. Renderers consume the resulting contract;
the core does not infer pixels or classify arbitrary natural-language strings.
"""
from copy import deepcopy

RESIZE_EDGES = ("n", "ne", "e", "se", "s", "sw", "w", "nw")
ACTION_INTENTS = {"commit", "dismiss", "auxiliary"}
COPY_PURPOSES = {
    "label", "instruction", "decision", "feedback", "warning", "disclosure",
    "scaffolding", "implementation_note",
}


def validate_presentation(model, error):
    p = model.get("presentation", {})
    if not isinstance(p, dict):
        raise error("presentation must be an object")
    if set(p) - {"dialogs", "copy", "summaries", "tables", "forms", "configurations"}:
        raise error("Unknown presentation section")
    for key in ("dialogs", "copy", "summaries", "tables", "forms", "configurations"):
        if not isinstance(p.get(key, {}), dict):
            raise error(f"presentation.{key} must be an object")
    for id, facts in p.get("dialogs", {}).items():
        if not facts.get("goal") or facts.get("content_profile") not in {"compact", "variable"}:
            raise error(f"{id}: dialog requires goal and content_profile")
        if type(facts.get("user_resize", False)) is not bool:
            raise error(f"{id}: user_resize must be boolean")
        actions = facts.get("actions", [])
        ids = [a.get("id") for a in actions]
        if not all(ids) or len(set(ids)) != len(ids) or any(a.get("intent") not in ACTION_INTENTS for a in actions):
            raise error(f"{id}: dialog actions need unique ids and known intents")
        if sum(a["intent"] == "commit" for a in actions) > 1:
            raise error(f"{id}: dialog may have at most one primary commitment")
    for id, facts in p.get("copy", {}).items():
        if facts.get("purpose") not in COPY_PURPOSES or not facts.get("text") or not facts.get("context"):
            raise error(f"{id}: copy requires text, purpose and context")
        if facts.get("audience") not in {"user", "developer"}:
            raise error(f"{id}: copy audience must be explicit")
    for id, facts in p.get("summaries", {}).items():
        collection = facts.get("collection")
        if model["fields"].get(collection, {}).get("kind") != "collection":
            raise error(f"{id}: summary must reference a collection")
        if not facts.get("goal"):
            raise error(f"{id}: summary requires a decision goal")
        dims = facts.get("decision_fields")
        if not isinstance(dims, list) or not dims or len(set(dims)) != len(dims):
            raise error(f"{id}: decision_fields must be nonempty and unique")
        for ref in dims:
            if ref not in model["fields"] or model["fields"][ref]["kind"] in {"collection", "file"}:
                raise error(f"{id}: unsupported summary field {ref}")

    for id, facts in p.get("tables", {}).items():
        columns = facts.get("columns", [])
        if not facts.get("goal") or not columns:
            raise error(f"{id}: table requires a task goal and columns")
        refs = [c.get("id") for c in columns]
        if not all(refs) or len(set(refs)) != len(refs):
            raise error(f"{id}: table column ids must be unique")
        for c in columns:
            if not c.get("label") or any(type(c.get(x, False)) is not bool for x in ("identity", "editable", "decision_relevant", "row_action")):
                raise error(f"{id}: columns require a label and boolean task facts")
        if not any(c.get(x, False) for c in columns for x in ("identity", "editable", "decision_relevant", "row_action")):
            raise error(f"{id}: table has no task-relevant columns")
    for id, facts in p.get("forms", {}).items():
        refs = facts.get("fields", [])
        if not facts.get("goal") or not refs or len(set(refs)) != len(refs) or set(refs) - set(model["fields"]):
            raise error(f"{id}: form requires a goal and declared fields")
    for id, facts in p.get("configurations", {}).items():
        status = facts.get("evidence_status")
        refs = facts.get("fields", [])
        if not facts.get("goal") or status not in {"verified", "missing"}:
            raise error(f"{id}: configuration needs a goal and evidence status")
        if len(set(refs)) != len(refs) or set(refs) - set(model["fields"]):
            raise error(f"{id}: configuration references unknown fields")
        if status == "verified" and (not facts.get("source") or not refs):
            raise error(f"{id}: verified configuration requires source and fields")


def derive_presentation(model):
    """Yield (principle, subject, predicate, expectation, reason) tuples."""
    p = model.get("presentation", {})
    for id, facts in p.get("dialogs", {}).items():
        subject = f"dialog:{id}"
        premise = f"Dialog goal: {facts['goal']}; content: {facts['content_profile']}"
        required_resize = facts.get("user_resize", False) or facts["content_profile"] == "variable"
        for pred, val in {
            "present": True,
            "initial_size": "content",
            "viewport_constrained": True,
            "overflow": "scroll",
            "resizable": required_resize,
            "resize_edges": list(RESIZE_EDGES) if required_resize else [],
        }.items():
            yield "adaptability", subject, pred, val, premise
        if facts.get("actions"):
            hierarchy = [{"id": a["id"], "token": "primary" if a["intent"]=="commit" else "secondary"}
                         for a in facts["actions"]]
            yield "action_hierarchy", subject, "action_tokens", hierarchy, premise
    for id, facts in p.get("copy", {}).items():
        subject = f"copy:{id}"
        visible = facts["audience"] == "user" and facts["purpose"] not in {"scaffolding", "implementation_note"}
        premise = f"Semantic purpose: {facts['purpose']}; audience: {facts['audience']}; context: {facts['context']}"
        yield "purpose", subject, "present", True, premise
        yield "minimality", subject, "visible", visible, premise
        if visible:
            yield "accuracy", subject, "text", facts["text"], premise
    for id, facts in p.get("summaries", {}).items():
        subject = f"summary:{id}"
        premise = f"Selection goal: {facts['goal']}; collection: {facts['collection']}"
        bindings = []
        for ref in facts["decision_fields"]:
            field = model["fields"][ref]
            bindings.append({"ref": ref, "label": field["label"], "unit": field.get("unit"),
                             "binding": "record"})
        for pred, val in {
            "present": True, "collection": facts["collection"],
            "decision_bindings": bindings, "unknown_policy": "explicit_unknown"
        }.items():
            yield "decision_relevance", subject, pred, val, premise

    for id, facts in p.get("tables", {}).items():
        subject = f"table:{id}"
        premise = f"Table task: {facts['goal']}"
        visible = [c["id"] for c in facts["columns"] if any(c.get(x, False) for x in
                   ("identity", "editable", "decision_relevant", "row_action"))]
        yield "purpose", subject, "present", True, premise
        yield "minimality", subject, "visible_columns", visible, premise
    for id, facts in p.get("forms", {}).items():
        subject = f"form:{id}"
        premise = f"Form task: {facts['goal']}; comparable input fields: {len(facts['fields'])}"
        yield "purpose", subject, "present", True, premise
        yield "consistency", subject, "fields", facts["fields"], premise
        if len(facts["fields"]) > 1:
            yield "alignment", subject, "input_anchor", "leading", premise
            yield "alignment", subject, "columns", "shared", premise
    for id, facts in p.get("configurations", {}).items():
        subject = f"configuration:{id}"
        premise = f"Configuration goal: {facts['goal']}; evidence: {facts['evidence_status']}"
        verified = facts["evidence_status"] == "verified"
        yield "accuracy", subject, "present", True, premise
        yield "accuracy", subject, "evidence_status", facts["evidence_status"], premise
        yield "accuracy", subject, "editable_fields", facts["fields"] if verified else [], premise
        yield "accuracy", subject, "may_apply", verified, premise
        if not verified:
            yield "accuracy", subject, "knowledge", "authoritative configuration source missing", premise


def synthesize_presentation(model):
    """Project a portable presentation contract. No product-specific literals."""
    nodes = {}
    for _, subject, pred, value, _ in derive_presentation(model):
        node = nodes.setdefault(subject, {})
        if pred not in {"present", "knowledge"}:
            node[pred] = deepcopy(value)
    return {"nodes": nodes}
