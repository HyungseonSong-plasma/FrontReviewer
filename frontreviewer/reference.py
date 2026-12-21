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


def compare_topology(expected, observed, overrides=None):
    """Compare ordered region ownership extracted independently of the candidate.

    Map each inspected logical parent to its ordered direct children. Include
    only relevant regions (not incidental wrappers). None means uninspected.
    An unexpected relevant child is a difference even if all expected ones exist.
    Optional overrides specify explicit authorized child-order replacements.
    This checks structural layout, not rendered spatial geometry.
    """
    def inventory(mapping):
        return {key: None if children is None else {"children": list(children)}
                for key, children in mapping.items()}
    return compare_reference(inventory(expected), inventory(observed),
                             inventory(overrides or {}))


def compare_spatial_relationships(expected, bounds):
    """Check relative geometry using measured boxes (x, y, width, height).

    Expected relations are (region A, relation, region B), where relation is
    left_of, above, aligned_top, aligned_left, or contains. Missing measurements
    are unobserved, not passes. A 2px tolerance handles subpixel rounding.
    """
    checks = []
    tolerance = 2
    for a, relation, b in expected:
        x = bounds.get(a)
        y = bounds.get(b)
        if relation not in {"left_of","above","aligned_top","aligned_left","contains"}:
            raise ValueError(f"Unknown spatial relationship: {relation}")
        if x is None or y is None:
            status = "unobserved"
        else:
            ax, ay, aw, ah = x
            bx, by, bw, bh = y
            if min(aw, ah, bw, bh) <= 0:
                status = "mismatch"
            else:
                passes = {
                    "left_of": ax + aw <= bx + tolerance,
                    "above": ay + ah <= by + tolerance,
                    "aligned_top": abs(ay-by) <= tolerance,
                    "aligned_left": abs(ax-bx) <= tolerance,
                    "contains": ax <= bx+tolerance and ay <= by+tolerance and ax+aw >= bx+bw-tolerance and ay+ah >= by+bh-tolerance
                }
                status = "pass" if passes[relation] else "mismatch"
        checks.append({"element": a, "property": relation, "expected": b,
                       "observed": [x, y], "status": status})
    return {"checks":checks,"findings":[c for c in checks if c["status"]!="pass"]}


def compare_action_affordances(expected, observed, overrides=None):
    """Compare independently inspected control symbols, not just their labels.

    Expected IDs hold icon name, position and accessible name. Observations
    include glyph_present, based on actual text/vector/CSS geometry markup,
    rather than an icon declaration alone. Render visibility is a separate
    observation; an absent measurement is not proof of visual correctness.
    Explicitly removed controls are represented by overrides[id] = None.
    """
    contracts={}
    for key, entry in expected.items():
        contracts[key]={"name":entry["name"],"position":entry["position"],
                        "accessible_name":entry["accessible_name"],"glyph_present":True}
    result=compare_reference(contracts,observed,overrides)
    return result
