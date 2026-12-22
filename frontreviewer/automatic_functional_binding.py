"""Automatic, evidence-gated binding of consequence verification scenarios.

Source event routes, concrete DOM candidates and generated template fragments
remain distinct. Expected outcomes are independent of the current handler:
only an explicit, bounded identity-output contract is auto-compiled in this
version; other semantics become host-resolution candidates, not repairs.
"""
from __future__ import annotations
from collections import Counter,defaultdict
from itertools import combinations
import json
import re
from .functional_gap_verification import _check,_seal,_sha,bind_case
from .functional_probe_runner import _selector,bind_probe
from .html_extractor import Document,MAX_BYTES
from .event_route_discovery import ATTR_VALUE

SCHEMA="frontreviewer.automatic-functional-binding/0.1"
MAX_SNAPSHOTS=8
MAX_VARIANTS=24
MAX_TEMPLATES=12
MARKER=re.compile(r"^data-[a-z][a-z0-9-]{0,60}$")
ID=re.compile(r"^[A-Za-z_][A-Za-z0-9_-]{0,119}$")
INT=re.compile(r"^-?\d{1,12}$")
def _graph_id(script,b):return "dd:"+_sha(script["id"]+"|"+b)[:24]
def _scenario_id(script,b):return "ds:"+_sha(_graph_id(script,b))[:24]

def snapshot(html,dom,*,name,origin):
    """Host-declared snapshot provenance, never a runtime authenticity claim."""
    if not isinstance(name,str) or not re.fullmatch("[A-Za-z0-9_.:-]{1,80}",name) or name=="source":raise ValueError("Invalid snapshot name")
    if origin not in ("LOCAL_BROWSER_UI_CAPTURE","SIMULATED_EVENT"):raise ValueError("Unknown snapshot provenance")
    if not isinstance(dom,str) or len(dom.encode())>MAX_BYTES:raise ValueError("Snapshot source budget")
    return _seal({"name":name,"origin":origin,"source_sha256":_sha(html),"dom_sha256":_sha(dom),"dom":dom},"snapshot_sha256")

def _surface(dom,name,origin):
    d=Document(dom);nodes=[n for n in d.nodes if not d.in_inert(n)]
    if d.truncated:raise ValueError("DOM budget exceeded")
    duplicate={i for i,_ in d.duplicate_attrs}
    def closed_dialog(n):return any(x.tag=="dialog" and "open" not in x.attrs for x in [n,*d.ancestors(n)])
    controls=[n for n in nodes if not closed_dialog(n) and n.index not in duplicate and not d.hidden_markup(n) and n.tag in ("input","button","select","textarea") and "disabled" not in n.attrs and "readonly" not in n.attrs and n.attrs.get("aria-disabled")!="true" and not any(x.tag=="fieldset" and "disabled" in x.attrs for x in d.ancestors(n))]
    idx=defaultdict(set)
    for n in nodes:
        for k,v in n.attrs.items():
            if (k=="id" or MARKER.fullmatch(k)) and ATTR_VALUE.fullmatch(v):idx[(k,v)].add(n.index)
    dialogs={n.index for n in nodes if ((n.tag=="dialog" and "open" in n.attrs) or n.attrs.get("aria-modal")=="true") and not d.hidden_markup(n)}
    return {"name":name,"origin":origin,"document":d,"nodes":nodes,"controls":controls,"duplicates":duplicate,"marker_index":idx,"open_dialogs":dialogs,"dom_sha256":_sha(dom)}

def _scope(surface,n):
    active=surface["open_dialogs"]
    for a in [n,*surface["document"].ancestors(n)]:
        if a.index in active:return "dialog:"+a.path
    return "background_with_open_dialog" if active else "page"


def _matches_atoms(a,atoms):
    return all(x["attribute"] in a and (x["value"] is None or a[x["attribute"]]==x["value"]) for x in atoms)

