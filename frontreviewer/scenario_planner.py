"""Compile HTML review evidence into traceable candidate experiments.

Semantic requirements are already derived by Principia; this layer selects
test procedures and missing prerequisites. It does not invent workflow facts.
"""
from collections import Counter,defaultdict
import json
from .html_extractor import sha
from .workflow_scenarios import value_vectors
from .value_validation import finite_number

SCHEMA="frontreviewer.scenario-plan/0.1"
PROCEDURES={
    "selection_target":(["reset","locate unique unselected row","sample eligible cell points independently","inspect aria-selected"],["rendered row","stable identity","explicit selection"]),
    "keyboard_selection":(["reset","locate selection control","focus","activate using keyboard","read selection and focus"],["rendered row","explicit keyboard route"]),
    "focus_restoration":(["reset","open explicitly linked dialog","dismiss via Escape","read active element"],["unique live opener","unique linked overlay"]),
    "nested_action_isolation":(["reset","select record","activate independently declared nested action","compare selection"],["nested action's intended effect"]),
    "draft_navigation":(["reset","edit valid distinct value on A","select B","return to A","compare draft and committed values"],["record identity","edit action","draft and committed state","navigation policy"]),
    "dismiss":(["reset","edit valid distinct value","dismiss","read draft and committed state"],["transaction boundary","dismiss action","independent committed state"]),
    "commit":(["reset","edit valid distinct value","commit","read committed state"],["explicit commit semantics","independent committed state"]),
    "edit_availability":(["reset","select explicitly edit-authorized record","read edit availability"],["independent permission","other enablement preconditions"]),
}
BROWSER={"selection_target","keyboard_selection","focus_restoration"}

