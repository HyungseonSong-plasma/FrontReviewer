"""Scoped change-impact closure over typed state dependencies.

FrontReviewer owns the state/relationship adapter, consequence policy and
implementation handoff. Principia derives local transition obligations.
The graph driver computes a finite fixed point; it never mutates app state.
"""
from __future__ import annotations
from collections import Counter,defaultdict,deque
from functools import lru_cache
from hashlib import sha256
import json
import re
from principia import audit,rule

SCHEMA="frontreviewer.consequence-reasoning/0.1"
ID=re.compile(r"^[A-Za-z0-9_.:-]{1,140}$")
IMPACTS=("identity_may_change","value_may_change","capacity_may_change","feasibility_may_change","eligibility_may_change",
         "provenance_may_change","permission_may_change","presentation_may_change","draft_only_change")
# Relation, triggering impact, propagated possibility, required capabilities.
# An impact is hypothetical; none of these rows asserts an actual mutation.
MATRIX=[]
def _rows(relation,impacts,out,*caps):
    for x in impacts:MATRIX.append((relation,x,out if out!="same" else x,caps))
_rows("identity_reference",["identity_may_change"],"identity_may_change","reconcile_identity")
_rows("derived_value",["identity_may_change","value_may_change"],"value_may_change","recompute_or_mark_stale")
_rows("capacity_allocation",["identity_may_change","value_may_change","capacity_may_change"],"feasibility_may_change","revalidate_shared_allocation")
_rows("requires_valid_state",["identity_may_change","value_may_change","capacity_may_change","feasibility_may_change","eligibility_may_change","provenance_may_change","permission_may_change"],"eligibility_may_change","revalidate_prerequisite","explain_prerequisite")
_rows("result_provenance",["identity_may_change","value_may_change","feasibility_may_change","eligibility_may_change","provenance_may_change"],"provenance_may_change","bind_result_revision")
_rows("state_projection",[x for x in IMPACTS if x!="draft_only_change"],"presentation_may_change","refresh_or_label_projection")
_rows("permission_scope",["permission_may_change"],"eligibility_may_change","recheck_authority")
RELATIONS=tuple(sorted({r[0] for r in MATRIX}))
DESIGN={
 "reconcile_identity":("Reconcile dependent selections, mappings and overrides against the new identity/revision; do not silently transfer them.","Change the source identity or membership; confirm stale references cannot bind to a different item."),
 "recompute_or_mark_stale":("Recalculate the derived state or explicitly mark it stale until refreshed.","Change an input used by the dependent view and check that it is recomputed or identified as stale."),
 "revalidate_shared_allocation":("Revalidate simultaneous allocations against the known shared-capacity policy; keep unknown solver or overcommit rules unresolved.","Change generated work membership or capacity; test whether the plan remains valid under the verified accounting policy."),
 "revalidate_prerequisite":("Revalidate the affected prerequisite before committing or performing the consequential operation; do not mutate published state on a failed check.","Change the prerequisite after configuration, attempt the dependent commit/operation, and check that invalid state cannot be published."),
 "explain_prerequisite":("Present current prerequisite readiness and an actionable route to resolve stale or invalid state before the affected operation.","Make the prerequisite stale without attempting the operation; confirm its owner shows the problem and how to resolve it. Restore readiness and verify the indication updates."),
 "bind_result_revision":("Keep prior results attached to the input revision that produced them; distinguish them from current inputs instead of silently relabeling or deleting history.","Change the inputs after results exist; verify historical results retain original provenance and are not presented as current."),
 "refresh_or_label_projection":("Refresh the non-authoritative representation or label its revision/readiness; it must not write back to the authoritative state.","Change upstream state and check that the dependent display updates while independent stored data is unchanged."),
 "recheck_authority":("Recheck the actual authorization contract before allowing an affected operation. The interface is not an authorization boundary.","Change the verified permission state and verify both availability and independent enforcement against the real policy."),
}
RULES=tuple(r for relation,impact,out,caps in MATRIX for r in (
    rule("CQ."+relation+"."+impact+".propagate",[("relation",relation),("impact",impact)],("requires:next_impact",out),"Propagate a potential dependent-state impact across the typed relation."),
    *(rule("CQ."+relation+"."+impact+"."+cap,[("relation",relation),("impact",impact)],("requires:"+cap,"required"),DESIGN[cap][0]) for cap in caps)
))
def _digest(x):return sha256(json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(",",":")).encode()).hexdigest()
def _seal(body,key):return {**body,key:_digest(body)}
def _check(x,key):
    if not isinstance(x,dict) or x.get(key)!=_digest({k:v for k,v in x.items() if k!=key}):raise ValueError("Invalid or changed graph/report")