def _stable_selector(surface,n,atoms):
    a=n.attrs
    if n.index in surface["duplicates"]:return None
    ident=a.get("id","")
    if ID.fullmatch(ident) and len(surface["marker_index"].get(("id",ident),set()))==1:return "#"+ident
    required=sorted({x["attribute"] for x in atoms if x["attribute"]!="id"})
    if any(k not in a or not ATTR_VALUE.fullmatch(a[k]) for k in required) or len(required)>4:return None
    other=sorted(k for k,v in a.items() if MARKER.fullmatch(k) and ATTR_VALUE.fullmatch(v) and k not in required)[:12]
    for l in range(max(1,len(required)),5):
        for extra in combinations(other,l-len(required)):
            keys=required+list(extra)
            if not keys:continue
            if len(set.intersection(*(surface["marker_index"].get((k,a[k]),set()) for k in keys)))==1:
                return "".join(f'[{k}="{a[k]}"]' for k in keys)
    return None

def _integer(v):
    return int(v) if isinstance(v,str) and INT.fullmatch(v) else None

def _stimulus(surface,n):
    """Only authored finite constraints. Never invent a default business value."""
    a=n.attrs;tag=n.tag;typ=a.get("type","text").lower()
    if tag=="input" and typ=="number":
        lo,hi,base=map(_integer,(a.get("min"),a.get("max"),a.get("value")))
        step=_integer(a.get("step","1"))
        if None in (lo,hi,base,step) or step<=0 or not lo<=base<=hi or (base-lo)%step or str(base)!=a.get("value"):
            return {"status":"VALUE_UNDETERMINED","reason":"Require explicit integer bounds, valid baseline and step"}
        for alt in (base+step,base-step):
            if lo<=alt<=hi:return {"status":"AUTHORED_REVERSIBLE_OPTION","baseline":str(base),"alternate":str(alt),"action":"fill"}
        return {"status":"VALUE_UNDETERMINED","reason":"No distinct valid value"}
    if tag=="select" and "multiple" not in a:
        opts=[q for q in surface["document"].descendants(n) if q.tag=="option" and q.attrs.get("value") and "disabled" not in q.attrs and not any(x.tag=="optgroup" and "disabled" in x.attrs for x in surface["document"].ancestors(q))]
        selected=[q for q in opts if "selected" in q.attrs]
        if len(selected)!=1:return {"status":"VALUE_UNDETERMINED","reason":"Require explicit unique selected enabled option"}
        base=selected[0].attrs["value"];alts=sorted({q.attrs["value"] for q in opts if q.attrs["value"]!=base})
        if len(base)<=512 and alts and len(alts[0])<=512:return {"status":"AUTHORED_REVERSIBLE_OPTION","baseline":base,"alternate":alts[0],"action":"select"}
    return {"status":"VALUE_UNDETERMINED","reason":"No supported independently authored reversible stimulus"}

def _action(n,event):
    typ=n.attrs.get("type","text").lower()
    if n.tag=="button" and event=="click":return "click"
    if n.tag=="input":
        if typ=="checkbox" and event in ("input","change","click"):return "check/uncheck"
        if typ=="radio" and event in ("input","change","click"):return "check"
        if typ=="number" and event in ("input","change"):return "fill"
        if typ in ("text","search","email","tel","url","password") and event in ("input","change"):return "fill"
        if typ=="range" and event in ("input","change"):return "RANGE_INTERACTION_UNBOUND"
    if n.tag=="select" and event in ("input","change") and "multiple" not in n.attrs:return "select"
    if n.tag=="textarea" and event in ("input","change"):return "fill"
    return None

def _candidate(surface,n,r):
    selector=_stable_selector(surface,n,r["constraints"]);action=_action(n,r["event"])
    if not action:return None
    return {"surface":surface["name"],"scope":_scope(surface,n),"origin":surface["origin"],"selector":selector,"action":action,
            "status":"EXACT_SELECTOR_CANDIDATE" if selector else "AMBIGUOUS_SELECTOR",
            "tag":n.tag,"markers":{k:v for k,v in n.attrs.items() if k=="id" or MARKER.fullmatch(k)},"node_path":n.path,
            "stimulus":_stimulus(surface,n),"route":{"event":r["event"],"constraints":r["constraints"],"guard":r["guard"],"branch":r["branch"],"registration":r["registration"]},
            "boundary":"Candidate only: may-write/call route and snapshot markup do not establish real action effects."}

def _template_matches(t,atoms):
    known=t["literal_markers"];dyn=t["dynamic_markers"]
    return all((x["attribute"] in known and (x["value"] is None or known[x["attribute"]]==x["value"])) or x["attribute"] in dyn for x in atoms)

