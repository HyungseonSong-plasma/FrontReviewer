"""Source-anchored, domain-neutral task frames for pre-generation reasoning.

This is a conservative compositional grammar, not a learned NLP model. The
host can interpret unsupported language through the same typed contract.
Frames describe requested work, never verified behavior or inferred features.
"""
from __future__ import annotations

from collections import Counter
from copy import deepcopy
from functools import lru_cache
from hashlib import sha256
import json
import re

from principia import audit, rule

SCHEMA = "frontreviewer.task-semantics/0.1"
MAX_SOURCE = 100000
MAX_UNITS = 256
MAX_FRAMES = 512
MAX_SPAN = 1600
MAX_GRAMMAR_UNIT = 600
TOKEN = re.compile(r"^[A-Za-z0-9_.:-]{1,120}$")

# Relation signatures, not application archetypes. A role is a mention of a
# participant, not proof that it is a database entity or an identity key.
SIGNATURES = {
    "manage": ("subject",),
    "input": ("subject",),
    "select": ("subject",),
    "view": ("subject",),
    "track": ("subject",),
    "compare": ("left", "right"),
    "track_occurrence": ("left", "right", "event_predicate"),
    "execute": ("subject",),
    "allocate": ("resource", "recipient"),
    "reserve": ("resource", "recipient"),
    "transform": ("source", "result"),
    "filter": ("collection", "criterion"),
    "record": ("subject",),
    "update": ("subject",),
    "remove": ("subject",),
    "approve": ("subject",),
    "transfer": ("subject", "source", "destination"),
    "aggregate": ("subject",),
}
FACETS = {
    "manage": "managed_subject",
    "input": "input_value",
    "select": "selection",
    "view": "representation",
    "track": "observation",
    "compare": "binary_comparison",
    "track_occurrence": "temporal_predicate",
    "execute": "execution",
    "allocate": "resource_assignment",
    "reserve": "reservation",
    "transform": "input_output_relation",
    "filter": "subset_selection",
    "record": "recording",
    "update": "state_change",
    "remove": "state_removal",
    "approve": "decision",
    "transfer": "movement_between_scopes",
    "aggregate": "aggregation",
}
LINK_FACETS = {"condition_then":"conditional_workflow","explicit_sequence":"ordering_relation",
               "stated_dependency":"stated_dependency_relation"}
POLARITIES = ("AFFIRMED", "PROHIBITED", "UNRESOLVED")
MODALITIES = ("REQUESTED", "CONDITIONAL", "UNRESOLVED")
LINK_KINDS = ("condition_then", "explicit_sequence", "stated_dependency")
QUANTIFIERS = ("PER_ITEM", "ALL", "MULTIPLE", "SINGLE", "UNSPECIFIED")
RULES = tuple(
    rule("TS.operator." + op,
         [("operator", op), ("polarity", "AFFIRMED"), ("complete", "yes")],
         ("requires:facet:" + facet, "present"), "Typed task operator: " + op)
    for op, facet in FACETS.items()
) + (
    rule("TS.per_item_execution", [("operator", "execute"), ("polarity", "AFFIRMED"),
         ("complete", "yes"), ("subject_quantifier", "PER_ITEM")],
         ("requires:facet:per_item_execution", "present"),
         "Explicit per-item quantification of the execution operand."),
    rule("TS.multiple_execution", [("operator", "execute"), ("polarity", "AFFIRMED"),
         ("complete", "yes"), ("subject_quantifier", "MULTIPLE")],
         ("requires:facet:multiple_execution", "present"),
         "Explicit multiplicity of the execution operand."),
) + tuple(
    rule("TS.link."+kind, [("link_kind",kind),("endpoints","affirmed_complete")],
         ("requires:facet:"+facet,"present"),"Explicit typed relationship between task frames.")
    for kind,facet in LINK_FACETS.items()
)

def _hash(value):
    return sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                             separators=(",", ":"), allow_nan=False).encode()).hexdigest()

def _source_hash(source):
    return sha256(source.encode()).hexdigest()

def _span(source, start, end):
    while start < end and source[start].isspace():
        start += 1
    while end > start and source[end-1].isspace():
        end -= 1
    return {"start": start, "end": end, "quote": source[start:end]}

