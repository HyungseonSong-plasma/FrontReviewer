"""Fixed, source-independent acceptance checks for the refinement loop.

Assertions are chosen by the independent host BEFORE a candidate exists.
Only bounded declarative local browser probes and exact markup census are
supported. Test expectations cannot be supplied by the candidate generator.
"""
from __future__ import annotations

from copy import deepcopy
import re

from .functional_gap_verification import _check,_seal,_sha,_digest,_matches,_bounded,_text
from .functional_probe_runner import _selector,bind_probe,run_probe
from .html_extractor import Document
from .specification_completion import generation_handoff

SCHEMA="frontreviewer.refinement-suite/0.1"
MAX_CASES=32
TOKEN=re.compile(r"^[A-Za-z0-9_.:-]{1,120}$")
MARKER_PAIR=re.compile(r'\[(data-[a-z][a-z0-9-]{0,60})="([A-Za-z0-9_.:-]{1,120})"\]')

def _contract(html,suite_id,c):
    # Reuse the bounded browser runner's generic contract/receipt protocol.
    # This is NOT a consequence-derived functional-gap contract; keep the
    # independent suite lane separate from verify_functional_gaps().
    return _seal({"schema":SCHEMA+".workflow-contract","source_sha256":_sha(html),
                  "suite_sha256":suite_id,"case_id":c["id"],"checks":deepcopy(c["checks"])},
                 "contract_sha256")

def _validate_cases(cases,target_ids):
    if not isinstance(cases,list) or len(cases)>MAX_CASES:raise ValueError("Independent suite case budget exceeded")
    seen=set()
    for c in cases:
        if (not isinstance(c,dict) or not isinstance(c.get("id"),str) or not TOKEN.fullmatch(c["id"]) or c["id"] in seen
            or not _text(c.get("intent"),1000) or not isinstance(c.get("target_ids"),list)
            or any(not isinstance(v,str) or v not in target_ids for v in c["target_ids"]) or len(set(c["target_ids"]))!=len(c["target_ids"])):
            raise ValueError("Invalid or foreign independent suite case")
        seen.add(c["id"])
        if c.get("kind")=="SOURCE_PRESENCE":
            if (set(c)!={"id","kind","intent","target_ids","selector","expected_count","visible_markup"} or
                type(c["expected_count"]) is not int or not 0<=c["expected_count"]<=1000 or type(c["visible_markup"]) is not bool):
                raise ValueError("Invalid source-presence case")
            _selector(c["selector"])
        elif c.get("kind")=="WORKFLOW":
            if set(c)!={"id","kind","intent","target_ids","checks","steps"} or not isinstance(c["checks"],dict) or not 4<=len(c["checks"])<=24:
                raise ValueError("Invalid workflow case")
            for role,check in c["checks"].items():
                if (not isinstance(role,str) or not TOKEN.fullmatch(role) or not isinstance(check,dict)
                    or set(check)!={"operator","expected","measurement"} or check["operator"] not in ("eq","ne","contains","one_of")
                    or not _text(check["measurement"],500)):
                    raise ValueError("Invalid independent workflow check")
                _bounded(check["expected"])
                if check["operator"]=="contains" and not _text(check["expected"]):raise ValueError("Contains needs a string")
                if check["operator"]=="one_of" and (not isinstance(check["expected"],list) or not check["expected"]):
                    raise ValueError("Alternatives required")
            # Verify the exact step grammar and role order with a temporary
            # source-bound contract; neither HTML nor expected values are run.
            bind_probe("",_contract("","validation",c),c["steps"])
        else:raise ValueError("Unsupported independent suite case kind")

def make_refinement_suite(plan,cases):
    handoff=generation_handoff(plan)
    if handoff["original_brief"] is None:raise ValueError("Independent suite needs original brief")
    _validate_cases(cases,{r["id"] for r in handoff["applicability_decisions"]})
    return _seal({"schema":SCHEMA,"plan_sha256":plan["plan_sha256"],"cases":deepcopy(cases),
                  "boundary":"Host-declared acceptance cases fixed before generation. Target links are contextual intent, not coverage certification."},"suite_sha256")