def _exact_target(surface,selector):
    if not selector or not selector.startswith("#"):return None
    rows=[n for n in surface["nodes"] if n.attrs.get("id")==selector[1:]]
    return rows[0] if len(rows)==1 and rows[0].index not in surface["duplicates"] and not surface["document"].hidden_markup(rows[0]) and not any(x.tag=="dialog" and "open" not in x.attrs for x in [rows[0],*surface["document"].ancestors(rows[0])]) else None

def _anchor_markup(html,n):
    # Document's line/column corresponds to the literal opening tag.
    lines=html.split("\n");start=sum(len(x)+1 for x in lines[:n.line-1])+n.col
    if not re.match(r"<"+re.escape(n.tag)+r"(?:\s|/?>)",html[start:start+100],re.I):return None
    # Quote-aware end so an attribute containing > isn't cut.
    quote=None
    for i in range(start,min(len(html),start+1600)):
        ch=html[i]
        if quote:
            if ch==quote:quote=None
        elif ch in "\"'":quote=ch
        elif ch==">":return {"start":start,"end":i+1,"quote":html[start:i+1]}
    return None

def _identity_contract(html,plan,case,source,root_id):
    """A source-declared output contract supplies an independent oracle.

    The current assignment/event handler is NOT used as the expected value.
    A missing listener can therefore produce a browser counterexample.
    """
    if case["domain_contract_required"] or case["capability"]!="refresh_or_label_projection" or not root_id:return None,"UNSUPPORTED_ORACLE"
    sk="#"+root_id;tk=case["binding_hints"]["target_selector_candidate"]
    if sk==tk:return None,"NOT_INDEPENDENT_SURFACES"
    a=_exact_target(source,sk);b=_exact_target(source,tk)
    if not a or not b or a not in source["controls"] or _scope(source,a)!=_scope(source,b) or _scope(source,a)=="background_with_open_dialog":return None,"SOURCE_SURFACE_UNRESOLVED"
    if b.tag!="output" or b.attrs.get("for","").split()!=[root_id] or b.attrs.get("data-projection")!="identity":return None,"NO_EXPLICIT_IDENTITY_ORACLE"
    stim=_stimulus(source,a)
    if stim["status"]!="AUTHORED_REVERSIBLE_OPTION":return None,"STIMULUS_UNDETERMINED"
    anchors=[_anchor_markup(html,n) for n in (a,b)]
    if any(x is None for x in anchors):return None,"SOURCE_ANCHORS_UNRESOLVED"
    _selector(sk);_selector(tk)
    initial,changed,act=stim["baseline"],stim["alternate"],stim["action"]
    def check(v,m):return {"operator":"eq","expected":v,"measurement":m}
    checks={"baseline":check({"text":initial,"value":initial},"Read declared identity output and source value before mutation"),
            "trigger":check(changed,"Read authoritative mock input value after mutation"),
            "projection_current_or_stale":check(changed,"Read separate identity output after mutation"),
            "authoritative_state_preserved":check(changed,"Re-read authoritative input, not the projection"),
            "positive_control":check({"text":initial,"value":initial},"Read declared output and source after restoring valid authored input")}
    app={"decision":"APPLICABLE_TO_MOCK","reason":"Explicit output for a unique native input with data-projection=identity; authored finite reversible input values. The mock input value is the authority only for this scoped projection.","anchors":anchors}
    contract=bind_case(html,plan,case["id"],checks=checks,applicability=app)
    def measure(role,sel,read):return {"role":role,"selector":sel,"read":read,"action":"measure","require_visible":True}
    def pair(role):return {**measure(role,tk,"text_value_pair"),"value_selector":sk}
    def edit(v):return [{"action":act,"selector":sk,"value":v}]+([{"action":"blur","selector":sk}] if act=="fill" else [])
    steps=[pair("baseline"),*edit(changed),measure("trigger",sk,"value"),
           measure("projection_current_or_stale",tk,"text"),measure("authoritative_state_preserved",sk,"value"),
           *edit(initial),pair("positive_control")]
    return {"contract":contract,"binding":bind_probe(html,contract,steps),"oracle":"EXPLICIT_IDENTITY_OUTPUT"},"AUTO_BOUND"