def _id(x):return isinstance(x,str) and bool(ID.fullmatch(x))
def _text(x,n=500):return isinstance(x,str) and 0<len(x.strip())<=n and len(x)<=n
def _validate_graph(nodes,edges,scenarios):
    if not all(isinstance(x,list) for x in (nodes,edges,scenarios)) or len(nodes)>256 or len(edges)>512 or len(scenarios)>64:
        raise ValueError("Graph budget exceeded")
    by={};edgeids=set();scids=set()
    for n in nodes:
        if not isinstance(n,dict) or set(n)!={"id","scope","owner","label","capabilities","evidence"} or not _id(n["id"]) or n["id"] in by or not _id(n["scope"]) or not _text(n["owner"]) or not _text(n["label"]):
            raise ValueError("Invalid node")
        if not isinstance(n["capabilities"],dict) or any(k not in DESIGN or not _text(v,1000) for k,v in n["capabilities"].items()) or not isinstance(n["evidence"],dict):
            raise ValueError("Invalid node declaration")
        by[n["id"]]=n
    for e in edges:
        if not isinstance(e,dict) or set(e)!={"id","source","target","relation","evidence","conditional_dependency"} or not _id(e["id"]) or e["id"] in edgeids or e["source"] not in by or e["target"] not in by or e["relation"] not in RELATIONS:
            raise ValueError("Invalid dependency edge")
        if by[e["source"]]["scope"]!=by[e["target"]]["scope"]:
            raise ValueError("Cross-scope pooling is prohibited; explicitly model a shared owning scope")
        if not isinstance(e["evidence"],dict) or (e["conditional_dependency"] is not None and not _text(e["conditional_dependency"],1000)):
            raise ValueError("Invalid edge evidence or dependency")
        edgeids.add(e["id"])
    for s in scenarios:
        if not isinstance(s,dict) or set(s)!={"id","node","impact","description","evidence"} or not _id(s["id"]) or s["id"] in scids or s["node"] not in by or s["impact"] not in IMPACTS or not _text(s["description"],1000) or not isinstance(s["evidence"],dict):
            raise ValueError("Invalid scenario")
        scids.add(s["id"])
    return by

def _graph(source_kind,source_sha,nodes,edges,scenarios,*,adapter_status="COMPLETE_SUPPORTED_SCOPE",omitted_scopes=0):
    _validate_graph(nodes,edges,scenarios)
    return _seal({"schema":SCHEMA+".graph","source_kind":source_kind,"source_sha256":source_sha,
                  "nodes":nodes,"edges":edges,"scenarios":scenarios,"adapter_status":adapter_status,"omitted_scopes":omitted_scopes,
                  "boundary":"Directed semantic dependency, not navigation. Every scenario describes possible change, not observed mutation."},"graph_sha256")