def check_suite(plan,suite):
    _check(suite,"suite_sha256")
    if suite!=make_refinement_suite(plan,suite["cases"]):raise ValueError("Suite belongs to another plan or was changed")

def _matches_selector(node,selector):
    if selector.startswith("#"):return node.attrs.get("id")==selector[1:]
    return all(node.attrs.get(key)==value for key,value in MARKER_PAIR.findall(selector))

def _presence(html,c,doc):
    nodes=[n for n in doc.nodes if not doc.in_inert(n) and _matches_selector(n,c["selector"])
           and (not c["visible_markup"] or not doc.hidden_markup(n))]
    return {"status":"PASS" if len(nodes)==c["expected_count"] else "FAIL",
            "level":"SOURCE_DIAGNOSTIC","observed":{"count":len(nodes),"selectors":[n.path for n in nodes][:100]},
            "expected":{"count":c["expected_count"],"visible_markup":c["visible_markup"]},
            "boundary":"Exact markup census only; CSS/rendered visibility and action effects are not established."}

def _workflow(html,suite,c,*,authorized,executable_path,viewport):
    contract=_contract(html,suite["suite_sha256"],c)
    binding=bind_probe(html,contract,c["steps"])
    if not authorized:
        return {"status":"UNOBSERVED","level":"NOT_EXECUTED","reason":"EXACT_CANDIDATE_NOT_AUTHORIZED_FOR_SCRIPT_EXECUTION",
                "contract_sha256":contract["contract_sha256"]}
    receipt=run_probe(html,contract,binding,trusted_html=True,executable_path=executable_path,viewport=viewport)
    row={"status":"UNOBSERVED","level":"NOT_EXECUTED","receipt":receipt,
         "contract_sha256":contract["contract_sha256"],"binding_sha256":binding["binding_sha256"]}
    trial=receipt.get("trial")
    if trial is None:return row
    _check(trial,"trial_sha256")
    if (trial["source_sha256"]!=_sha(html) or trial["contract_sha256"]!=contract["contract_sha256"] or
        trial["case_id"]!=c["id"] or trial["execution_level"]!="LOCAL_BROWSER_UI"):
        raise ValueError("Foreign independent workflow receipt")
    values=trial["observations"]
    result={role:_matches(check,values[role]["value"]) if role in values else None for role,check in c["checks"].items()}
    controls=(receipt.get("status")=="EXECUTED" and all(v is not None for v in result.values())
              and all(result.get(r) is True for r in ("baseline","trigger","positive_control")))
    effects=[v for role,v in result.items() if role not in ("baseline","trigger","positive_control")]
    status=("FAIL" if controls and any(v is False for v in effects) else
            "PASS" if controls and all(v is True for v in effects) else "UNOBSERVED")
    row.update(status=status,level="LOCAL_BROWSER_UI",comparisons=result,
               failed_roles=[r for r,v in result.items() if v is False],
               reason=None if status!="UNOBSERVED" else "CONTROL_OR_OUTCOME_NOT_ESTABLISHED")
    return row

def evaluate_suite(html,suite,*,authorized=False,executable_path=None,viewport=(1280,800)):
    """Evaluate fixed expectations against exact new source; never rewrite them."""
    _check(suite,"suite_sha256")
    if type(authorized) is not bool:raise ValueError("Explicit execution authorization required")
    doc=Document(html)
    if doc.truncated:raise ValueError("Incomplete markup census")
    rows=[]
    for c in suite["cases"]:
        result=_presence(html,c,doc) if c["kind"]=="SOURCE_PRESENCE" else _workflow(html,suite,c,authorized=authorized,executable_path=executable_path,viewport=viewport)
        rows.append({"id":c["id"],"intent":c["intent"],"kind":c["kind"],"target_ids":c["target_ids"],**result})
    return _seal({"schema":SCHEMA+".report","suite_sha256":suite["suite_sha256"],"source_sha256":_sha(html),
                  "cases":rows,"boundary":"Fixed independent local mock scenarios; not full workflow, product-domain or visual conformance."},"suite_report_sha256")