def discover_functional_bindings(html,plan,dependency_report,*,snapshots=()):
    _check(plan,"plan_sha256");_check(dependency_report,"report_sha256")
    source_hash=_sha(html)
    if plan["source_sha256"]!=source_hash or dependency_report["source_sha256"]!=source_hash:raise ValueError("Foreign source")
    if len(snapshots)>MAX_SNAPSHOTS:raise ValueError("Snapshot budget")
    surfaces=[_surface(html,"source","SOURCE_MARKUP")];names={"source"}
    for s in snapshots:
        _check(s,"snapshot_sha256")
        if s["source_sha256"]!=source_hash or s["dom_sha256"]!=_sha(s["dom"]) or s["name"] in names or s["origin"] not in ("LOCAL_BROWSER_UI_CAPTURE","SIMULATED_EVENT"):raise ValueError("Invalid snapshot")
        names.add(s["name"]);surf=_surface(s["dom"],s["name"],s["origin"]);surf["snapshot_sha256"]=s["snapshot_sha256"];surfaces.append(surf)
    source=surfaces[0];scripts=dependency_report["scripts"];cases=[];auto=[];omitted=0
    # Cache route/selector joins once per source-bound route and surface.
    cache={}
    def route_candidates(sc,r):
        nonlocal omitted
        k=(sc["id"],r["event"],r["registration"]["start"],r["branch"]["start"],json.dumps(r["constraints"],sort_keys=True))
        if k in cache:return cache[k]
        out=[]
        for s in surfaces:
            for n in s["controls"]:
                if r["tag_hint"] not in ("any",n.tag) or not _matches_atoms(n.attrs,r["constraints"]):continue
                x=_candidate(s,n,r)
                if x:
                    if len(out)>=MAX_VARIANTS:omitted+=1;continue
                    out.append(x)
        cache[k]=out;return out
    for case in plan["cases"]:
        roots=[];root_id=None;actions=[];operations=[];templates=[];target=[]
        tk=case["binding_hints"]["target_selector_candidate"]
        for s in surfaces:
            n=_exact_target(s,tk)
            if n:target.append({"surface":s["name"],"scope":_scope(s,n),"origin":s["origin"],"selector":tk,"node_path":n.path,"reads":["text","visible"]+(["attribute"] if any(MARKER.fullmatch(k) for k in n.attrs) else [])})
        for sc in scripts:
            if sc.get("status")!="PARSED":continue
            for b in sc.get("symbols",{}):
                if _scenario_id(sc,b)==case["scenario_id"]:roots.append((sc,b))
            # Literal DOM source is bound by the exact scenario ID, not the label alone.
            label=case["root"]
            if isinstance(label,str) and label.startswith("#") and ID.fullmatch(label[1:]) and _scenario_id(sc,"dominput:"+label[1:])==case["scenario_id"]:
                roots.append((sc,"dominput:"+label[1:]));root_id=label[1:]
            opids={f for f in sc.get("functions",{}) if _graph_id(sc,"operation:"+f)==case["target"]}
            if opids:
                for r in sc.get("event_routes",[]):
                    if opids.intersection(r.get("may_call",[])):operations.extend(route_candidates(sc,r))
        for sc,b in roots:
            for r in sc.get("event_routes",[]):
                if b.startswith("dominput:"):
                    ident=b.removeprefix("dominput:")
                    relevant=any(a["attribute"]=="id" and a["value"]==ident for a in r["constraints"])
                else:relevant=b in r["may_write"]
                if not relevant:continue
                # Commit/dispatch candidates are operation variants, never
                # automatically selected as upstream value edits.
                if any(a["attribute"]=="data-action" for a in r["constraints"]):continue
                actions.extend(route_candidates(sc,r))
                for t in sc.get("template_markers",[]):
                    if _template_matches(t,r["constraints"]):
                        templates.append({"template":t,"event":r["event"],"constraints":r["constraints"],"status":"UNINSTANTIATED_TEMPLATE"})
        def trim(rows,limit):
            nonlocal omitted
            unique={}
            for row in rows:
                k=json.dumps(row,sort_keys=True)
                unique.setdefault(k,row)
            omitted+=max(0,len(unique)-limit)
            return list(unique.values())[:limit]
        actions=trim(actions,MAX_VARIANTS);operations=trim(operations,MAX_VARIANTS);templates=trim(templates,MAX_TEMPLATES)
        result,oracle=_identity_contract(html,plan,case,source,root_id)
        if result:auto.append({"case_id":case["id"],**result})
        pairs={(x["surface"],x["scope"]) for x in actions if x["selector"] and x["scope"]!="background_with_open_dialog"}.intersection((y["surface"],y["scope"]) for y in target+operations if y["selector"] and y["scope"]!="background_with_open_dialog")
        paired=sorted({s for s,_ in pairs})
        if case["domain_contract_required"]:state="DOMAIN_UNDETERMINED"
        elif result:state="AUTO_BOUND"
        elif paired:state="CANDIDATE_PAIR_REQUIRES_ORACLE"
        elif actions or operations:state="ACTION_CANDIDATES_ONLY"
        elif target:state="TARGET_ONLY"
        elif templates:state="TEMPLATE_ONLY"
        else:state="NO_BINDING"
        cases.append({"case_id":case["id"],"lane":case["lane"],"root":case["root"],"owner":case["owner"],"capability":case["capability"],"status":state,
                      "root_action_candidates":actions,"operation_candidates":operations,"target_candidates":target,"template_candidates":templates,"same_surface_pairs":paired,
                      "oracle_status":oracle,"automatic_contract_sha256":result["contract"]["contract_sha256"] if result else None})
    return _seal({"schema":SCHEMA,"source_sha256":source_hash,"plan_sha256":plan["plan_sha256"],"dependency_sha256":dependency_report["report_sha256"],
                  "surfaces":[{"name":s["name"],"origin":s["origin"],"dom_sha256":s["dom_sha256"],"snapshot_sha256":s.get("snapshot_sha256")} for s in surfaces],"cases":cases,"automatic_bindings":auto,
                  "counts":dict(Counter(c["status"] for c in cases)),"omitted_candidate_occurrences":omitted,
                  "release_gate":"NOT_EXECUTED","boundary":"Candidate routes and templates are hypotheses. Auto-compiled identity contracts are scoped to explicit mock markup; no browser execution, persistence, actual domain or applicability verification occurs here."},"binding_report_sha256")

