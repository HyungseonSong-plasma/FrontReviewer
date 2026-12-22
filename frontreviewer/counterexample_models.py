"""Finite, synthetic state models for counterexample-driven design review.

Model policies are illustrative premises, not facts about a user's backend.
The checker never executes application JS, accepts arbitrary oracle code from
a brief, or draws financial/hardware conclusions. Each world contains raw
state variables; the trusted oracle computes an outcome independently.
"""
from __future__ import annotations

from collections import defaultdict
from copy import deepcopy
from itertools import combinations, product
from hashlib import sha256
import json

MAX_WORLDS = 128
MAX_FIELDS = 12
MAX_CANDIDATE_FIELDS = 6
MAX_POLICIES = 4
MAX_WITNESSES = 3

def _key(value):
    return json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False)

def _validate(worlds, baseline, candidates):
    if not isinstance(worlds,(list,tuple)) or not 1<=len(worlds)<=MAX_WORLDS:
        raise ValueError("Bounded nonempty model world set required")
    if not isinstance(baseline,(list,tuple)) or not isinstance(candidates,(list,tuple)):
        raise ValueError("Field lists required")
    names=tuple(baseline)+tuple(candidates)
    if (len(names)>MAX_FIELDS or len(candidates)>MAX_CANDIDATE_FIELDS or
        any(not isinstance(x,str) or not x or len(x)>80 for x in names) or len(set(names))!=len(names)):
        raise ValueError("Field budget or duplicate fields")
    # Exact normalized worlds; duplicates must not inflate pair counts.
    if any(not isinstance(w,dict) or len(w)>MAX_FIELDS or not set(names)<=set(w) for w in worlds):
        raise ValueError("Missing model field")
    keys=[_key(w) for w in worlds]
    if len(set(keys))!=len(keys):
        raise ValueError("Duplicate model worlds")
    if any(len(k)>2000 for k in keys):
        raise ValueError("Model world too large")

def _groups(worlds, outcomes, fields):
    groups=defaultdict(list)
    for idx,w in enumerate(worlds):
        groups[_key({f:w[f] for f in fields})].append(idx)
    collisions=[]
    pair_count=0
    for members in groups.values():
        pairs=[(a,b) for a,b in combinations(members,2) if outcomes[a]!=outcomes[b]]
        if pairs:
            collisions.append((members,pairs))
            pair_count+=len(pairs)
    return groups,collisions,pair_count

def _witness(worlds,outcomes,fields,pair):
    a,b=pair
    return {"world_a":deepcopy(worlds[a]),"world_b":deepcopy(worlds[b]),
            "same_projection":{f:deepcopy(worlds[a][f]) for f in fields},
            "expected_a":deepcopy(outcomes[a]),"expected_b":deepcopy(outcomes[b]),
            "changed_fields":sorted(f for f in set(worlds[a])|set(worlds[b]) if worlds[a].get(f)!=worlds[b].get(f))}

def analyze_projection(worlds, baseline_fields, candidate_fields, oracle):
    """Enumerate abstract worlds and find all minimum-cardinality separators.

    A collision is two *different* worlds whose baseline information is the
    same but whose independently computed synthetic outcomes differ. Test
    every candidate-field subset of size k before moving to k+1. A reported
    extension separates all conflicting outcomes in this finite model only.
    The callable must be trusted local model code, not user-supplied text.
    """
    _validate(worlds,baseline_fields,candidate_fields)
    baseline=tuple(baseline_fields);candidates=tuple(candidate_fields)
    outcomes=[oracle(deepcopy(w)) for w in worlds]
    outcome_keys=[_key(v) for v in outcomes]
    distinct=len(set(outcome_keys))
    groups,collisions,pairs=_groups(worlds,outcome_keys,baseline)
    witnesses=[]
    for _,pp in collisions:
        if len(witnesses)>=MAX_WITNESSES:break
        witnesses.append(_witness(worlds,outcomes,baseline,pp[0]))
    extensions=[]
    tested=0
    if collisions:
        for count in range(1,len(candidates)+1):
            for ext in combinations(candidates,count):
                tested+=1
                _,remaining,_=_groups(worlds,outcome_keys,baseline+ext)
                if not remaining:extensions.append(list(ext))
            if extensions:break
    status=("DEGENERATE_MODEL" if distinct<2 else
            "NO_CONTRAST_IN_MODEL" if not collisions else
            "SEPARABLE_CONTRAST" if extensions else "UNSEPARATED_CONTRAST")
    return {"kind":"projection","status":status,"world_count":len(worlds),
            "baseline_fields":list(baseline),"candidate_fields":list(candidates),
            "baseline_group_count":len(groups),"collision_group_count":len(collisions),
            "conflicting_pair_count":pairs,"distinct_oracle_outcomes":distinct,
            "positive_control":"OUTCOMES_VARY" if distinct>=2 else "DEGENERATE",
            "witnesses":witnesses,"minimum_extensions":extensions,"extension_subsets_tested":tested,
            "model_trace_sha256":sha256(_key({"worlds":worlds,"outcomes":outcomes,"baseline":baseline,"candidates":candidates}).encode()).hexdigest(),
            "separation_verified_in_model":True if extensions else False}

