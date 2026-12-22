"""Paired, predeclared FQS experiments. Blind evaluation is separate from arm metadata."""
from __future__ import annotations
from fractions import Fraction
from secrets import token_hex
from principia.identity import digest
from .quality_score import (_check, _fraction, from_fraction, hexdigest, integer,
                            token, validate_rubric, score_artifact, compare_scores)

CONTROLLED="CONTROLLED_AB"
CONTROLLED_ABC="CONTROLLED_ABC"
RETROSPECTIVE="RETROSPECTIVE_REPAIR"
ARMS={CONTROLLED:("GPT_ONLY","FRONTREVIEWER"),CONTROLLED_ABC:("GPT_ONLY","PREVENTIVE","INTEGRATED"),RETROSPECTIVE:("INITIAL","REPAIRED")}
BUDGET_FIELDS=("output_tokens","elapsed_ms","tool_calls")
ABC_CONTRASTS={"preventive_gain":("GPT_ONLY","PREVENTIVE"),"corrective_gain":("PREVENTIVE","INTEGRATED"),"total_gain":("GPT_ONLY","INTEGRATED")}
ABC_PLAN_FIELDS={"preventive_plan_sha256","preventive_prompt_sha256"}

def _seal(body,field):
    return {**body,field:digest(body)}

def _verify(obj,field,schema):
    _check(isinstance(obj,dict) and obj.get("schema")==schema and obj.get(field)==digest({k:v for k,v in obj.items() if k!=field}),"Invalid or altered "+schema)

def freeze_protocol(protocol):
    _check(isinstance(protocol,dict) and set(protocol)=={"schema","id","mode","pairs","controls"} and protocol["schema"]=="frontreviewer.fqs-protocol/0.1" and token(protocol["id"]) and protocol["mode"] in ARMS,"Invalid protocol")
    pairs=protocol["pairs"]
    _check(isinstance(pairs,list) and 1<=len(pairs)<=1000,"Invalid pair roster")
    ids=set();trials=set();task_contracts={}
    for p in pairs:
        fields={"id","task_id","trial","brief_sha256","rubric_sha256"} | (ABC_PLAN_FIELDS if protocol["mode"]==CONTROLLED_ABC else set())
        _check(isinstance(p,dict) and set(p)==fields and token(p["id"]) and token(p["task_id"]) and integer(p["trial"],1,1000) and hexdigest(p["brief_sha256"]) and hexdigest(p["rubric_sha256"]),"Invalid pair declaration")
        _check(p["id"] not in ids and (p["task_id"],p["trial"]) not in trials,"Duplicate pair/trial")
        if protocol["mode"]==CONTROLLED_ABC:_check(all(hexdigest(p[k]) for k in ABC_PLAN_FIELDS),"ABC requires a frozen preventive plan and prompt")
        contract=(p["brief_sha256"],p["rubric_sha256"])+tuple(p[k] for k in sorted(ABC_PLAN_FIELDS) if k in p)
        _check(task_contracts.get(p["task_id"],contract)==contract,"Repeated tasks must use the same brief and rubric")
        task_contracts[p["task_id"]]=contract
        ids.add(p["id"]);trials.add((p["task_id"],p["trial"]))
    c=protocol["controls"]
    if protocol["mode"] in (CONTROLLED,CONTROLLED_ABC):
        _check(isinstance(c,dict) and set(c)=={"model","settings_sha256","budget"} and token(c["model"]) and hexdigest(c["settings_sha256"]),"Controlled experiment needs fixed model/settings")
        _check(isinstance(c["budget"],dict) and set(c["budget"])==set(BUDGET_FIELDS) and all(integer(v,0,10**12) for v in c["budget"].values()) and c["budget"]["output_tokens"]>0 and c["budget"]["elapsed_ms"]>0,"Invalid equal budgets")
    else:_check(c is None,"Retrospective experiment must not assert generation controls")
    return _seal(protocol,"protocol_sha256")

def _protocol(frozen,pair_id):
    _verify(frozen,"protocol_sha256","frontreviewer.fqs-protocol/0.1")
    freeze_protocol({k:v for k,v in frozen.items() if k!="protocol_sha256"})
    p=next((p for p in frozen["pairs"] if p["id"]==pair_id),None)
    _check(p is not None,"Undeclared pair")
    return p

