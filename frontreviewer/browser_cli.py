"""Portable local qualification. Does not upload candidate HTML or results."""
from __future__ import annotations
from argparse import ArgumentParser
import json
from pathlib import Path
from .browser_qualification import recheck_browser,browser_doctor,EXIT_CODES,FAIL
from .functional_gap_verification import _sha

def _read(p):return json.loads(Path(p).read_text(encoding="utf-8"))
def _write(p,x):Path(p).write_text(json.dumps(x,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
def _source(path):return Path(path).read_bytes().decode("utf-8")
def _new_dir(path):
    out=Path(path)
    if out.exists():
        if not out.is_dir() or any(out.iterdir()):raise ValueError("Choose a new or empty output directory")
    else:out.mkdir(parents=True)
    return out

def _run(session,html,expected,mapping,out,exe):
    r=recheck_browser(session,html,trusted_source_sha256=expected,role_mapping=mapping,executable_path=exe)
    _write(out/"recheck.json",r);_write(out/"session.json",r["fresh_session"])
    _write(out/"browser_scope.json",r["browser_scope"]);_write(out/"qualification.json",r["qualification"])
    _write(out/"next_request.json",r["next_request"])
    return r["browser_scope"]

def _local(root,relative):
    if not isinstance(relative,str) or not relative or Path(relative).is_absolute():raise ValueError("Manifest paths must be relative")
    p=(root/relative).resolve()
    if not p.is_relative_to(root) or not p.is_file():raise ValueError("Manifest paths must refer to files inside its directory")
    return p

def main(argv=None):
    p=ArgumentParser(description=__doc__);sub=p.add_subparsers(dest="command",required=True)
    d=sub.add_parser("doctor");d.add_argument("--browser-executable");d.add_argument("--out",required=True)
    a=sub.add_parser("recheck")
    a.add_argument("--session",required=True);a.add_argument("--html",required=True);a.add_argument("--role-mapping")
    a.add_argument("--trusted-source-sha256",required=True);a.add_argument("--browser-executable");a.add_argument("--out-dir",required=True)
    b=sub.add_parser("batch")
    b.add_argument("--manifest",required=True);b.add_argument("--trust-manifest",action="store_true",help="Explicitly trust the reviewed exact SHA-256 sources listed in this local manifest")
    b.add_argument("--browser-executable");b.add_argument("--out-dir",required=True)
    args=p.parse_args(argv)
    try:
        if args.command=="doctor":
            r=browser_doctor(executable_path=args.browser_executable);out=Path(args.out)
            if out.exists():raise ValueError("Choose a fresh doctor output file")
            out.parent.mkdir(parents=True,exist_ok=True);_write(out,r)
            print(r["status"]+": "+str(r.get("reason") or r["browser_version"]))
            return 0 if r["status"]=="READY" else 3
        if args.command=="recheck":
            html=_source(args.html)
            if _sha(html)!=args.trusted_source_sha256:raise ValueError("Trusted SHA-256 mismatch")
            r=_run(_read(args.session),html,args.trusted_source_sha256,_read(args.role_mapping) if args.role_mapping else None,
                   _new_dir(args.out_dir),args.browser_executable)
            print(r["browser_gate"],r["counts"]);return r["exit_code"]
        if not args.trust_manifest:raise ValueError("Review the manifest and exact local mock sources before --trust-manifest")
        root=Path(args.manifest).resolve().parent;m=_read(args.manifest)
        if not isinstance(m,dict) or set(m)!={"schema","cases"} or m["schema"]!="frontreviewer.browser-batch/1" or not isinstance(m["cases"],list) or not 1<=len(m["cases"])<=24:
            raise ValueError("Invalid manifest schema or case budget")
        # Validate every path and hash before executing any supplied code.
        jobs=[];seen=set()
        for c in m["cases"]:
            if not isinstance(c,dict) or set(c)!={"id","session","html","role_mapping","sha256"}:raise ValueError("Invalid case")
            ident=c["id"]
            if not isinstance(ident,str) or not ident.isascii() or not ident.replace("-","").replace("_","").isalnum() or ident.lower() in seen or len(ident)>80:raise ValueError("Invalid or duplicate case ID")
            seen.add(ident.lower())
            html=_source(_local(root,c["html"]))
            if _sha(html)!=c["sha256"]:raise ValueError("Manifest trusted SHA-256 mismatch: "+ident)
            session=_read(_local(root,c["session"]))
            mapping=_read(_local(root,c["role_mapping"])) if c["role_mapping"] is not None else None
            jobs.append((ident,session,html,c["sha256"],mapping))
        out=_new_dir(args.out_dir);rows=[]
        for ident,session,html,expected,mapping in jobs:
            dest=_new_dir(out/ident)
            try:
                r=_run(session,html,expected,mapping,dest,args.browser_executable)
                rows.append({"id":ident,"browser_gate":r["browser_gate"],"counts":r["counts"],"exit_code":r["exit_code"]})
            except Exception as exc:
                rows.append({"id":ident,"browser_gate":"INVALID_OR_FAILED_RECHECK","error_type":type(exc).__name__,"exit_code":4})
            print(ident,rows[-1]["browser_gate"],rows[-1].get("counts",{}))
        codes=[r["exit_code"] for r in rows]
        code=4 if 4 in codes else 2 if 2 in codes else 3 if 3 in codes else 0
        _write(out/"summary.json",{"schema":"frontreviewer.browser-batch-result/1","cases":rows,"exit_code":code})
        return code
    except (ValueError,OSError,KeyError,TypeError) as exc:
        # No source, paths or private observations in the console diagnostics.
        print("INVALID_BROWSER_QUALIFICATION:",type(exc).__name__,str(exc) if isinstance(exc,ValueError) else "")
        return 4
if __name__=="__main__":raise SystemExit(main())