def make_graph_task(source):
    """Host-only task for an existing brief or source text; not a search query."""
    if not _text(source,8*1024*1024):raise ValueError("Need bounded nonempty source")
    return {"source":source,"source_sha256":sha256(source.encode()).hexdigest(),"relations":list(RELATIONS),"impacts":list(IMPACTS),
            "node_schema":{"id":"unique token","scope":"owning workflow token","owner":"owning page or component","label":"semantic state","capabilities":"declared capability IDs/policies only","evidence":"exact source span"},
            "edge_schema":{"id":"unique token","source":"upstream node","target":"dependent node","relation":"one typed relation","evidence":"exact source span","conditional_dependency":"null or unestablished domain contract"},
            "scenario_schema":{"id":"unique token","node":"root state","impact":"potential semantic change","description":"change scenario","evidence":"exact source span"},
            "instructions":["Infer only relevant semantic dependencies, not arbitrary navigation paths. Scope independent workflows separately.",
                            "Every evidence object contains start, end and quote anchored exactly in source. A source anchor establishes provenance, not interpretation truth.",
                            "Use conditional_dependency when a relationship rests on unknown domain behavior. Never infer real backend execution, permissions, hardware limits or result validity from UI labels."]}

def graph_from_mapping(source,mapping):
    """Compile exact-span host interpretations of arbitrary domain graphs."""
    task=make_graph_task(source)
    if not isinstance(mapping,dict) or set(mapping)!={"nodes","edges","scenarios"}:raise ValueError("Malformed mapping")
    import copy
    data=copy.deepcopy(mapping)
    _validate_graph(data["nodes"],data["edges"],data["scenarios"])
    for x in data["nodes"]+data["edges"]+data["scenarios"]:
        e=x["evidence"]
        if set(e)!={"start","end","quote"}:raise ValueError("Exact-span evidence required")
        a,b=e["start"],e["end"]
        if type(a) is not int or type(b) is not int or not (0<=a<b<=len(source)) or b-a>1600 or e["quote"]!=source[a:b]:
            raise ValueError("Evidence not anchored to source")
    return _graph("HOST_INTERPRETATION",task["source_sha256"],data["nodes"],data["edges"],data["scenarios"])

def graph_from_static_mapping(source,mapping,*,incomplete,omitted_scopes=0):
    """Static source hypotheses never become declared or verified capabilities."""
    graph=graph_from_mapping(source,mapping)
    if any(not e["conditional_dependency"] for e in graph["edges"]):
        raise ValueError("Static dependencies require explicit limitations")
    return _graph("STATIC_DEPENDENCY_HYPOTHESIS",graph["source_sha256"],graph["nodes"],graph["edges"],graph["scenarios"],
                  adapter_status="INCOMPLETE_SCOPE_BUDGET" if incomplete else "COMPLETE_SUPPORTED_SCOPE",omitted_scopes=omitted_scopes)