def _submission(s,frozen,p):
    fields={"arm","artifact_sha256","brief_sha256","model","settings_sha256","budget","first_delivery","user_reviews","usage"} | (ABC_PLAN_FIELDS|{"review_receipts"} if frozen["mode"]==CONTROLLED_ABC else set())
    _check(isinstance(s,dict) and set(s)==fields,"Invalid submission")
    _check(s["arm"] in ARMS[frozen["mode"]] and hexdigest(s["artifact_sha256"]) and s["brief_sha256"]==p["brief_sha256"],"Submission does not match protocol")
    _check(s["first_delivery"] is None or type(s["first_delivery"]) is bool,"Invalid first-delivery declaration")
    _check(s["user_reviews"] is None or integer(s["user_reviews"],0,10**9),"Invalid review count")
    _check(isinstance(s["usage"],dict) and set(s["usage"])==set(BUDGET_FIELDS) and all(v is None or integer(v,0,10**12) for v in s["usage"].values()),"Invalid measured usage")
    if frozen["mode"] in (CONTROLLED,CONTROLLED_ABC):
        c=frozen["controls"]
        _check(all(s[k]==c[k] for k in ("model","settings_sha256","budget")) and s["first_delivery"] is True and s["user_reviews"]==0,"Controlled arm violates equal generation conditions")
        _check(all(v is None or v<=c["budget"][k] for k,v in s["usage"].items()),"Declared budget exceeded")

    if frozen["mode"]==CONTROLLED_ABC:
        expected={k:None if s["arm"]=="GPT_ONLY" else p[k] for k in ABC_PLAN_FIELDS}
        _check(all(s[k]==v for k,v in expected.items()),"ABC preventive treatment does not match frozen plan/prompt")
        receipts=s["review_receipts"]
        _check(isinstance(receipts,list) and len(receipts)<=1000 and all(hexdigest(x) for x in receipts) and len(set(receipts))==len(receipts),"Invalid corrective review receipts")
        _check(bool(receipts)==(s["arm"]=="INTEGRATED"),"Only integrated arm must have corrective review receipts")

def prepare_blind_pair(frozen,pair_id,rubric,submissions,*,nonce=None):
    """Return (evaluator packet, private key). Do not send the key to evaluators."""
    p=_protocol(frozen,pair_id);validate_rubric(rubric)
    _check(digest(rubric)==p["rubric_sha256"],"Rubric not predeclared")
    _check(isinstance(submissions,list) and len(submissions)==len(ARMS[frozen["mode"]]),"Exact declared arm roster required")
    for s in submissions:_submission(s,frozen,p)
    _check({s["arm"] for s in submissions}==set(ARMS[frozen["mode"]]),"All distinct declared arms required")
    nonce=token_hex(32) if nonce is None else nonce
    _check(hexdigest(nonce),"Invalid assignment nonce")
    entries=sorted([{"alias":"blind-"+digest({"nonce":nonce,"arm":s["arm"],"pair":pair_id})[:24],"submission":s} for s in submissions],key=lambda e:e["alias"])
    key=_seal({"schema":"frontreviewer.fqs-assignment/0.1","protocol_sha256":frozen["protocol_sha256"],"pair_id":pair_id,"nonce":nonce,"entries":entries},"assignment_sha256")
    packet=_seal({"schema":"frontreviewer.fqs-blind-packet/0.1","protocol_sha256":frozen["protocol_sha256"],"pair_id":pair_id,"task_id":p["task_id"],"brief_sha256":p["brief_sha256"],"rubric":rubric,"rubric_sha256":p["rubric_sha256"],"assignment_sha256":key["assignment_sha256"],"candidates":[{"alias":e["alias"],"artifact_sha256":e["submission"]["artifact_sha256"]} for e in entries]},"packet_sha256")
    return packet,key

def evaluate_blind_pair(packet,ratings_by_alias):
    """Evaluate first. No arm assignment, model, or experiment mode is needed."""
    _verify(packet,"packet_sha256","frontreviewer.fqs-blind-packet/0.1")
    _check(digest(packet["rubric"])==packet["rubric_sha256"],"Altered rubric")
    _check(isinstance(ratings_by_alias,dict) and set(ratings_by_alias)=={c["alias"] for c in packet["candidates"]},"Must evaluate the exact blind roster")
    scores={c["alias"]:score_artifact(packet["rubric"],c["artifact_sha256"],ratings_by_alias[c["alias"]]) for c in packet["candidates"]}
    return _seal({"schema":"frontreviewer.fqs-evaluation/0.1","packet_sha256":packet["packet_sha256"],"scores":scores,"ratings":ratings_by_alias},"evaluation_sha256")

