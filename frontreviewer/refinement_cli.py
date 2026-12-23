"""File-based handoff for a host generator; no model API calls."""
from argparse import ArgumentParser
import json
from pathlib import Path
from hashlib import sha256
from .autonomous_refinement import prepare_refinement,next_refinement_request,submit_refinement,refinement_result


def _read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _write(path,value):
    Path(path).write_text(json.dumps(value,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")


def main(argv=None):
    p=ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="command",required=True)
    a=sub.add_parser("start")
    m=a.add_mutually_exclusive_group(required=True)
    m.add_argument("--brief-file");m.add_argument("--plan")
    a.add_argument("--cases");a.add_argument("--policy");a.add_argument("--out",required=True);a.add_argument("--request",required=True)
    b=sub.add_parser("submit")
    b.add_argument("--session",required=True);b.add_argument("--request",required=True);b.add_argument("--candidate",required=True)
    b.add_argument("--out",required=True);b.add_argument("--next-request",required=True)
    b.add_argument("--trusted-source-sha256",help="Explicit opt-in for this exact known local mock source only")
    b.add_argument("--browser-executable")
    c=sub.add_parser("result")
    c.add_argument("--session",required=True);c.add_argument("--out",required=True);c.add_argument("--accepted-html")
    args=p.parse_args(argv)
    if args.command=="start":
        plan=_read(args.plan) if args.plan else None
        session=prepare_refinement(Path(args.brief_file).read_text(encoding="utf-8") if args.brief_file else None,
            plan=plan,cases=_read(args.cases) if args.cases else (),policy=_read(args.policy) if args.policy else None)
        _write(args.out,session);_write(args.request,next_refinement_request(session))
    elif args.command=="submit":
        source=Path(args.candidate).read_bytes().decode("utf-8")
        expected=args.trusted_source_sha256
        if expected is not None and sha256(source.encode()).hexdigest()!=expected:
            p.error("Trusted source digest does not match candidate")
        session=submit_refinement(_read(args.session),source,request_sha256=_read(args.request)["request_sha256"],
            execution_authorizer=(lambda digest,html:digest==expected) if expected else None,executable_path=args.browser_executable)
        _write(args.out,session);_write(args.next_request,next_refinement_request(session))
    else:
        result=refinement_result(_read(args.session))
        _write(args.out,result)
        if args.accepted_html and result["html"] is not None:Path(args.accepted_html).write_text(result["html"],encoding="utf-8")
    return 0

if __name__=="__main__":raise SystemExit(main())