def graph_from_inventory(inventory,functional_report=None):
    """Bootstrap from the existing declared workset→bounded resource family.

    A save edge is inferred only from a declared available save_settings
    effect on this owning context, not from a generic navigation action.
    """
    if functional_report is None:
        from .functional_completion import infer_functional_gaps
        functional_report=infer_functional_gaps(inventory)
    nodes=[];edges=[];scenarios=[];omitted=0;omitted_commit_edges=0
    for i,w in enumerate(functional_report["workflows"]):
        scope=f"workflow:{i}"
        # Bound the automatic adapter; an incomplete result is explicitly
        # marked rather than silently sampling arbitrary workflows.
        if i>=12:
            omitted+=1;continue
        evidence={"source":w["source"],"edge":w["edge"],"upstream":w["upstream"],"downstream":w["downstream"]}
        up=w["upstream"]["id"];down=w["downstream"]["id"]
        known={x["capability"]:x["declared_policy"] for x in w["capabilities"] if x.get("declared_policy")}
        caps={}
        if "plan_reconciliation" in known:caps["reconcile_identity"]=known["plan_reconciliation"]
        if "capacity_feasibility" in known:caps["revalidate_shared_allocation"]=known["capacity_feasibility"]
        def node(name,owner,label,cap=None):
            ident=f"{scope}:{name}";nodes.append({"id":ident,"scope":scope,"owner":owner,"label":label,"capabilities":cap or {},"evidence":evidence})
            return ident
        def edge(name,source,target,relation,dep=None,ev=None):
            edges.append({"id":f"{scope}:{name}","source":source,"target":target,"relation":relation,"evidence":ev or evidence,"conditional_dependency":dep})
        def scenario(name,node,impact,description):
            scenarios.append({"id":f"{scope}:{name}","node":node,"impact":impact,"description":description,"evidence":evidence})
        work=node("workset",up,"Generated workset")
        budget=node("budget",down,"Shared compute budget")
        plan=node("plan",down,"Execution allocation plan",caps)
        edge("item_revision",work,plan,"identity_reference")
        edge("item_demand",work,plan,"capacity_allocation","Actual scheduling/accounting contract")
        edge("budget_demand",budget,plan,"capacity_allocation","Actual scheduling/accounting contract")
        # The workset-specific model is identified by its source, not by a
        # similarly named context in another embedded model.
        commit_count=0
        for m in inventory["declared_models"]:
            if m["source"]!=w["source"]:continue
            c=next((c for c in m["contexts"] if c["id"]==up),None)
            if not c:continue
            for j,action in enumerate(c.get("required_actions",[])+c.get("optional_actions",[])):
                op=m["operation_specs"].get(action,{})
                if op.get("effect")!="save_settings" or op.get("availability")!="available":continue
                if commit_count>=16:
                    omitted_commit_edges+=1;continue
                commit_count+=1
                ev={**evidence,"commit_action":action,"declared_effect":op["effect"]}
                declared=c.get("functional_capabilities",{})
                cap={}
                if isinstance(declared,dict):
                    for k in ("revalidate_prerequisite","explain_prerequisite"):
                        entry=declared.get(k)
                        if isinstance(entry,dict) and _text(entry.get("policy"),1000):cap[k]=entry["policy"]
                target=node(f"commit:{j}",up,"Configuration commit",cap)
                edge(f"preflight:{j}",plan,target,"requires_valid_state",None,ev)
        scenario("workset_revision",work,"identity_may_change","Change the generated workset identity, count, or identity-bearing parameters.")
        scenario("budget_change",budget,"capacity_may_change","Change the shared resource budget.")
        scenario("plan_commit",plan,"value_may_change","Apply a new allocation plan to the current workset.")
        scenario("draft_edit",plan,"draft_only_change","Edit and abandon an uncommitted resource-plan draft.")
    return _graph("DECLARED_WORKFLOW_ADAPTER",inventory.get("source_sha256"),nodes,edges,scenarios,adapter_status="INCOMPLETE_SCOPE_BUDGET" if omitted or omitted_commit_edges else "COMPLETE_SUPPORTED_SCOPE",omitted_scopes=omitted)

