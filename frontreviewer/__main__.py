import argparse
import json
from pathlib import Path
from .core import load_model, synthesize, verify
from .reasoning import audit, compose_rules
from .reference import compare_reference

def main(argv=None):
    parser = argparse.ArgumentParser(description="Derive and check a semantic interface contract.")
    parser.add_argument("model")
    parser.add_argument("--candidate", help="Check existing semantic design JSON rather than synthesizing")
    parser.add_argument("--samples", help="Optional mapping from context to sample values")
    parser.add_argument("--out", default="build")
    parser.add_argument("--reasoning", help="Independent semantic facts and candidate observations JSON")
    parser.add_argument("--reference", help="Reference inventory, independently observed inventory and authorized overrides JSON")
    args = parser.parse_args(argv)
    model = load_model(args.model)
    design = json.loads(Path(args.candidate).read_text()) if args.candidate else synthesize(model)
    samples = json.loads(Path(args.samples).read_text()) if args.samples else None
    report = verify(model, design, samples)
    out = Path(args.out); out.mkdir(parents=True, exist_ok=True)
    for name, obj in [("design.json", design), ("report.json", report)]:
        (out/name).write_text(json.dumps(obj, indent=2, ensure_ascii=False)+"\n", encoding="utf-8")
    if args.reasoning:
        evidence = json.loads(Path(args.reasoning).read_text())
        derived = audit(evidence["facts"], evidence["observations"])
        derived["rule_candidates"] = compose_rules()
        (out/"reasoning.json").write_text(json.dumps(derived, indent=2, ensure_ascii=False)+"\n", encoding="utf-8")
        print(f"Reasoning: {len(derived['requirements'])} requirements, {len(derived['findings'])} findings")
    if args.reference:
        evidence = json.loads(Path(args.reference).read_text())
        comparison = compare_reference(evidence["expected"], evidence["observed"], evidence.get("overrides"))
        (out/"reference.json").write_text(json.dumps(comparison, indent=2, ensure_ascii=False)+"\n", encoding="utf-8")
        print(f"Reference: {len(comparison['checks'])} checks, {len(comparison['findings'])} findings")
    print(f"{report['gate']}: {report['obligation_count']} obligations, {report['errors']} errors, {report['notice_count']} notices")
    return 1 if report["gate"] == "blocked" else 0

if __name__ == "__main__":
    raise SystemExit(main())