def _anchor(source, value, outer=None):
    if not isinstance(value, dict) or set(value) != {"start", "end", "quote"}:
        raise ValueError("An exact source span is required")
    a, b = value["start"], value["end"]
    if type(a) is not int or type(b) is not int or not 0 <= a < b <= len(source) or b-a > MAX_SPAN:
        raise ValueError("Invalid source span")
    if source[a:b] != value["quote"] or not value["quote"].strip():
        raise ValueError("Source span does not match")
    if outer and not outer["start"] <= a < b <= outer["end"]:
        raise ValueError("Participant or predicate is outside its frame")

def _id(value):
    return isinstance(value, str) and bool(TOKEN.fullmatch(value))

def make_task_semantic_task(brief):
    if not isinstance(brief, str) or not brief.strip() or len(brief) > MAX_SOURCE:
        raise ValueError("Need a bounded nonempty task brief")
    return {
        "schema": SCHEMA + ".task", "source": brief, "source_sha256": _source_hash(brief),
        "operator_signatures": {k: list(v) for k, v in SIGNATURES.items()},
        "polarities": list(POLARITIES), "modalities": list(MODALITIES),
        "link_kinds": list(LINK_KINDS),
        "frame_schema": {"id": "unique token", "scope": "independent workflow token",
                         "operator": "one signature", "span": "exact span of clause",
                         "predicate": "exact predicate span inside clause",
                         "roles": "signature role -> exact participant span; optional actor; omit unknown roles",
                         "polarity": "one polarity", "modality": "one modality"},
        "link_schema": {"id": "unique token", "source": "frame id", "target": "frame id",
                        "kind": "one link kind", "span": "exact span covering both frames and their relation"},
        "mapping_schema": {"source_sha256": "task source hash", "frames": "frame list", "links": "link list"},
        "instructions": [
            "Return only source-anchored interpretations of requested work, not proposed features.",
            "Use separate scopes unless the brief actually connects clauses. Never merge same-named operands across scopes.",
            "Represent prohibitions and uncertainty; omit unknown roles. Do not infer CRUD from manage, identity from a label, or first occurrence from when.",
            "Do not invent authorization, resource limits, comparison thresholds, time boundaries or backend capabilities.",
            "An exact span establishes text provenance, not correctness of interpretation.",
        ],
    }

# The grammar is intentionally clause based. It maps a small bilingual
# operator vocabulary and compositional argument positions, not domain nouns.
_EN_UNARY = {
    "manage": "manage|manages|managing", "input": "enter|enters|input|inputs", "select": "select|selects|choose|chooses",
    "view": "view|views|display|displays|show|shows", "track": "track|tracks|monitor|monitors", "execute": "run|runs|execute|executes",
    "record": "record|log", "update": "update|edit", "remove": "delete|remove",
    "approve": "approve", "aggregate": "aggregate|summarize",
}
_KO_UNARY = {
    "manage": "관리", "input": "입력", "select": "선택", "view": "조회|표시",
    "track": "추적|모니터링", "execute": "실행|처리", "record": "기록",
    "update": "수정|편집", "remove": "삭제|제거", "approve": "승인", "aggregate": "집계",
}
_GRAMMAR = []
def _grammar(op, pattern):
    _GRAMMAR.append((op, re.compile(pattern, re.I)))