def graph_from_specification(plan):
    """Provisional graph from independently scoped, existing brief hypotheses.

    Introduces virtual downstream states only where the current specification
    already proposes the underlying workflow concept. No cross-scope joining.
    """
    _check(plan,"plan_sha256")
    nodes=[];edges=[];scenarios=[];omitted=0
    by=defaultdict(set)
    for d in plan["decisions"]:by[d["scope"]].add(d["capability"])
    for i,s in enumerate(plan["scopes"]):
        kind=s["kind"];caps=by[s["id"]]
        if kind not in ("batch_workset","record_collection"):continue
        if len(scenarios)>=60:
            omitted+=1;continue
        scope=f"hypothesis:{i}";ev={"scope":s,"capability_candidates":sorted(caps),"basis":"PROVISIONAL_DESIGN_HYPOTHESIS"}
        def node(n,owner,label):
            ident=f"{scope}:{n}";nodes.append({"id":ident,"scope":scope,"owner":owner,"label":label,"capabilities":{},"evidence":ev});return ident
        def edge(n,a,b,r,dep=None):
            edges.append({"id":f"{scope}:{n}","source":a,"target":b,"relation":r,"evidence":ev,"conditional_dependency":dep})
        def scenario(n,a,impact,desc):
            scenarios.append({"id":f"{scope}:{n}","node":a,"impact":impact,"description":desc,"evidence":ev})
        if kind=="batch_workset" and "resource_planning_hypothesis" in caps:
            work=node("workset","Workset configuration","Generated workset")
            allocation=node("allocation","Resource planning (proposed)","Work-item allocation plan")
            gate=node("commit","Configuration preflight (proposed)","Workset plan commit eligibility")
            dep="A resource-constrained, operator-relevant workset execution contract must apply."
            edge("identity",work,allocation,"identity_reference",dep)
            edge("capacity",work,allocation,"capacity_allocation",dep)
            edge("preflight",allocation,gate,"requires_valid_state",dep)
            scenario("workset_change",work,"identity_may_change","If generated work membership or identity changes.")
        elif kind=="record_collection" and "discover_records" in caps:
            collection=node("collection","Collection view","Available records")
            selection=node("selection","Record inspection","Selected record identity")
            display=node("display","Record inspection","Selected record representation")
            edge("selection",collection,selection,"identity_reference")
            edge("display",selection,display,"state_projection")
            scenario("membership",collection,"identity_may_change","If available record membership or selection identity changes.")
    return _graph("PROVISIONAL_SPECIFICATION_ADAPTER",_digest({"brief":plan["brief"],"scope_ids":[s["id"] for s in plan["scopes"]]}),nodes,edges,scenarios,adapter_status="INCOMPLETE_SCOPE_BUDGET" if omitted else "COMPLETE_SUPPORTED_SCOPE",omitted_scopes=omitted)

@lru_cache(maxsize=128)
def _local(relation,impact):
    r=audit([("edge","relation",relation),("edge","impact",impact)],[],RULES,rule_order="declared")["requirements"]
    next_imp=[x for x in r if x["property"].removeprefix("requires:")=="next_impact"]
    caps=[x for x in r if x["property"].removeprefix("requires:")!="next_impact"]
    # No transition = no impact propagation, including draft edits.
    if not r:return None
    if len(next_imp)!=1 or next_imp[0]["expected"] not in IMPACTS:raise RuntimeError("Non-exclusive graph transition")
    return next_imp[0],caps

