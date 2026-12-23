"""Differential validation: compare the two actual contract evaluators.

Run with python -m frontreviewer.runtime_probe examples/runtime_parity_cases.json.
A mismatch is an audit finding, never silently converted to a pass. --strict
makes a mismatch a nonzero exit status for a release gate.
"""
import argparse
import json
from pathlib import Path
from .assets import web_asset
import subprocess
from .value_validation import validate_value, field_active, validate_context_values, json_equal

def evaluate_case(case):
    kind=case["kind"]
    if kind=="value":
        return validate_value(case.get("value"),case["schema"],case.get("path","value"))
    if kind=="condition":
        return field_active(case["context"],case["field"],case["sample"])
    if kind=="context":
        return validate_context_values(case["model"],case["context_id"],case["sample"])
    raise ValueError(f"Unsupported probe kind: {kind}")

same_json_value = json_equal

def compare_probe_outputs(cases, python_results, javascript_results):
    if len(cases)!=len(python_results) or len(cases)!=len(javascript_results):
        raise ValueError("Each case must produce one result from each runtime")
    findings=[]
    for case,py,js in zip(cases,python_results,javascript_results):
        # JSON semantics: boolean and numeric values are not interchangeable.
        same=same_json_value(py,js)
        findings.append({"name":case["name"],"input":case,"python":py,"javascript":js,
                         "status":"pass" if same else "mismatch"})
    return {"count":len(findings),"mismatch_count":sum(x["status"]=="mismatch" for x in findings),"findings":findings}

def run_probes(cases, node="node"):
    script=web_asset("contract_probe.js")
    result=subprocess.run([node,str(script)],input=json.dumps(cases,allow_nan=False),text=True,
                          capture_output=True,check=True,timeout=30)
    return compare_probe_outputs(cases,[evaluate_case(c) for c in cases],json.loads(result.stdout))

def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cases",type=Path)
    parser.add_argument("--strict",action="store_true")
    args=parser.parse_args(argv)
    result=run_probes(json.loads(args.cases.read_text()))
    print(json.dumps(result,indent=2,ensure_ascii=False))
    return int(args.strict and result["mismatch_count"]>0)

if __name__=="__main__":
    raise SystemExit(main())