# Specific relational patterns precede unary patterns; full clause matching
# plus ambiguity guards prevent partial matches from swallowing a second goal.
_grammar("track_occurrence", r"(?P<predicate>track|find|identify)\s+when\s+(?P<left>.+?)\s+(?P<event_predicate>matches|reaches|meets)\s+(?P<right>.+)")
_grammar("compare", r"(?P<predicate>compare)\s+(?P<left>.+?)\s+(?:with|against|to)\s+(?P<right>.+)")
_grammar("allocate", r"(?P<predicate>allocate|assign)\s+(?P<resource>.+?)\s+to\s+(?P<recipient>.+)")
_grammar("reserve", r"(?P<predicate>reserve|book)\s+(?P<resource>.+?)\s+for\s+(?P<recipient>.+)")
_grammar("transform", r"(?P<predicate>convert|transform)\s+(?P<source>.+?)\s+(?:to|into)\s+(?P<result>.+)")
_grammar("filter", r"(?P<predicate>filter)\s+(?P<collection>.+?)\s+by\s+(?P<criterion>.+)")
_grammar("transfer", r"(?P<predicate>transfer|move)\s+(?P<subject>.+?)\s+from\s+(?P<source>.+?)\s+to\s+(?P<destination>.+)")
_grammar("track_occurrence", r"(?P<left>.+?)(?:와|과|\s+및)\s+(?P<right>.+?)\s*사이(?:의)?\s*(?P<event_predicate>매칭|일치|충족)(?:이|가)?\s*언제\s*(?:이루어졌는지|발생하는지|발생했는지|되는지)\s*(?P<predicate>추적|확인)(?:하(?:기|다|는))?")
_grammar("compare", r"(?P<left>.+?)(?:와|과)\s+(?P<right>.+?)(?:을|를)\s*(?P<predicate>비교)(?:하(?:기|다|는))?")
_grammar("allocate", r"(?P<recipient>.+?)(?:에|에게)\s+(?P<resource>.+?)(?:을|를)\s*(?P<predicate>할당|배정)(?:하(?:기|다|는))?")
_grammar("reserve", r"(?P<recipient>.+?)(?:에|에게|을\s*위해|를\s*위해)\s+(?P<resource>.+?)(?:을|를)\s*(?P<predicate>예약)(?:하(?:기|다|는))?")
_grammar("transform", r"(?P<source>.+?)(?:을|를)\s+(?P<result>.+?)(?:으로|로)\s*(?P<predicate>변환)(?:하(?:기|다|는))?")
for _op, _verb in _EN_UNARY.items():
    _grammar(_op, r"(?P<predicate>" + _verb + r")\s+(?P<subject>.+)")
for _op, _verb in _KO_UNARY.items():
    _grammar(_op, r"(?P<subject>.+?)(?:을|를)\s*(?P<predicate>" + _verb + r")(?:하(?:기|다|는))?")
    _grammar(_op, r"(?P<subject>.+?)\s+(?P<predicate>" + _verb + r")(?:하(?:기|다|는))?")
_grammar("manage", r"(?P<subject>.+?)\s+(?P<predicate>management)")

# No inference from plural spelling. Quantification needs visible modifiers.
_QUANTIFIER = (
    ("PER_ITEM", r"^(?:each|every)\s+|^각(?:각의)?\s+|^개별\s+"),
    ("ALL", r"^all\s+|^모든\s+|^전체\s+"),
    ("MULTIPLE", r"^(?:multiple|several)\s+|^복수(?:의)?\s+|^여러\s+"),
    ("SINGLE", r"^(?:single|one)\s+|^단일\s+|^하나의\s+"),
)
def _quantifier(operand):
    for kind, pattern in _QUANTIFIER:
        m = re.match(pattern, operand["quote"], re.I)
        if m and m.end() < len(operand["quote"]):
            return {"kind": kind, "evidence": {
                "start": operand["start"], "end": operand["start"] + m.end(),
                "quote": m.group()}}
    return {"kind": "UNSPECIFIED", "evidence": None}

# Reject compound/negated/quoted/uncertain clauses rather than turning their
# embedded verbs into independent positive requests. A simple direct "do not"
# is represented as a prohibition. "or" and "and" need semantic resolution.
_AMBIGUOUS = re.compile(r'\b(?:and|or|except|unless|without|not|never|maybe|instead|if|whether|then|only|avoid|disable)\b|[“”"\x60]|(?:하지\s*(?:않|말)|하면\s*안|아니|또는|제외|없이|말고|금지|거나|하고\s+.+|에만)', re.I)
# Keep operand text opaque. Do not classify it from nouns like "budget".
_ROLE_AMBIGUOUS = re.compile(r"\b(?:when|compare|allocate|transfer|manage|execute|select|delete|reserve|filter)\b|(?:하면|하는지|할지|언제|했는지|졌는지|되는지)|[,!?]", re.I)

