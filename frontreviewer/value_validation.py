"""Declarative value contracts, independent of product labels and UI framework."""
import math
import re
from decimal import Decimal, InvalidOperation

_NUMBER = re.compile(r"^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$", re.ASCII)

def finite_number(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, str):
        value = value.strip()
        if not _NUMBER.fullmatch(value):
            return None
    elif not isinstance(value, (int, float)):
        return None
    try:
        value = float(value)
    except (ValueError, OverflowError):
        return None
    return value if math.isfinite(value) else None


MAX_SAFE_INTEGER = 2**53 - 1

def integer_issue(value, number):
    """Portable exact-integer contract for browser/JSON numeric values.
    Inspect strings before rounding can erase fractional digits.
    Already parsed numeric values cannot recover the original spelling.
    """
    if isinstance(value, str):
        try:
            exact = Decimal(value.strip())
            if exact != exact.to_integral_value(): return "integer"
            if abs(exact) > MAX_SAFE_INTEGER: return "integer_precision"
        except (InvalidOperation, OverflowError, ValueError):
            return "integer_precision"
    elif not number.is_integer():
        return "integer"
    elif abs(number) > MAX_SAFE_INTEGER:
        return "integer_precision"
    return None


def json_equal(a,b):
    """JSON value equality: booleans are not numbers; numeric 1 == 1.0.
    Missing keys must be tested by the caller before comparing values.
    """
    if isinstance(a,bool) or isinstance(b,bool):
        return isinstance(a,bool) and isinstance(b,bool) and a==b
    if isinstance(a,(int,float)) and isinstance(b,(int,float)):return a==b
    if type(a) is not type(b):return False
    if isinstance(a,list):return len(a)==len(b) and all(json_equal(x,y) for x,y in zip(a,b))
    if isinstance(a,dict):return a.keys()==b.keys() and all(json_equal(a[k],b[k]) for k in a)
    return a==b

def validate_value(value, schema, path):
    """Return machine-readable issues. Blank strings never coerce to zero."""
    kind = schema.get("kind")
    def issue(code):
        return [{"path":path, "code":code}]
    missing = value is None or (isinstance(value,str) and not value.strip())
    if missing:
        return issue("required") if schema.get("required",True) else []
    if kind=="number":
        n=finite_number(value)
        if n is None:return issue("number")
        if schema.get("integer"):
            problem=integer_issue(value,n)
            if problem:return issue(problem)
        if "min" in schema and (n<schema["min"] or (schema.get("exclusive_min") and n==schema["min"])):return issue("minimum")
        if "max" in schema and (n>schema["max"] or (schema.get("exclusive_max") and n==schema["max"])):return issue("maximum")
    elif kind=="text" and not isinstance(value,str):
        return issue("text")
    elif kind=="boolean" and not isinstance(value,bool):
        return issue("boolean")
    elif kind=="choice" and not any(json_equal(value,c) for c in schema.get("choices",[])):
        return issue("choice")
    elif kind=="collection":
        if not isinstance(value,list):return issue("collection")
        if len(value)<schema.get("min_items",0):return issue("min_items")
        problems=[];seen=[];keys=schema.get("unique_by",[])
        for i,row in enumerate(value):
            prefix=f"{path}.{i}"
            if not isinstance(row,dict):
                problems.append({"path":prefix,"code":"record"});continue
            for key,spec in schema.get("items",{}).items():
                problems.extend(validate_value(row.get(key),spec,f"{prefix}.{key}"))
            if keys:
                ident=[row.get(k).strip() if isinstance(row.get(k),str) else row.get(k) for k in keys]
                if any(json_equal(ident,x) for x in seen):problems.append({"path":prefix,"code":"duplicate"})
                seen.append(ident)
        return problems
    return []


def collection_sum(rows, field):
    if not isinstance(rows,list):return None
    xs=[finite_number(r.get(field)) if isinstance(r,dict) else None for r in rows]
    if any(x is None for x in xs):return None
    result=sum(xs)
    return result if math.isfinite(result) else None

def field_active(context, field, sample):
    condition=context.get("field_conditions",{}).get(field)
    return not condition or (condition["field"] in sample and json_equal(sample[condition["field"]],condition["equals"]))

def field_schema(field):
    schema={"kind":field["kind"],**field.get("validation",{})}
    if field["kind"]=="choice":schema["choices"]=field["choices"]
    if field["kind"]=="number" and field.get("bounds") is not None:
        lo,hi=field["bounds"]
        if "min" not in schema or lo>schema["min"]:schema.update(min=lo,exclusive_min=False)
        if "max" not in schema or hi<schema["max"]:schema.update(max=hi,exclusive_max=False)
    return schema

def validate_context_values(model, cid, sample, include_sums=True):
    """Validate committed values (not layout). Conditional inactive inputs are
    ignored; the selected sweep uses its endpoints instead of a stale scalar."""
    if not isinstance(sample,dict):return [{"path":"*","code":"sample"}]
    ctx=model["contexts"][cid];fields=model["fields"];issues=[];selected=None
    if ctx.get("sweep_mode")=="exclusive_interval":
        sweep=sample.get("sweep")
        selected=sweep.get("field") if isinstance(sweep,dict) else None
        if selected not in ctx.get("sweep_fields",[]) or not field_active(ctx,selected,sample):
            issues.append({"path":"sweep.field","code":"selection"});selected=None
        else:
            schema=field_schema(fields[selected])
            issues.extend(validate_value(sweep.get("start"),schema,"sweep.start"))
            issues.extend(validate_value(sweep.get("end"),schema,"sweep.end"))
            issues.extend(validate_value(sweep.get("count"),{"kind":"number","min":2,"integer":True},"sweep.count"))
            start,end=finite_number(sweep.get("start")),finite_number(sweep.get("end"))
            if start is not None and end is not None and start>=end:issues.append({"path":"sweep","code":"interval_order"})
    required=ctx.get("fields",[])
    for fid in required+ctx.get("optional_fields",[]):
        field=fields[fid]
        if "validation" not in field or fid==selected or not field_active(ctx,fid,sample):continue
        schema=field_schema(field)
        if fid not in required and "required" not in field["validation"]:schema["required"]=False
        issues.extend(validate_value(sample.get(fid),schema,fid))
    if include_sums:
        for inv in model.get("invariants",[]):
            if inv["kind"]=="collection_sum" and inv["collection"] in required:
                total=collection_sum(sample.get(inv["collection"]),inv["property"])
                if total is None or not math.isclose(total,inv["target"],rel_tol=0,abs_tol=inv.get("tolerance",1e-6)):
                    issues.append({"path":inv["collection"],"code":"sum","expected":inv["target"],"observed":total})
    return issues
