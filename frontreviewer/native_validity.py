"""Native HTML boundary probes. Test browser validity flags, never commit state."""
from __future__ import annotations
from collections import Counter
import json
from .value_validation import finite_number
from .html_extractor import sha

SUPPORTED_INPUTS={"text","search","tel","url","email","number","password"}

def candidates(inventory):
    """Shared planner/runner source. Only native constraints with explicit scope."""
    out=[]
    for c in inventory["controls"]:
        if c["tag"] not in ("input","select","textarea") or "readonly" in c["declared_state"] or c["disabled_declared"]:continue
        a=c["input_constraints"];typ=a.get("type","text").lower()
        if c["tag"]=="input" and typ not in SUPPORTED_INPUTS:continue
        # Compound/select/multiple controls require a separate activation adapter.
        if "multiple" in a:continue
        vectors=[]
        if c.get("native_required_declared") and c["tag"] in ("input","textarea"):
            vectors.append({"case":"empty","value":"","expected_validity_flag":"valueMissing","attribute":"required","attribute_value":""})
        if c["tag"]=="input" and typ=="number":
            for attr,flag,sign in (("min","rangeUnderflow",-1),("max","rangeOverflow",1)):
                n=finite_number(a.get(attr))
                if n is not None:
                    v=n+sign*max(1,abs(n)*1e-12)
                    if finite_number(v) is not None and v!=n:
                        vectors.append({"case":attr,"value":str(v),"expected_validity_flag":flag,"attribute":attr,"attribute_value":a[attr]})
        for vector in vectors:
            payload={"subject":c["subject"],"selector":c["selector"],"tag":c["tag"],"type":typ,
                     "source_sha256":inventory["source_sha256"],"vector":vector,"hidden_by_markup":c["hidden_by_markup"]}
            out.append({"id":"native:"+sha(json.dumps(payload,sort_keys=True))[:20],**payload})
    return out

_READ_JS=r"""el => ({tag:el.localName,type:el.type,willValidate:el.willValidate,
  disabled:el.matches(':disabled'),readOnly:!!el.readOnly,required:el.hasAttribute('required'),
  min:el.getAttribute('min'),max:el.getAttribute('max'),multiple:el.hasAttribute('multiple'),
  // Never include the input's baseline value in exported evidence.
  valueMissing:el.validity.valueMissing,rangeUnderflow:el.validity.rangeUnderflow,
  rangeOverflow:el.validity.rangeOverflow,valid:el.validity.valid})"""

def _established(state,c):
    v=c["vector"]
    if state.get("tag")!=c["tag"] or state.get("willValidate") is not True or state.get("disabled") or state.get("readOnly") or state.get("multiple"):return False
    if c["tag"]=="input" and state.get("type")!=c["type"]:return False
    return state.get("required") is True if v["attribute"]=="required" else state.get(v["attribute"])==v["attribute_value"]

def sample_native_trial(case,new_page):
    """Fresh page, fill only, no click/submit. new_page -> (context, page).

    Failure to establish the live constraint or exact test value abstains.
    """
    evidence={"source_sha256":case["source_sha256"],"selector":case["selector"],"vector":case["vector"],
              "source_kind":"EXECUTED_BROWSER_NATIVE_VALIDITY","boundary":"Sampled native control validity only, no application submission."}
    result={"id":case["id"],"subject":case["subject"],"property":"native_validity","status":"unobserved","evidence":evidence}
    if case["hidden_by_markup"]:
        evidence["reason"]="hidden source control requires activation";return result
    context=None
    try:
        context,page=new_page()
        locator=page.locator(case["selector"])
        if locator.count()!=1 or not locator.is_visible() or not locator.is_enabled():
            evidence["reason"]="unique visible enabled control not established";return result
        # Bind to actual DOM element identity in this fresh page; a replaced
        # node after calling fill is not silently treated as the same element.
        handle=locator.element_handle()
        if handle is None:
            evidence["reason"]="element handle unavailable";return result
        initial=handle.evaluate(_READ_JS);evidence["before"]=initial
        if not _established(initial,case):
            evidence["reason"]="live native constraint precondition not established";return result
        handle.fill(case["vector"]["value"])
        after=handle.evaluate(_READ_JS);evidence["after"]=after
        if not handle.evaluate("el=>el.isConnected") or not _established(after,case):
            evidence["reason"]="control or constraint changed after input";return result
        if not page.evaluate("(selector)=>document.querySelectorAll(selector).length===1",case["selector"]) or not handle.evaluate("(el,selector)=>el===document.querySelector(selector)",case["selector"]):
            evidence["reason"]="selector identity changed after input";return result
        actual=handle.evaluate("el=>el.value")
        target=case["vector"]["value"]
        accepted=(actual==target)
        if case["type"]=="number" and target!="":
            accepted=finite_number(actual) is not None and finite_number(actual)==finite_number(target)
        evidence["test_value_accepted"]=accepted
        if not accepted:
            evidence["reason"]="test value rejected or normalized";return result
        flag=after.get(case["vector"]["expected_validity_flag"])
        if type(flag) is not bool or type(after.get("valid")) is not bool:
            evidence["reason"]="native flag unavailable";return result
        result["status"]="pass" if flag and after.get("valid") is False else "mismatch"
        evidence["reason"]="measured expected native flag and invalidity" if result["status"]=="pass" else "expected native validity behavior not observed"
        return result
    except Exception as exc:
        evidence["reason"]="native trial unavailable: "+type(exc).__name__
        return result
    finally:
        if context is not None:context.close()

def sample_native_trials(inventory,new_page,*,budget):
    if type(budget) is not int or budget<0:raise ValueError("Invalid native trial budget")
    planned=candidates(inventory);trials=[];used=0
    for c in planned:
        if c["hidden_by_markup"]:
            trials.append(sample_native_trial(c,new_page));continue
        if used>=budget:
            trials.append({"id":c["id"],"subject":c["subject"],"property":"native_validity","status":"unobserved",
                           "evidence":{"source_sha256":c["source_sha256"],"selector":c["selector"],"vector":c["vector"],"reason":"interaction budget"}})
            continue
        used+=1;trials.append(sample_native_trial(c,new_page))
    return {"trials":trials,"counts":dict(Counter(t["status"] for t in trials)),"used":used,
            "boundary":"Separate native validity lane, not Principia product validation or application commit results."}