def _strip_wrapper(source, lo, hi):
    """Strip only explicit UI-request packaging, preserving exact offsets."""
    s = _span(source, lo, hi); lo, hi = s["start"], s["end"]
    chunk = source[lo:hi]
    lead = re.match(r"^(?:please\s+)?(?:create|build|make|design)\s+(?:an?\s+)?(?:front[- ]?end|ui|interface|app|screen)\s+(?:for|to|that)\s+", chunk, re.I)
    if lead:
        lo += lead.end()
    else:
        tail = re.search(r"\s+(?:front[- ]?end|ui|interface|app|screen)(?:\s+please)?$", chunk, re.I)
        if tail:
            hi = lo + tail.start()
            prefix = re.match(r"^(?:please\s+)?(?:create|build|make|design)\s+(?:an?\s+)?", source[lo:hi], re.I)
            if prefix:
                lo += prefix.end()
    tail = re.search(r"(?:하는|할)?\s*(?:프론트(?:엔드)?|front[- ]?end|화면|시스템|앱|UI)\s*(?:을|를)?\s*(?:개발해\s*줘|만들어\s*줘|제작해\s*줘)?$", source[lo:hi], re.I)
    if tail:
        hi = lo + tail.start()
    s = _span(source, lo, hi)
    return s["start"], s["end"]

def _parse_frame(source, lo, hi, scope, identifier, modality):
    whole = _span(source, lo, hi)
    lo, hi = whole["start"], whole["end"]
    if not whole["quote"] or hi-lo > MAX_SPAN:
        return None
    polarity = "AFFIRMED"
    prefix = re.match(r"^(?:do not|don't|never)\s+", source[lo:hi], re.I)
    if prefix:
        polarity = "PROHIBITED"
        lo += prefix.end()
    actor = re.match(r"^(?P<actor>the user|a user|users?|an operator)\s+(?:can\s+|should\s+|must\s+)?", source[lo:hi], re.I)
    actor_span = _span(source, lo+actor.start("actor"),lo+actor.end("actor")) if actor else None
    if actor:
        lo += actor.end()
    content = source[lo:hi]
    if _AMBIGUOUS.search(content):
        return None
    for op, pattern in _GRAMMAR:
        m = pattern.fullmatch(content)
        if not m:
            continue
        roles = {r: _span(source, lo+m.start(r), lo+m.end(r)) for r in SIGNATURES[op]}
        if any(not r["quote"] or _ROLE_AMBIGUOUS.search(r["quote"]) for r in roles.values()):
            continue
        predicate = _span(source, lo+m.start("predicate"), lo+m.end("predicate"))
        if actor_span:roles["actor"]=actor_span
        return {"id":identifier,"scope":scope,"operator":op,"span":whole,"predicate":predicate,
                "roles":roles,"polarity":polarity,"modality":modality}
    return None

def _units(source):
    """Bounded sentence boundaries, not a natural-language discourse parser."""
    start = 0
    # Do not split decimals or punctuation inside a continuous token.
    for m in re.finditer(r"[;\n]+|[.!?](?=\s|$)", source):
        end = m.end() if m.group() == "?" else m.start()
        unit = _span(source, start, end)
        if unit["quote"]:
            yield unit
        start = m.end()
    unit = _span(source, start, len(source))
    if unit["quote"]:
        yield unit

def _parse_unit(source, unit, idx):
    lo, hi = unit["start"], unit["end"]
    if hi-lo>MAX_GRAMMAR_UNIT:return [],[]
    scope = f"unit:{idx}"
    lo, hi = _strip_wrapper(source, lo, hi)
    # Explicit antecedent/consequent relation only; require both clauses to
    # parse, otherwise abstain for the entire dependency.
    chunk = source[lo:hi]
    condition = re.fullmatch(r"(?:when|if)\s+(?P<a>.+?),\s*(?:then\s+)?(?P<b>.+)", chunk, re.I)
    if not condition:
        condition = re.fullmatch(r"(?P<a>.+?)하면\s*,?\s*(?P<b>.+)", chunk)
    if condition:
        a = _parse_frame(source, lo+condition.start("a"), lo+condition.end("a"), scope, scope+":a", "CONDITIONAL")
        b = _parse_frame(source, lo+condition.start("b"), lo+condition.end("b"), scope, scope+":b", "CONDITIONAL")
        if a and b and a["polarity"] == b["polarity"] == "AFFIRMED":
            return [a,b],[{"id":scope+":condition","source":a["id"],"target":b["id"],
                           "kind":"condition_then","span":_span(source, lo, hi)}]
        return [],[]
    frame = _parse_frame(source, lo, hi, scope, scope+":a", "REQUESTED")
    return ([frame],[]) if frame else ([],[])

