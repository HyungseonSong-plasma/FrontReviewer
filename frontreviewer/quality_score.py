"""Independent, denominator-fixed Front-end Quality Score (FQS v1).

This scores finished artifacts, not FrontReviewer's predictions. A frozen
rubric defines evidence scopes, ratings and raters. Unknown evidence carries
an interval, never a free pass or silently renormalized 100-point score.
"""
from __future__ import annotations
from collections import Counter,defaultdict
from fractions import Fraction
from principia.identity import digest
import re,json

SCHEMA="frontreviewer.fqs-rubric/0.1"
WEIGHTS={"requirements":20,"function":20,"state":15,"usability":15,
         "consistency":10,"exception":10,"accessibility":5,"code":5}
SCOPES={"INDEPENDENT_JS_STATE","INDEPENDENT_BROWSER","BLIND_HUMAN_UI","INDEPENDENT_CODE_REVIEW","INDEPENDENT_REQUIREMENTS"}
TOKEN=re.compile(r"^[a-zA-Z0-9_.:-]{1,100}$")
HEX=re.compile(r"^[0-9a-f]{64}$")
MAX_CHECKS=1000
def token(x):return isinstance(x,str) and bool(TOKEN.fullmatch(x))
def hexdigest(x):return isinstance(x,str) and bool(HEX.fullmatch(x))
def text(x):return isinstance(x,str) and bool(x.strip())
def integer(x,lo,hi):return type(x) is int and lo<=x<=hi
def _check(ok,msg):
    if not ok:raise ValueError(msg)

def validate_rubric(rubric):
    _check(isinstance(rubric,dict) and set(rubric)=={"schema","id","weights","checks","boundary"},"Invalid rubric members")
    _check(rubric["schema"]==SCHEMA and token(rubric["id"]) and text(rubric["boundary"]),"Invalid rubric identity")
    _check(rubric["weights"]==WEIGHTS and all(type(v) is int for v in rubric["weights"].values()),"FQS v1 category weights must remain fixed")
    checks=rubric["checks"]
    _check(isinstance(checks,list) and 1<=len(checks)<=MAX_CHECKS,"Invalid check roster")
    idx={};criterion_ids=set();category_counts=Counter()
    for c in checks:
        _check(isinstance(c,dict) and set(c)=={"id","category","relative_weight","criterion","scope","anchors","evaluators","critical"},"Invalid criterion members")
        _check(token(c["id"]) and c["id"] not in idx and c["category"] in WEIGHTS and text(c["criterion"]),"Invalid/duplicate criterion")
        _check(integer(c["relative_weight"],1,1000) and c["scope"] in SCOPES and type(c["critical"]) is bool,"Invalid check weight or evidence scope")
        a=c["anchors"]
        _check(isinstance(a,list) and 2<=len(a)<=5 and all(text(x) for x in a) and len(set(a))==len(a),"Explicit distinct ordered rating anchors required")
        e=c["evaluators"]
        _check(isinstance(e,list) and 1<=len(e)<=8 and all(token(x) for x in e) and len(set(e))==len(e),"Predeclared evaluator roster required")
        # Exact repeated criterion wording is not a second independent check.
        key=" ".join(c["criterion"].casefold().split())
        _check(key not in criterion_ids,"Duplicate criterion wording")
        criterion_ids.add(key);idx[c["id"]]=c;category_counts[c["category"]]+=1
    _check(set(category_counts)==set(WEIGHTS),"Each category needs a criterion; unmeasured categories are explicit unknowns")
    return idx

def weights(rubric):
    idx=validate_rubric(rubric)
    totals=Counter()
    for c in idx.values():totals[c["category"]]+=c["relative_weight"]
    return {k:Fraction(WEIGHTS[c["category"]]*c["relative_weight"],totals[c["category"]]) for k,c in idx.items()}

def seal_rubric(rubric):
    validate_rubric(rubric)
    # JSON identity shared with Principia, while UI policy lives here.
    return {"rubric":rubric,"rubric_sha256":digest(rubric)}

def _fraction(v):
    # Exact arithmetic is retained internally and in portable reports.
    return {"numerator":v.numerator,"denominator":v.denominator,"points":round(float(v),4)}
def from_fraction(v):
    _check(isinstance(v,dict) and type(v.get("denominator")) is int and v["denominator"]>0 and type(v.get("numerator")) is int,"Invalid exact score")
    f=Fraction(v["numerator"],v["denominator"])
    _check(v.get("points")==round(float(f),4),"Rounded score inconsistent")
    return f

def _metric(earned,covered,total):
    return {"earned":_fraction(earned),"covered":_fraction(covered),"total":_fraction(total),
            "lower_bound":_fraction(earned),"upper_bound":_fraction(earned+total-covered),
            "point_score":_fraction(earned) if covered==total else None,
            "weighted_coverage_percent":round(float(100*covered/total),4) if total else None,
            "observed_only_percent":round(float(100*earned/covered),4) if covered else None}