def analyze_policies(worlds, policies):
    """A policy witness holds the world fixed and varies allowed model policy.

    No policy is chosen; differing results are evidence that the decision
    cannot be settled from the represented world alone.
    """
    _validate(worlds,[],[])
    if not isinstance(policies,dict) or not 2<=len(policies)<=MAX_POLICIES or any(not isinstance(k,str) or not k for k in policies):
        raise ValueError("At least two bounded named policies required")
    names=sorted(policies)
    outcomes={p:[policies[p](deepcopy(w)) for w in worlds] for p in names}
    outcome_keys={p:[_key(v) for v in values] for p,values in outcomes.items()}
    witnesses=[]
    divergent=0
    pairs=0
    for i,w in enumerate(worlds):
        contrasts=[(a,b) for a,b in combinations(names,2) if outcome_keys[a][i]!=outcome_keys[b][i]]
        if not contrasts:continue
        divergent+=1
        pairs+=len(contrasts)
        if len(witnesses)<MAX_WITNESSES:
            a,b=contrasts[0]
            witnesses.append({"same_world":deepcopy(w),"policy_a":a,"policy_b":b,
                              "expected_a":deepcopy(outcomes[a][i]),"expected_b":deepcopy(outcomes[b][i])})
    return {"kind":"policy","status":"POLICY_DIVERGENCE" if divergent else "NO_POLICY_DIVERGENCE_IN_MODEL",
            "world_count":len(worlds),"policy_names":names,"divergent_world_count":divergent,
            "conflicting_policy_pair_count":pairs,
            "positive_control":"POLICIES_DIVERGE" if divergent else "NO_DIVERGENCE",
            "witnesses":witnesses,"selected_policy":None,
            "model_trace_sha256":sha256(_key({"worlds":worlds,"outcomes":outcomes}).encode()).hexdigest()}

# Model constructors below use small exact integer/categorical domains.
# The field projections are declared in the discovery adapter, not in these
# independently evaluated outcome functions.
def overlap_worlds():
    return [{"budget":b,"demands":list(d),"start_slots":list(s),"durations":list(t)}
            for b,d,s,t in product((3,4),((2,2),(1,3)),((0,0),(0,1),(1,0)),((1,1),(2,1),(1,2)))]

def peak_accounting(w):
    # Illustrative non-overcommit policy with half-open task occupancy slots.
    stop=max(s+t for s,t in zip(w["start_slots"],w["durations"]))
    peak=max(sum(d for d,s,t in zip(w["demands"],w["start_slots"],w["durations"]) if s<=k<s+t)
             for k in range(stop))
    return "feasible" if peak<=w["budget"] else "infeasible"

def reserved_accounting(w):
    # Illustrative alternative: reserve all declared demands for the plan.
    return "feasible" if sum(w["demands"])<=w["budget"] else "infeasible"

def dispatch_worlds():
    return [{"work_items":["a","b"],"candidate":"b","capacity_available":c,
             "prerequisites":list(p),"completed":list(d)}
            for c,p,d in product((False,True),((),("a",)),((),("a",)))]