def _validate(source, frames, links):
    if not isinstance(frames, list) or not isinstance(links, list) or len(frames) > MAX_FRAMES or len(links) > MAX_FRAMES:
        raise ValueError("Invalid frame or link budget")
    by = {}
    seen_frames = set()
    for f in frames:
        if (not isinstance(f, dict) or set(f) != {"id","scope","operator","span","predicate","roles","polarity","modality"}
            or not _id(f["id"]) or f["id"] in by or not _id(f["scope"])
            or not isinstance(f["operator"],str) or f["operator"] not in SIGNATURES
            or f["polarity"] not in POLARITIES or f["modality"] not in MODALITIES
            or not isinstance(f["roles"],dict) or not set(f["roles"]) <= set(SIGNATURES[f["operator"]])|{"actor"}):
            raise ValueError("Invalid semantic frame")
        _anchor(source, f["span"])
        _anchor(source, f["predicate"], f["span"])
        operands = [f["predicate"]]
        for r in f["roles"].values():
            _anchor(source, r, f["span"])
            operands.append(r)
        operands.sort(key=lambda r:r["start"])
        if any(a["end"] > b["start"] for a,b in zip(operands, operands[1:])):
            raise ValueError("Overlapping predicate or participant roles")
        structural_key = (f["scope"],f["operator"],f["span"]["start"],f["span"]["end"],
                          tuple(sorted((k,r["start"],r["end"]) for k,r in f["roles"].items())))
        if structural_key in seen_frames:
            raise ValueError("Duplicate or contradictory task interpretation")
        seen_frames.add(structural_key)
        by[f["id"]] = f
    seen = set()
    seen_links = set()
    for link in links:
        if (not isinstance(link,dict) or set(link)!={"id","source","target","kind","span"}
            or not _id(link["id"]) or link["id"] in seen or not _id(link["source"])
            or not _id(link["target"]) or link["source"] not in by or link["target"] not in by
            or link["source"] == link["target"] or link["kind"] not in LINK_KINDS):
            raise ValueError("Invalid semantic link")
        a,b = by[link["source"]], by[link["target"]]
        if a["scope"] != b["scope"]:
            raise ValueError("Cannot join independent scopes implicitly")
        if link["kind"]=="condition_then" and (a["modality"]!="CONDITIONAL" or b["modality"]!="CONDITIONAL"):
            raise ValueError("Conditional relationship needs conditional frames")
        _anchor(source, link["span"])
        _anchor(source, a["span"],link["span"])
        _anchor(source, b["span"],link["span"])
        relation_key=(link["source"],link["target"],link["kind"])
        if relation_key in seen_links:raise ValueError("Duplicate task relation")
        seen_links.add(relation_key)
        seen.add(link["id"])

@lru_cache(maxsize=256)
def _facets(operator, polarity, complete, modality, quantifier):
    if modality == "UNRESOLVED":
        return []
    facts = [("frame","operator",operator),("frame","polarity",polarity),
             ("frame","complete","yes" if complete else "no"),("frame","subject_quantifier",quantifier)]
    requirements = audit(facts, [], RULES, rule_order="declared")["requirements"]
    return [{"facet":r["property"].removeprefix("facet:"),"proof":r["proof"]}
            for r in requirements if r["property"].startswith("facet:")]

@lru_cache(maxsize=16)
def _link_facets(kind, complete):
    if not complete:return []
    result=audit([("link","link_kind",kind),("link","endpoints","affirmed_complete")],[],RULES,rule_order="declared")
    return [{"facet":r["property"].removeprefix("facet:"),"proof":r["proof"]}
            for r in result["requirements"] if r["property"].startswith("facet:")]

def _reference_status(operand):
    # The mention is preserved verbatim. A pronoun is not an identity join.
    if re.search(r"\b(?:its|their|that|those|same|selected)\b|(?:^|\s)(?:그|해당|선택된|동일한)\s+",operand["quote"],re.I):
        return "REFERENCE_UNRESOLVED"
    return "MENTION_ONLY"