def generate_html_plan(report,*,max_cases=1000):
    if type(max_cases) is not int or not 1<=max_cases<=5000:raise ValueError("Invalid plan budget")
    inv=report.get("rendered_inventory") or report["source_inventory"]
    src=report["source_inventory"]
    scenarios=[];seen=set();omitted=0
    def add(kind,subject,prop,source,steps,needs,status,**details):
        nonlocal omitted
        payload={"kind":kind,"subject":subject,"property":prop,"source":source,"steps":steps,"prerequisites":needs,"status":status,**details}
        ident=sha(json.dumps(payload,sort_keys=True,ensure_ascii=False,allow_nan=False))[:20]
        if ident in seen:return
        seen.add(ident)
        if len(scenarios)>=max_cases:omitted+=1;return
        scenarios.append({"id":"html-scenario:"+ident,**payload})
    active_keys={(r["subject"],r["property"],r["expected"]) for r in report["selected_audit"]["requirements"]}
    for lane,audit in [("active",report["selected_audit"])]+([("inactive_preview",report["inactive_preview"]["audit"])] if "inactive_preview" in report else []):
        for r in audit["requirements"]:
            if r["status"] not in {"unobserved","mismatch"}:continue
            if lane=="inactive_preview" and (r["subject"],r["property"],r["expected"]) in active_keys:continue
            if r["property"] in {"id_integrity","reference_integrity","source_name"}:continue
            steps,needs=PROCEDURES.get(r["property"],(["establish intent","execute independent probe","record actual observation"],["task-specific observation adapter"]))
            add("derived_requirement",r["subject"],r["property"],{"lane":lane,"proof":r["proof"],"inventory_sha256":inv["source_sha256"]},steps,needs,
                "BROWSER_PROBE_CANDIDATE" if r["property"] in BROWSER else "NEEDS_ADAPTER",expected=r["expected"])
    # Dialog trigger prerequisite is explicit, but dismissal semantics aren't.
    for c in inv["contexts"]:
        if c["kind"]=="dialog_trigger" and len(c.get("controlled_ids",[]))==1:
            steps,needs=PROCEDURES["focus_restoration"]
            add("explicit_trigger",c["subject"],"focus_restoration",{"selector":c["selector"],"inventory_sha256":inv["source_sha256"]},
                steps,needs,"BROWSER_PROBE_CANDIDATE",binding={"controlled_id":c["controlled_ids"][0]})
    # Candidate transaction groups: nearest region only. No facts are emitted
    # from labels, and forms or buttons in different regions are not joined.
    groups=defaultdict(list)
    for c in inv["controls"]:
        if not c["hidden_by_markup"] and c.get("region_subject") is not None:groups[c["region_subject"]].append(c)
    for region,controls in groups.items():
        fields=[c for c in controls if c["tag"] in ("input","select","textarea") and not c["disabled_declared"] and "readonly" not in c["declared_state"] and c["input_constraints"].get("type","text") not in ("hidden","button","submit","reset","image","file")]
        commits=[c for c in controls if set(c["action_hints"])&{"save","apply","update","submit","create","reserve"} and c["tag"]=="button"]
        dismisses=[c for c in controls if set(c["action_hints"])&{"cancel","discard","reset","close"} and c["tag"]=="button"]
        if not fields or not commits:continue
        binding={"editable_candidates":[c["selector"] for c in fields],"commit_candidates":[c["selector"] for c in commits],"dismiss_candidates":[c["selector"] for c in dismisses]}
        add("lexical_workflow_candidate",region,"commit",{"inventory_sha256":inv["source_sha256"]},
            PROCEDURES["commit"][0],PROCEDURES["commit"][1],"NEEDS_INTENT",binding=binding)
        if dismisses:add("lexical_workflow_candidate",region,"dismiss",{"inventory_sha256":inv["source_sha256"]},
                         PROCEDURES["dismiss"][0],PROCEDURES["dismiss"][1],"NEEDS_INTENT",binding=binding)
    # Native validity declarations are not proof of application validation.
    # Include hidden controls as conditional candidates, not active inputs.
    for c in inv["controls"]:
        if c["tag"] not in ("input","select","textarea") or "readonly" in c["declared_state"] or c["disabled_declared"]:continue
        constraints=c["input_constraints"];typ=constraints.get("type","text").lower()
        if typ in ("button","submit","reset","hidden","image","file","range","color"):continue
        vectors=[]
        if c.get("native_required_declared") and typ not in ("checkbox","radio"):
            vectors.append({"case":"empty","value":"","expected_validity_flag":"valueMissing"})
        if typ=="number":
            for name,flag,sign in (("min","rangeUnderflow",-1),("max","rangeOverflow",1)):
                n=finite_number(constraints.get(name))
                if n is not None:
                    v=n+sign*max(1,abs(n)*1e-12)
                    if finite_number(v) is not None and v!=n:vectors.append({"case":name,"value":str(v),"expected_validity_flag":flag})
        for vector in vectors:
            add("native_validity_candidate",c["subject"],"native_validity",{"inventory_sha256":inv["source_sha256"],"selector":c["selector"]},
                ["establish active native control","enter boundary value","read willValidate and validity flags without submission"],
                ["rendered active control","native validity adapter","input accepts the test value"],"NEEDS_BROWSER_ADAPTER",
                vector=vector,hidden_by_markup=c["hidden_by_markup"],boundary="Native control validity only; not a product commit verdict.")
    # Explicit field schemas produce invalid values, but the active context
    # and actual commit path remain prerequisites. No default value assumed.
    for model in src["declared_models"]:
        schemas=model.get("field_schemas",{})
        for context in model["contexts"]:
            if not context.get("validate_values"):continue
            for field in context["required_fields"]:
                schema=schemas.get(field)
                if not schema:continue
                _,vectors=value_vectors(schema,None)
                for vector in vectors:
                    add("declared_value_boundary",context["id"],"value_gate",{"model_source":model["source"],"field":field},
                        ["establish active field","establish clean valid baseline","enter single invalid value","attempt declared commit","read committed state"],
                        ["active context","actual field/commit binding","valid baseline","independent committed state"],
                        "NEEDS_ADAPTER",field=field,vector=vector,conditional=context.get("field_conditions",{}).get(field),
                        sweep_dependent=field in context.get("sweep_fields",[]))
    return {"schema":SCHEMA,"inventory_sha256":inv["source_sha256"],"scenarios":scenarios,"omitted_by_budget":omitted,
            "counts":dict(Counter(x["status"] for x in scenarios)),"kind_counts":dict(Counter(x["kind"] for x in scenarios)),
            "boundary":"Scenario candidates are not findings. Label-derived workflows require confirmed intent; model vectors are authored requirements, not observed values. Browser candidates require verified live targets."}
