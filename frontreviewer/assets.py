"""Locate bundled generic web runtimes in an installed package or a source checkout."""
from pathlib import Path

def web_asset(name: str) -> Path:
    if name not in {"contract_probe.js", "state_adapter_runner.js", "value_validation.js"}:
        raise ValueError("Unknown web runtime asset")
    package = Path(__file__).resolve().parent
    # An installed distribution stores the canonical web/ source as package data.
    # The source fallback preserves public web helpers and developer usage.
    for root in (package / "web", package.parent / "web"):
        candidate = root / name
        if candidate.is_file():
            return candidate
    raise FileNotFoundError(f"FrontReviewer web runtime not installed: {name}")
