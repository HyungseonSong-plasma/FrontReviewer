"""Structural reference comparison, independent of visual style and product.

The caller extracts a semantic inventory from the reference, and independently
observes the candidate (e.g. a DOM adapter). Explicit overrides describe
authorized departures rather than treating every difference as a defect.
"""
from copy import deepcopy


def compare_reference(expected, observed, overrides=None):
    """Compare element properties, treating unknown observations separately.

    Inventories map stable semantic IDs to property mappings. None in the
    observed tree means a region was not inspected; an absent element in an
    inspected inventory is missing. Overrides map IDs to property patches,
    or None to explicitly remove an element.
    """
    baseline = deepcopy(expected)
    for key, patch in (overrides or {}).items():
        if patch is None:
            baseline.pop(key, None)
        else:
            baseline.setdefault(key, {}).update(patch)
    findings = []
    checks = []
    for key, props in sorted(baseline.items()):
        actual = observed.get(key, {})
        for prop, value in sorted(props.items()):
            found = None if actual is None else actual.get(prop)
            status = ("unobserved" if actual is None else
                      "missing" if key not in observed or prop not in actual else
                      "pass" if found == value else "mismatch")
            checks.append({"element": key, "property": prop, "expected": value,
                           "observed": found, "status": status})
    findings = [check for check in checks if check["status"] != "pass"]
    return {"checks": checks, "findings": findings}