def analyze_consequences(graph):
    """Finite impact closure, deterministic provenance and generic handoff."""
    _check(graph,"graph_sha256")
    by=_validate_graph(graph["nodes"],graph["edges"],graph["scenarios"])
    outgoing=defaultdict(list)
    for e in graph["edges"]:outgoing[e["source"]].append(e)
    results=[];global_requirements={}
    for s in graph["scenarios"]:
        root=(s["node"],s["impact"],());queue=deque([root]);paths={root:[]};visits=[];requirements={};transitions=[];truncated=False
        while queue:
            node,impact,prior_dependencies=queue.popleft();path=paths[(node,impact,prior_dependencies)];visits.append({"node":node,"impact":impact,"path":path,"conditional_dependencies":list(prior_dependencies)})
            for edge in sorted(outgoing[node],key=lambda x:x["id"]):
                if len(transitions)>=8192:
                    truncated=True;break
                local=_local(edge["relation"],impact)
                if local is None:continue
                next_imp,caps=local;target=edge["target"]
                chain=path+[edge["id"]]
                dependencies=tuple(sorted(set(prior_dependencies) | ({edge["conditional_dependency"]} if edge["conditional_dependency"] else set())))
                key=(target,next_imp["expected"],dependencies)
                for c in caps:
                    cap=c["property"].removeprefix("requires:");proposal,probe=DESIGN[cap]
                    declared=by[target]["capabilities"].get(cap)
                    state="DECLARED_NEEDS_RUNTIME_VERIFICATION" if declared else "MISSING_FROM_DECLARED_CONTRACT" if graph["source_kind"]=="DECLARED_WORKFLOW_ADAPTER" else "PROVISIONAL_CAPABILITY"
                    dkey=(target,cap)
                    d=requirements.setdefault(dkey,{"target":target,"owner":by[target]["owner"],"capability":cap,"status":state,"declared_policy":declared,"proposal":proposal,"acceptance_test":probe,"traces":[],"conditional_dependencies":[],"dependency_alternatives":[],"has_unconditional_path":False})
                    trace={"path":chain,"trigger":impact,"relation":edge["relation"],"proof":c["proof"],"edge_evidence":edge["evidence"],"conditional_dependencies":list(dependencies)}
                    if trace not in d["traces"]:d["traces"].append(trace)
                    d["conditional_dependencies"]=sorted(set(d["conditional_dependencies"])|set(dependencies))
                    if list(dependencies) not in d["dependency_alternatives"]:d["dependency_alternatives"].append(list(dependencies))
                    d["has_unconditional_path"] = d["has_unconditional_path"] or not dependencies
                revisit=key in paths
                transitions.append({"edge":edge["id"],"source":node,"target":target,"input_impact":impact,"output_impact":key[1],
                                    "path":chain,"revisited_state":revisit,"proof":next_imp["proof"]})
                if not revisit:
                    if len(paths)>=4096:
                        truncated=True;break
                    paths[key]=chain;queue.append(key)
            if truncated:break
        for (target,cap),r in requirements.items():
            gkey=(target,cap)
            g=global_requirements.setdefault(gkey,{"target":target,"owner":r["owner"],"capability":cap,"status":r["status"],"declared_policy":r["declared_policy"],"proposal":r["proposal"],"acceptance_test":r["acceptance_test"],"scenarios":[],"conditional_dependencies":[],"dependency_alternatives":[],"has_unconditional_path":False})
            g["scenarios"].append(s["id"]);g["conditional_dependencies"]=sorted(set(g["conditional_dependencies"])|set(r["conditional_dependencies"]))
            for alternative in r["dependency_alternatives"]:
                if alternative not in g["dependency_alternatives"]:g["dependency_alternatives"].append(alternative)
            g["has_unconditional_path"]=g["has_unconditional_path"] or r["has_unconditional_path"]
        results.append({"scenario":s,"impacts":visits,"transition_count":len(transitions),"transitions":transitions,"requirements":list(requirements.values()),
                        "max_depth":max((len(p) for p in paths.values()),default=0),"closure_status":"INCOMPLETE_BUDGET" if truncated else "FIXED_POINT"})
    requirements=list(global_requirements.values())
    return _seal({"schema":SCHEMA,"graph_sha256":graph["graph_sha256"],"source_kind":graph["source_kind"],"source_sha256":graph["source_sha256"],
                  "graph":graph,"scenarios":results,"requirements":requirements,"status":"CANDIDATES_DERIVED" if requirements else "NO_SUPPORTED_DEPENDENCY_EVIDENCE","counts":dict(Counter(r["status"] for r in requirements)),
                  "max_depth":max((r["max_depth"] for r in results),default=0),
                  "closure_status":"INCOMPLETE_BUDGET" if any(r["closure_status"]=="INCOMPLETE_BUDGET" for r in results) or graph.get("adapter_status")=="INCOMPLETE_SCOPE_BUDGET" else "FIXED_POINT",
                  "release_gate":"INCOMPLETE_RUNTIME_VERIFICATION",
                  "boundary":"Potential effects inferred from explicit typed dependency edges; no observed state change, actual authorization, scheduler support or runtime verification. A declared policy may already implement an obligation."},"consequence_sha256")

def consequence_handoff(report):
    _check(report,"consequence_sha256")
    return {"requirements":report["requirements"],"source_kind":report["source_kind"],"consequence_sha256":report["consequence_sha256"],
            "instruction":"Implement only applicable missing/provisional cross-state capabilities at the owning page. Test declared capabilities rather than duplicating them. Preserve independent state; never guess domain values or activate a consequential operation without its contract."}
