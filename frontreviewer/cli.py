"""Stable entry point for installed FrontReviewer workflows."""
import argparse
import importlib
import sys
from . import __version__

COMMANDS = {
    "specify": ("specification_completion", "Complete a sparse brief and create a generation handoff"),
    "review": ("html_review", "Review exact HTML source and optional browser observations"),
    "refine": ("refinement_cli", "Prepare, submit and inspect a bounded host-driven refinement"),
    "browser": ("browser_cli", "Diagnose Chromium and requalify frozen workflows"),
    "contract": ("__main__", "Derive and verify a semantic interface contract"),
    "dependencies": ("dependency_discovery", "Discover bounded static JavaScript dependencies"),
    "parity": ("runtime_probe", "Compare Python and JavaScript validation"),
}

def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(prog="frontreviewer", description=__doc__,
        epilog="Run frontreviewer COMMAND --help for command-specific options.")
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("command", choices=tuple(COMMANDS), nargs="?",
                        help="; ".join(f"{k}: {v[1]}" for k,v in COMMANDS.items()))
    if not argv or argv[0] in {"-h","--help","--version"}:
        parser.parse_args(argv or ["--help"])
        return 0
    command = argv.pop(0)
    if command not in COMMANDS:
        parser.error(f"unknown command {command!r}")
    return importlib.import_module(f".{COMMANDS[command][0]}", __package__).main(argv)
