"""Derive presentation obligations from task semantics, not review phrases.

A compact dialog, an adaptable task surface, purposeful copy and per-record
decision facts are generic concepts. Renderers consume the resulting contract;
the core does not infer pixels or classify arbitrary natural-language strings.
"""
from copy import deepcopy

COPY_PURPOSES = {
    "label", "instruction", "decision", "feedback", "warning", "disclosure",
    "scaffolding", "implementation_note",
}


def validate_presentation(model, error):
    p = model.get("presentation", {})
    if not isinstance(p, dict):
        raise error("presentation must be an object")
    if set(p) - {"dialogs", "copy", "summaries"}:
        raise error("Unknown presentation section")
    for key in ("dialogs", "copy", "summaries"):
        if not isinstance(p.get(key, {}), dict):
            raise error(f"presentation.{key} must be an object")
    for id, facts in p.get("dialogs", {}).items():
        if not facts.get("goal") or facts.get("content_profile") not in {"compact", "variable"}:
            raise error(f"{id}: dialog requires goal and content_profile")
        if type(facts.get("user_resize", False)) is not bool:
            raise error(f"{id}: user_resize must be boolean")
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
        }.items():
            yield "adaptability", subject, pred, val, premise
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


def synthesize_presentation(model):
    """Project a portable presentation contract. No product-specific literals."""
    nodes = {}
    for _, subject, pred, value, _ in derive_presentation(model):
        node = nodes.setdefault(subject, {})
        if pred != "present":
            node[pred] = deepcopy(value)
    return {"nodes": nodes}