def score_artifact(rubric,artifact_sha256,ratings):
    """Score one anonymous artifact against a fixed rubric.

    ratings are independent raw evaluation results, not discovery predictions.
    Rows can be absent or explicitly unobserved. Scope, identity and evaluator
    slots must match the rubric; proof of evaluator independence remains external.
    """
    idx=validate_rubric(rubric);w=weights(rubric)
    _check(hexdigest(artifact_sha256) and isinstance(ratings,list) and len(ratings)<=MAX_CHECKS*8,"Invalid artifact or ratings")
    by={}
    rsha=digest(rubric)
    for r in ratings:
        _check(isinstance(r,dict) and set(r)=={"check_id","evaluator","scope","status","rating","evidence"},"Invalid rating members")
        cid=r["check_id"];ev=r["evaluator"]
        _check(token(cid) and cid in idx and token(ev) and ev in idx[cid]["evaluators"],"Unknown criterion/evaluator slot")
        key=(cid,ev);_check(key not in by,"Duplicate rating slot")
        c=idx[cid];e=r["evidence"]
        _check(r["scope"]==c["scope"] and isinstance(e,dict) and e.get("artifact_sha256")==artifact_sha256 and e.get("rubric_sha256")==rsha and text(e.get("reference")),"Rating evidence not bound to rubric/artifact/scope")
        if r["status"]=="observed":
            _check(integer(r["rating"],0,len(c["anchors"])-1),"Rating outside declared anchors")
        elif r["status"]=="unobserved":
            _check(r["rating"] is None and text(e.get("reason")),"Unobserved rating needs an explicit reason")
        else:raise ValueError("Invalid rating status")
        digest(r) # finite JSON, reproducible receipt
        by[key]=r
    checks=[];category_totals={k:[Fraction(0),Fraction(0)] for k in WEIGHTS}
    critical_failed=[];critical_unknown=[];disagreements=[]
    for cid,c in idx.items():
        slots=[by.get((cid,e)) for e in c["evaluators"]]
        observed=[r["rating"] for r in slots if r is not None and r["status"]=="observed"]
        known=len(observed)==len(slots)
        if known:
            ratio=Fraction(sum(observed),len(observed)*(len(c["anchors"])-1))
            credit=w[cid]*ratio
            category_totals[c["category"]][0]+=credit
            category_totals[c["category"]][1]+=w[cid]
            if max(observed)!=min(observed):disagreements.append(cid)
            if c["critical"] and min(observed)<len(c["anchors"])-1:critical_failed.append(cid)
            status="measured"
        else:
            ratio=None;credit=None;status="unobserved"
            if c["critical"]:critical_unknown.append(cid)
        checks.append({"id":cid,"category":c["category"],"weight":_fraction(w[cid]),"status":status,
                       "credit":None if credit is None else _fraction(credit),"ratings_received":len(observed),"ratings_required":len(slots),
                       "rating_range":[min(observed),max(observed)] if observed else None,
                       "missing_evaluators":[e for e,r in zip(c["evaluators"],slots) if r is None or r["status"]!="observed"]})
    totals={k:_metric(*v,Fraction(WEIGHTS[k])) for k,v in category_totals.items()}
    earned=sum((v[0] for v in category_totals.values()),Fraction(0));covered=sum((v[1] for v in category_totals.values()),Fraction(0))
    overall=_metric(earned,covered,Fraction(100))
    gate="CRITICAL_FAILURE" if critical_failed else "INCOMPLETE_EVIDENCE" if covered<100 else "COMPLETE_EVIDENCE_NO_CRITICAL_FAILURE"
    bare={"schema":"frontreviewer.fqs-score/0.1","rubric_sha256":rsha,"artifact_sha256":artifact_sha256,
          "overall":overall,"categories":totals,"checks":checks,"ratings_sha256":digest(sorted(ratings,key=lambda r:(r["check_id"],r["evaluator"]))),
          "critical_failed":critical_failed,"critical_unobserved":critical_unknown,"rater_disagreement":disagreements,"quality_gate":gate,
          "boundary":"Fixed rubric only; source provenance and grader independence are externally asserted. Missing evidence is an interval, not failure or pass."}
    return {**bare,"score_sha256":digest(bare)}

def compare_scores(baseline,candidate):
    """Matched-evidence delta and full-score uncertainty bounds."""
    for s in (baseline,candidate):
        _check(isinstance(s,dict) and s.get("schema")=="frontreviewer.fqs-score/0.1" and s.get("score_sha256")==digest({k:v for k,v in s.items() if k!="score_sha256"}),"Tampered score receipt")
    _check(baseline["rubric_sha256"]==candidate["rubric_sha256"],"Cannot compare different rubrics")
    a={x["id"]:x for x in baseline["checks"]};b={x["id"]:x for x in candidate["checks"]}
    _check(set(a)==set(b) and all(a[k]["weight"]==b[k]["weight"] for k in a),"Check roster/weights differ")
    matches=[k for k in a if a[k]["status"]==b[k]["status"]=="measured"]
    covered=sum((from_fraction(a[k]["weight"]) for k in matches),Fraction(0))
    ea=sum((from_fraction(a[k]["credit"]) for k in matches),Fraction(0));eb=sum((from_fraction(b[k]["credit"]) for k in matches),Fraction(0))
    ao,bo=baseline["overall"],candidate["overall"]
    lo=from_fraction(bo["lower_bound"])-from_fraction(ao["upper_bound"])
    hi=from_fraction(bo["upper_bound"])-from_fraction(ao["lower_bound"])
    return {"full_delta_lower":_fraction(lo),"full_delta_upper":_fraction(hi),"full_delta":_fraction(lo) if lo==hi else None,
            "matched_coverage":_fraction(covered),"matched_baseline_points":_fraction(ea),"matched_candidate_points":_fraction(eb),
            "matched_delta_points":_fraction(eb-ea),"matched_check_count":len(matches),
            "matched_baseline_observed_only_percent":round(float(100*ea/covered),4) if covered else None,
            "matched_candidate_observed_only_percent":round(float(100*eb/covered),4) if covered else None,
            "matched_check_ids":matches,"unmatched_check_ids":sorted(set(a)-set(matches)),
            "boundary":"Matched points use the original 100-point denominator. Unobserved portions stay uncertain; no causal claim."}