def dispatch_oracle(w):
    if not w["capacity_available"]:return "capacity_unavailable"
    return "eligible" if set(w["prerequisites"])<=set(w["completed"]) else "prerequisite_pending"

def workset_worlds():
    return [{"work_count":len(a),"configured_ids":list(c),"actual_ids":list(a)}
            for a,c in product((("a","b"),("a","c"),("b","c")),repeat=2)]

def workset_oracle(w):
    return "aligned" if set(w["configured_ids"])==set(w["actual_ids"]) else "reconcile"

def outcome_worlds():
    out=[]
    for states in product(("pending","succeeded","failed"),repeat=2):
        out.append({"item_count":len(states),"terminal_count":sum(s!="pending" for s in states),
                    "failed_count":states.count("failed"),"item_states":list(states)})
    return out

def outcome_oracle(w):
    ended=all(s!="pending" for s in w["item_states"])
    failed=any(s=="failed" for s in w["item_states"])
    if ended:return "terminal_with_failures" if failed else "all_succeeded"
    return "pending_with_failures" if failed else "pending"

def preflight_worlds():
    return [{"preview_feasible":ok,"checked_revision":checked,"current_revision":current}
            for ok,checked,current in product((False,True),(1,2),(1,2))]

def preflight_oracle(w):
    if w["checked_revision"]!=w["current_revision"]:return "revalidate"
    return "current_feasible" if w["preview_feasible"] else "current_infeasible"

def tie_worlds():
    return [{"event_ids":["a","b"],"event_days":list(days),"within_day_times":list(times)}
            for days,times in product(((1,1),(1,2),(2,1)),((None,None),(1,2),(2,1),(1,1)))]

def tie_oracle(w):
    day=min(w["event_days"])
    indices=[i for i,d in enumerate(w["event_days"]) if d==day]
    if len(indices)==1:return w["event_ids"][indices[0]]
    times=[w["within_day_times"][i] for i in indices]
    if any(t is None for t in times) or len(set(times))!=len(times):return "order_indeterminate"
    return w["event_ids"][indices[times.index(min(times))]]

def asof_worlds():
    return [{"event_time":event,"cutoff":cutoff,"available_time":available}
            for event,cutoff,available in product((1,2),(1,2),(None,1,2,3))
            if available is None or available>=event]

def asof_oracle(w):
    if w["event_time"]>w["cutoff"]:return "outside_event_window"
    if w["available_time"] is None:return "availability_unknown"
    return "known_as_of" if w["available_time"]<=w["cutoff"] else "not_yet_known"

def coverage_worlds():
    out=[]
    for states in product(("uncovered","negative","positive"),repeat=3):
        out.append({"requested_slots":[0,1,2],
                    "visible_matches":[i for i,x in enumerate(states) if x=="positive"],
                    "covered_slots":[i for i,x in enumerate(states) if x!="uncovered"]})
    return out

def coverage_oracle(w):
    if w["visible_matches"]:return "match"
    return "verified_no_match" if set(w["requested_slots"])<=set(w["covered_slots"]) else "indeterminate"

def first_coverage_oracle(w):
    # Existential evidence of a match need not establish that it is first.
    # Under the fixture's discrete ordered slots, all earlier eligible slots
    # must be observed (or otherwise excluded by an independent policy).
    if w["visible_matches"]:
        first=min(w["visible_matches"])
        prefix={x for x in w["requested_slots"] if x<=first}
        return "first:"+str(first) if prefix<=set(w["covered_slots"]) else "first_indeterminate"
    return "verified_no_match" if set(w["requested_slots"])<=set(w["covered_slots"]) else "indeterminate"

def occurrence_worlds():
    return [{"eligible_times":list(v)} for v in ((),(1,),(2,),(1,2),(1,3,4))]

def earliest(w):
    return min(w["eligible_times"]) if w["eligible_times"] else "no_match"
def latest(w):
    return max(w["eligible_times"]) if w["eligible_times"] else "no_match"

