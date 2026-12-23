"""File-based handoff for a host generator; no model API calls."""
from argparse import ArgumentParser
import json
from pathlib import Path
from hashlib import sha256
from .autonomous_refinement import prepare_refinement,next_refinement_request,submit_refinement,refinement_result
from .specification_completion import complete_specification
from .sparse_goal import make_sparse_goal_task,resolve_sparse_goals
from .role_acceptance import make_role_binding_task
from .qualification import qualification_report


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
    a.add_argument("--cases");a.add_argument("--role-cases");a.add_argument("--goal-packet");a.add_argument("--policy");a.add_argument("--out",required=True);a.add_argument("--request",required=True)
    b=sub.add_parser("submit")
    b.add_argument("--session",required=True);b.add_argument("--request",required=True);b.add_argument("--candidate",required=True)
    b.add_argument("--out",required=True);b.add_argument("--next-request",required=True)
    b.add_argument("--trusted-source-sha256",help="Explicit opt-in for this exact known local mock source only")
    b.add_argument("--browser-executable");b.add_argument("--role-mapping")
    c=sub.add_parser("result")
    c.add_argument("--session",required=True);c.add_argument("--out",required=True);c.add_argument("--accepted-html")
    c.add_argument("--qualification-report")
    g=sub.add_parser("goal-task");g.add_argument("--brief-file",required=True);g.add_argument("--plan-out",required=True);g.add_argument("--out",required=True)
    k=sub.add_parser("role-task");k.add_argument("--session",required=True);k.add_argument("--candidate",required=True);k.add_argument("--out",required=True)
    args=p.parse_args(argv)
    if args.command=="goal-task":
        plan=complete_specification(Path(args.brief_file).read_text(encoding="utf-8"))
        _write(args.plan_out,plan);_write(args.out,make_sparse_goal_task(plan))
    elif args.command=="role-task":
        session=_read(args.session);next_refinement_request(session)
        _write(args.out,make_role_binding_task(Path(args.candidate).read_bytes().decode("utf-8"),session["role_suite"]))
    elif args.command=="start":
        plan=_read(args.plan) if args.plan else complete_specification(Path(args.brief_file).read_text(encoding="utf-8"))
        session=prepare_refinement(plan=plan,cases=_read(args.cases) if args.cases else (),
            role_cases=_read(args.role_cases) if args.role_cases else (),goal_resolution=resolve_sparse_goals(plan,_read(args.goal_packet)) if args.goal_packet else None,
            policy=_read(args.policy) if args.policy else None)
        _write(args.out,session);_write(args.request,next_refinement_request(session))
    elif args.command=="submit":
        source=Path(args.candidate).read_bytes().decode("utf-8")
        expected=args.trusted_source_sha256
        if expected is not None and sha256(source.encode()).hexdigest()!=expected:
            p.error("Trusted source digest does not match candidate")
        session=submit_refinement(_read(args.session),source,request_sha256=_read(args.request)["request_sha256"],
            execution_authorizer=(lambda digest,html:digest==expected) if expected else None,executable_path=args.browser_executable,
            role_binding_provider=(lambda task:_read(args.role_mapping)) if args.role_mapping else None)
        _write(args.out,session);_write(args.next_request,next_refinement_request(session))
    else:
        session=_read(args.session);result=refinement_result(session)
        _write(args.out,result)
        if args.accepted_html and result["html"] is not None:Path(args.accepted_html).write_text(result["html"],encoding="utf-8")
        if args.qualification_report:_write(args.qualification_report,qualification_report(session))
    return 0

if __name__=="__main__":raise SystemExit(main())