def run_automatic_bindings(html,plan,dependency_report,binding_report,*,trusted_html=False,executable_path=None,limit=12):
    """Explicit opt-in execution; only independently recompiled auto contracts.

    Imported candidate selectors and guessed expectations are never executed.
    A fresh local offline context is used by the existing runner per case.
    """
    if trusted_html is not True:raise ValueError("Explicit trust in local executable HTML required")
    if type(limit) is not int or not 1<=limit<=24:raise ValueError("Invalid automatic execution budget")
    _check(binding_report,"binding_report_sha256")
    fresh=discover_functional_bindings(html,plan,dependency_report)
    if binding_report["source_sha256"]!=fresh["source_sha256"] or binding_report["plan_sha256"]!=fresh["plan_sha256"] or binding_report["dependency_sha256"]!=fresh["dependency_sha256"] or binding_report["automatic_bindings"]!=fresh["automatic_bindings"]:
        raise ValueError("Automatic bindings must recompile exactly from the source")
    from .functional_probe_runner import run_probe
    contracts=[];trials=[];receipts=[]
    for item in fresh["automatic_bindings"][:limit]:
        result=run_probe(html,item["contract"],item["binding"],trusted_html=True,executable_path=executable_path)
        receipts.append({"case_id":item["case_id"],"execution":result})
        contracts.append(item["contract"])
        if result["trial"] is not None:trials.append(result["trial"])
        if result["status"]=="UNAVAILABLE":break
    return {"contracts":contracts,"trials":trials,"executions":receipts,
            "unattempted":len(fresh["automatic_bindings"])-len(receipts),
            "status":"NOT_EXECUTED" if not receipts else "EXECUTION_UNAVAILABLE" if any(x["execution"]["status"]=="UNAVAILABLE" for x in receipts) else "EXECUTION_ATTEMPTED",
            "boundary":"Execute only trusted local mock declarations; the functional verification engine classifies resulting observations separately."}