def time_boundary_worlds():
    return [{"event_time":e,"cutoff":c} for e,c in product((0,1,2),(0,1,2))]
def inclusive_cutoff(w):
    return "eligible" if w["event_time"]<=w["cutoff"] else "excluded"
def exclusive_cutoff(w):
    return "eligible" if w["event_time"]<w["cutoff"] else "excluded"

def comparison_worlds():
    return [{"left":a,"right":b} for a,b in product((1,2,3),repeat=2)]
def ge(w):
    return w["left"]>=w["right"]
def le(w):
    return w["left"]<=w["right"]
def eq(w):
    return w["left"]==w["right"]

def reservation_worlds():
    return [{"preview_available":p,"requested_amount":q,"current_remaining":r}
            for p,q,r in product((False,True),(1,2),(0,1,2))]
def reservation_oracle(w):
    return "capacity_eligible" if w["requested_amount"]<=w["current_remaining"] else "conflict"

def interval_worlds():
    return [{"existing":[0,1],"requested":list(v)} for v in ((0,1),(1,2),(2,3),(0,2))]
def halfopen_intervals(w):
    a,b=w["existing"];c,d=w["requested"]
    return "conflict" if max(a,c)<min(b,d) else "adjacent_or_disjoint"
def closed_intervals(w):
    a,b=w["existing"];c,d=w["requested"]
    return "conflict" if max(a,c)<=min(b,d) else "disjoint"

def commit_worlds():
    # Confirmed reports have consistent observed effect; uncertain report
    # may precede any of the three independent authoritative observations.
    out=[]
    for report,effect,retry in product(("confirmed","refused","uncertain"),("applied","not_applied","unknown"),(False,True)):
        if report=="confirmed" and effect!="applied":continue
        if report=="refused" and effect!="not_applied":continue
        out.append({"last_report":report,"retry_requested":retry,"effect_status":effect})
    return out

def commit_oracle(w):
    if not w["retry_requested"]:return "no_retry_request"
    if w["effect_status"]=="applied":return "already_applied_no_duplicate"
    if w["effect_status"]=="unknown":return "reconcile_before_retry"
    return "known_not_applied_check_retry_policy"

def edit_worlds():
    return [{"draft_value":v,"draft_base_revision":a,"current_revision":b}
            for v,a,b in product((10,11),(1,2),(1,2))]
def edit_oracle(w):
    return "revision_eligible" if w["draft_base_revision"]==w["current_revision"] else "resolve_conflict"

def transfer_worlds():
    out=[]
    for report,a,b in product(("confirmed","uncertain"),(False,True,None),(False,True,None)):
        if report=="confirmed" and (a is not False or b is not True):continue
        out.append({"last_report":report,"source_present":a,"destination_present":b})
    return out
def transfer_oracle(w):
    a,b=w["source_present"],w["destination_present"]
    if a is None or b is None:return "needs_observation"
    if a and b:return "both_present_reconcile"
    if not a and not b:return "neither_present_reconcile"
    return "still_at_source" if a else "at_destination"

def response_worlds():
    return [{"active_scope":"a","active_generation":current,"response_scope":scope,
             "response_generation":revision,"payload":value}
            for current,scope,revision,value in product((1,2),("a","b"),(1,2),(10,11))]
def response_oracle(w):
    if w["active_scope"]!=w["response_scope"]:return "other_scope_do_not_present_current"
    if w["active_generation"]!=w["response_generation"]:return "stale_do_not_present_current"
    return "eligible_for_current_projection"

def subset_worlds():
    return [{"subset_count":count,"retrieval_status":state}
            for count,state in product((0,2),("complete","partial","failed")) if not (count and state=="failed")]
def subset_oracle(w):
    if w["retrieval_status"]!="complete":return w["retrieval_status"]
    return "empty" if w["subset_count"]==0 else "matches"

def input_worlds():
    return [{"supplied":v} for v in (None,0,1)]
def input_required(w):
    return "missing_error" if w["supplied"] is None else "use_explicit"
def input_default(w):
    return "use_default" if w["supplied"] is None else "use_explicit"