def unblind_pair(frozen,packet,key,evaluation):
    p=_protocol(frozen,packet["pair_id"])
    _verify(key,"assignment_sha256","frontreviewer.fqs-assignment/0.1")
    _verify(evaluation,"evaluation_sha256","frontreviewer.fqs-evaluation/0.1")
    expected_packet,expected_key=prepare_blind_pair(frozen,p["id"],packet["rubric"],[e["submission"] for e in key["entries"]],nonce=key["nonce"])
    _check(packet==expected_packet and key==expected_key,"Packet or key does not match frozen protocol")
    _check(evaluation==evaluate_blind_pair(packet,evaluation["ratings"]),"Evaluation cannot be reproduced")
    entries={e["submission"]["arm"]:e for e in key["entries"]}
    arms=ARMS[frozen["mode"]]
    scores={arm:evaluation["scores"][entries[arm]["alias"]] for arm in arms}
    def usage_for(a,b):
        sa,sb=(entries[x]["submission"] for x in (a,b))
        return {k:{"baseline":sa["usage"][k],"candidate":sb["usage"][k],"delta":sb["usage"][k]-sa["usage"][k] if sa["usage"][k] is not None and sb["usage"][k] is not None else None} for k in BUDGET_FIELDS}
    boundary="RETROSPECTIVE_NOT_GPT_AB" if frozen["mode"]==RETROSPECTIVE else "CONTROLLED_PROTOCOL_DECLARED_NOT_CAUSAL_PROOF"
    body={"schema":"frontreviewer.fqs-pair-result/0.1","protocol_sha256":frozen["protocol_sha256"],"pair_id":p["id"],"task_id":p["task_id"],"evaluation_sha256":evaluation["evaluation_sha256"],"arms":list(arms),"scores":scores,"boundary":boundary}
    if frozen["mode"]==CONTROLLED_ABC:
        body["comparisons"]={k:compare_scores(scores[a],scores[b]) for k,(a,b) in ABC_CONTRASTS.items()}
        body["usage_by_contrast"]={k:usage_for(a,b) for k,(a,b) in ABC_CONTRASTS.items()}
        body["treatment_evidence"]={arm:{k:entries[arm]["submission"][k] for k in sorted(ABC_PLAN_FIELDS|{"review_receipts"})} for arm in arms}
    else:
        a,b=arms;body["comparison"]=compare_scores(scores[a],scores[b]);body["usage"]=usage_for(a,b)
    return _seal(body,"pair_result_sha256")

def aggregate_pairs(frozen,results):
    """Require every predeclared pair; equally weight tasks, then trials."""
    _verify(frozen,"protocol_sha256","frontreviewer.fqs-protocol/0.1")
    freeze_protocol({k:v for k,v in frozen.items() if k!="protocol_sha256"})
    _check(isinstance(results,list) and len(results)==len(frozen["pairs"]),"Incomplete experiment roster")
    groups={};seen=set()
    for r in results:
        _verify(r,"pair_result_sha256","frontreviewer.fqs-pair-result/0.1")
        p=_protocol(frozen,r["pair_id"])
        _check(r["protocol_sha256"]==frozen["protocol_sha256"] and r["task_id"]==p["task_id"] and r["pair_id"] not in seen and r["arms"]==list(ARMS[frozen["mode"]]),"Wrong or duplicate pair result")
        _check(set(r["scores"])==set(r["arms"]) and all(r["scores"][x]["rubric_sha256"]==p["rubric_sha256"] for x in r["arms"]),"Pair score rubric/arm mismatch")
        if frozen["mode"]==CONTROLLED_ABC:
            _check(r["comparisons"]=={k:compare_scores(r["scores"][a],r["scores"][b]) for k,(a,b) in ABC_CONTRASTS.items()},"ABC comparison mismatch")
            evidence=r["treatment_evidence"]
            _check(set(evidence)==set(r["arms"]),"ABC treatment roster mismatch")
            for arm,e in evidence.items():
                _check(set(e)==ABC_PLAN_FIELDS|{"review_receipts"} and all(e[k]==(None if arm=="GPT_ONLY" else p[k]) for k in ABC_PLAN_FIELDS) and isinstance(e["review_receipts"],list) and all(hexdigest(x) for x in e["review_receipts"]) and len(set(e["review_receipts"]))==len(e["review_receipts"]) and bool(e["review_receipts"])==(arm=="INTEGRATED"),"ABC treatment mismatch")
        else:
            a,b=r["arms"];_check(r["comparison"]==compare_scores(r["scores"][a],r["scores"][b]),"Pair score or comparison mismatch")
        seen.add(r["pair_id"]);groups.setdefault(p["task_id"],[]).append(r)
    fields=("full_delta_lower","full_delta_upper","matched_delta_points","matched_coverage")
    def summarize(contrast=None):
        def row(r):return r["comparison"] if contrast is None else r["comparisons"][contrast]
        per_task={t:{f:_fraction(sum((from_fraction(row(r)[f]) for r in rs),Fraction(0))/len(rs)) for f in fields} for t,rs in groups.items()}
        overall={f:_fraction(sum((from_fraction(v[f]) for v in per_task.values()),Fraction(0))/len(per_task)) for f in fields}
        return {"per_task":per_task,"task_equal_mean":overall}
    summaries={"contrasts":{k:summarize(k) for k in ABC_CONTRASTS}} if frozen["mode"]==CONTROLLED_ABC else summarize()
    return _seal({"schema":"frontreviewer.fqs-aggregate/0.1","protocol_sha256":frozen["protocol_sha256"],"task_count":len(groups),"pair_count":len(results),**summaries,"boundary":"Descriptive means, not population estimates or statistical confidence intervals; source independence and actual execution conditions require external evidence."},"aggregate_sha256")