def extract_task_semantics(brief, *, mapping=None):
    """Build source-bound frame hypotheses and explicit unparsed coverage.

    An explicit host mapping replaces (does not silently supplement) grammar
    extraction. In particular an empty mapping is a meaningful abstention.
    """
    task = make_task_semantic_task(brief)
    units = list(_units(brief))
    if mapping is not None:
        if not isinstance(mapping,dict) or set(mapping)!={"source_sha256","frames","links"} or mapping["source_sha256"]!=task["source_sha256"]:
            raise ValueError("Foreign or malformed task semantic mapping")
        if not isinstance(mapping["frames"],list) or not isinstance(mapping["links"],list) or len(mapping["frames"])>MAX_FRAMES or len(mapping["links"])>MAX_FRAMES:
            raise ValueError("Invalid frame or link budget")
        frames, links = deepcopy(mapping["frames"]),deepcopy(mapping["links"])
        basis = "HOST_INTERPRETATION"
    else:
        frames, links = [],[]
        basis = "BOUNDED_GRAMMAR"
        # Quoted examples, questions, or globally ambiguous instructions
        # should not seed independent positive task clauses.
        if not re.search(r'["“”\x60]|\?|\bfor example\b|\be\.g\.|\bsuch as\b|예를 들어|예시', brief, re.I):
            for idx, unit in enumerate(units[:MAX_UNITS]):
                f,l = _parse_unit(brief,unit,idx)
                frames.extend(f);links.extend(l)
    _validate(brief,frames,links)
    rows = []
    for f in frames:
        missing = [r for r in SIGNATURES[f["operator"]] if r not in f["roles"]]
        quant = {r:_quantifier(v) for r,v in f["roles"].items()}
        facets = deepcopy(_facets(f["operator"],f["polarity"],not missing,f["modality"],
                                  quant.get("subject",{}).get("kind","UNSPECIFIED")))
        rows.append({**f,"basis":basis,"quantifiers":quant,"reference_status":{r:_reference_status(v) for r,v in f["roles"].items()},"missing_roles":missing,
                     "facets":facets,"status":"STRUCTURAL_HYPOTHESIS" if facets else
                     ("PROHIBITION" if f["polarity"]=="PROHIBITED" else "UNRESOLVED")})
    by={f["id"]:f for f in rows}
    link_rows=[]
    for l in links:
        complete=bool(by[l["source"]]["facets"] and by[l["target"]]["facets"])
        link_rows.append({**l,"basis":basis,"status":"RELATION_HYPOTHESIS" if complete else "RELATION_UNRESOLVED",
                          "facets":deepcopy(_link_facets(l["kind"],complete))})
    coverage = []
    for idx,u in enumerate(units[:MAX_UNITS]):
        covered = [f["id"] for f in frames if u["start"]<=f["span"]["start"] and f["span"]["end"]<=u["end"]]
        # This measures units with some interpretation, not full meaning.
        coverage.append({"unit":idx,"span":u if u["end"]-u["start"]<=MAX_SPAN else
                         {"start":u["start"],"end":u["end"],"source_sha256":task["source_sha256"]},
                         "frame_ids":covered,"status":"HAS_FRAME_HYPOTHESIS" if covered else "UNPARSED"})
    status = "STRUCTURED_HYPOTHESES" if any(f["facets"] for f in rows) else "NEEDS_TASK_CONTEXT"
    body = {"schema":SCHEMA,"source_sha256":task["source_sha256"],"basis":basis,"status":status,
            "frames":rows,"links":link_rows,
            "unit_coverage":coverage,"omitted_units":max(0,len(units)-MAX_UNITS),
            "counts":{"frames":len(rows),"links":len(links),"parsed_units":sum(bool(u["frame_ids"]) for u in coverage),
                      "unparsed_units":sum(not u["frame_ids"] for u in coverage),
                      "facets":dict(Counter(v["facet"] for f in rows for v in f["facets"])),
                      "link_facets":dict(Counter(v["facet"] for l in link_rows for v in l["facets"]))},
            "boundary":"Frames and links are source interpretations, not established product facts, new feature requirements, or verified runtime behavior. Unknown roles, partial semantics and independent scopes remain explicit."}
    return {**body,"semantics_sha256":_hash(body)}

def check_task_semantics(brief, report):
    if (not isinstance(report,dict) or report.get("schema")!=SCHEMA
        or report.get("source_sha256")!=_source_hash(brief)
        or report.get("semantics_sha256")!=_hash({k:v for k,v in report.items() if k!="semantics_sha256"})):
        raise ValueError("Invalid or changed task semantics")
