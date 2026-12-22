"""Source-anchored, bounded event-route and generated-markup hints.

Called by dependency discovery with its lexical index and may-write summaries.
Nothing here executes a script. A route is a conditional candidate, not an
assertion of event dispatch, field identity, reachability, or handler success.
"""
from __future__ import annotations
from html.parser import HTMLParser
import re
from .dependency_discovery import FUN,_walk,_nodes,_literal,_prop

EVENTS={"input","change","click"}
ATTR_NAME=re.compile(r"^(?:id|data-[a-z][a-z0-9-]{0,60})$")
ATTR_VALUE=re.compile(r"^[A-Za-z0-9_.:-]{1,120}$")
MAX_ROUTES=256
MAX_TEMPLATES=384
_HOLE="FR_DYNAMIC_HOLE_32"

def _dataset_name(s):
    if not isinstance(s,str):return None
    x="data-"+re.sub(r"[A-Z]",lambda m:"-"+m.group().lower(),s)
    return x if ATTR_NAME.fullmatch(x) else None

def _members(n):
    path=[]
    while isinstance(n,dict) and n.get("type")=="MemberExpression":
        p=_prop(n)
        if p is None:return None,[]
        path.insert(0,p);n=n["object"]
    return n,path

def _callback(scan,arg):
    if arg.get("type") in FUN:
        return next((f for f,v in scan.ix.fns if v is arg),None)
    return scan.ix.fn_binding.get(scan.ix.resolve(arg))

def discover_routes(scan):
    found=[];truncated=False
    # Lexically indexed direct registration only; named callbacks resolve
    # through the existing function-binding table.
    _,_,aliases,owned=scan.local("init",scan.ast)
    for registration in owned:
        if registration["type"]!="CallExpression" or _prop(registration["callee"])!="addEventListener":continue
        args=registration["arguments"]
        if len(args)<2 or _literal(args[0]) not in EVENTS:continue
        event=_literal(args[0]);obj=registration["callee"]["object"];direct=scan.dom(obj,aliases)
        delegated=obj.get("type")=="Identifier" and obj.get("name")=="document" and scan.ix.resolve(obj) is None
        if not delegated and (len(direct)!=1 or "__unknown__" in direct):continue
        if direct and not ATTR_VALUE.fullmatch(next(iter(direct))):continue
        fid=_callback(scan,args[1])
        if not fid:continue
        fn=scan.ix.functions[fid];params=fn.get("params",[])
        if not params or params[0].get("type")!="Identifier":event_binding=None
        else:event_binding=scan.ix.resolve(params[0])
        body=fn["body"];nodes=list(_walk(body,own=True))
        # Resolve aliases assigned once to event.target or target.closest("button").
        alias={};bad=set()
        def is_event_target(expr):
            root,path=_members(expr)
            return event_binding is not None and path==["target"] and scan.ix.resolve(root)==event_binding
        for n in nodes:
            if n["type"]=="VariableDeclarator" and n["id"].get("type")=="Identifier":
                b=scan.ix.resolve(n["id"]);a=n.get("init");tag=None
                if isinstance(a,dict) and a.get("type")=="CallExpression" and _prop(a["callee"])=="closest" and is_event_target(a["callee"]["object"]) and len(a["arguments"])==1 and _literal(a["arguments"][0])=="button":tag="button"
                elif is_event_target(a):tag="any"
                if b in alias:bad.add(b)
                if tag:alias[b]=tag
            if n["type"] in ("AssignmentExpression","UpdateExpression"):
                b=scan.ix.resolve(n.get("left",n.get("argument")))
                if b is not None:bad.add(b)
        for b in bad:alias.pop(b,None)
        def path(n):
            root,parts=_members(n)
            if not isinstance(root,dict):return [],None
            b=scan.ix.resolve(root)
            if b in alias:return parts,alias[b]
            if event_binding is not None and b==event_binding and parts[:1]==["target"]:return parts[1:],"any"
            return [],None
        def atom(n):
            parts,tag=path(n)
            if parts==["id"]:return "id",tag
            if len(parts)==2 and parts[0]=="dataset":return _dataset_name(parts[1]),tag
            return None,None
        def guard(n):
            if n.get("type")=="LogicalExpression" and n["operator"]=="&&":
                a,ta=guard(n["left"]);b,tb=guard(n["right"])
                # Unsupported additional conjunct remains an unresolved gate.
                if a and b and (ta==tb or "any" in (ta,tb)):return a+b,tb if ta=="any" else ta
                return [],None
            if n.get("type")=="BinaryExpression":
                lhs,rhs=n["left"],n["right"];name,tag=atom(lhs)
                if not name:return [],None
                v=_literal(rhs)
                if n["operator"]=="===" and v and ATTR_VALUE.fullmatch(v):return [{"attribute":name,"value":v}],tag
                if n["operator"]=="!==" and rhs.get("type")=="Identifier" and rhs.get("name")=="undefined" and scan.ix.resolve(rhs) is None and name!="id":return [{"attribute":name,"value":None}],tag
                return [],None
            name,tag=atom(n)
            if name and name!="id":return [{"attribute":name,"value":None}],tag
            return [],None
        def emit(constraints,tag,branch,guard_node):
            nonlocal truncated
            if len(found)>=MAX_ROUTES:truncated=True;return
            writes=set();calls=[];props=set();operations=set()
            for n in _walk(branch,own=True):
                if n["type"] in ("AssignmentExpression","UpdateExpression"):
                    b=scan.root(n.get("left",n.get("argument")))
                    if scan.glob(b):writes.add(b)
                if n["type"]=="CallExpression":
                    f=scan.known(n)
                    if f:
                        operations.add(f)
                        ws=scan.summary[f]["writes"];writes.update(ws)
                        if ws and len(calls)<16:calls.append({"function":f,"call":scan.anchor(n),"may_write":sorted(ws)})
                if n["type"]=="MemberExpression":
                    parts,_=path(n)
                    if parts in (["value"],["checked"],["files"]):props.add(parts[0])
            if not writes and not direct and not operations:return
            # A bounded may-call closure helps identify a consequential
            # operation, not merely a shared global written elsewhere.
            todo=list(operations)
            while todo and len(operations)<96:
                f=todo.pop()
                for c in _walk(scan.ix.functions[f]["body"],own=True):
                    g=scan.known(c)
                    if g and g not in operations:
                        operations.add(g);todo.append(g)
                        if len(operations)>=96:break
            found.append({"event":event,"listener_kind":"DIRECT_ID" if direct else "DELEGATED_GUARD",
                          "constraints":constraints,"tag_hint":tag,"may_write":sorted(writes),
                          "event_value_reads":sorted(props),"calls":calls,"may_call":sorted(operations),"registration":scan.anchor(registration),
                          "guard":scan.anchor(guard_node) if guard_node else None,
                          "branch":scan.anchor(branch),"callback":fid,
                          "boundary":"Conditional lexical route; may-write summaries do not prove particular object fields, branch reachability or execution."})
        if direct:
            emit([{"attribute":"id","value":next(iter(direct))}],"any",body,None)
        else:
            # Only positive guards in the outer callback / else-if chain.
            # Nested branches inside an accepted route keep the outer guard.
            seq=body.get("body",[]) if body.get("type")=="BlockStatement" else []
            for stmt in seq:
                while stmt and stmt.get("type")=="IfStatement":
                    atoms,tag=guard(stmt["test"])
                    if atoms:
                        expanded=False
                        # Only a single directly known dispatch call and a
                        # switch on its first parameter. No arbitrary label
                        # matching or unknown fallthrough interpretation.
                        consequent=stmt["consequent"];expr=consequent.get("expression") if consequent.get("type")=="ExpressionStatement" else None
                        f=scan.known(expr) if expr else None
                        if f and len(expr["arguments"])==1:
                            attr,at=atom(expr["arguments"][0]);fn2=scan.ix.functions[f];pp=fn2.get("params",[])
                            if attr and len(pp)==1 and pp[0].get("type")=="Identifier":
                                body2=fn2["body"];seq2=body2.get("body",[]) if body2.get("type")=="BlockStatement" else []
                                if len(seq2)==1 and seq2[0].get("type")=="SwitchStatement" and scan.ix.resolve(seq2[0]["discriminant"])==scan.ix.resolve(pp[0]):
                                    for sc in seq2[0]["cases"]:
                                        v=_literal(sc.get("test"))
                                        ss=sc["consequent"]
                                        if v and ATTR_VALUE.fullmatch(v) and ss and ss[-1]["type"] in ("BreakStatement","ReturnStatement","ThrowStatement"):
                                            emit([a for a in atoms if a["attribute"]!=attr]+[{"attribute":attr,"value":v}],at,sc,stmt["test"])
                                            expanded=True
                        if not expanded:emit(atoms,tag,stmt["consequent"],stmt["test"])
                    stmt=stmt.get("alternate")
    return found,truncated

class _Markup(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True);self.out=[]
    def handle_starttag(self,tag,attrs):
        if tag not in ("button","input","select","textarea","output","div","span","section","label"):return
        d=dict(attrs);markers={k:v for k,v in attrs if ATTR_NAME.fullmatch(k) and v is not None}
        if not markers:return
        literal={k:v for k,v in markers.items() if ATTR_VALUE.fullmatch(v) and _HOLE not in v}
        dynamic=sorted(k for k,v in markers.items() if _HOLE in v)
        if not literal and not dynamic:return
        self.out.append({"tag":tag,"literal_markers":literal,"dynamic_markers":dynamic,
                         "type":d.get("type") if _HOLE not in (d.get("type") or "") else None})
    handle_startendtag=handle_starttag

def discover_templates(scan):
    """Find markup-shaped string/template expressions; never resolve holes."""
    candidates=[];seen=set();truncated=False;nodes=list(_walk(scan.ast))
    def string_expr(n):
        return n.get("type")=="TemplateLiteral" or n.get("type")=="Literal" and isinstance(n.get("value"),str) or n.get("type")=="BinaryExpression" and n.get("operator")=="+"
    child_chain={id(c) for n in nodes if n["type"]=="BinaryExpression" and n.get("operator")=="+" for c in (n["left"],n["right"]) if string_expr(c)}
    def skeleton(n,depth=0):
        if depth>96:return _HOLE
        t=n.get("type")
        if t=="Literal" and isinstance(n.get("value"),str):return n["value"][:24000]
        if t=="TemplateLiteral":return _HOLE.join((q["value"].get("cooked") or "")[:24000] for q in n["quasis"])[:24000]
        if t=="BinaryExpression" and n.get("operator")=="+":return (skeleton(n["left"],depth+1)+skeleton(n["right"],depth+1))[:24000]
        return _HOLE
    for n in nodes:
        if not string_expr(n) or id(n) in child_chain:continue
        value=skeleton(n)
        if "<" not in value or ("data-" not in value and "id=" not in value):continue
        parser=_Markup()
        try:parser.feed(value);parser.close()
        except (ValueError,AssertionError):continue
        for row in parser.out:
            key=(row["tag"],tuple(sorted(row["literal_markers"].items())),tuple(row["dynamic_markers"]),row["type"],n["start"])
            if key in seen:continue
            if len(candidates)>=MAX_TEMPLATES:truncated=True;break
            seen.add(key);candidates.append({**row,"expression":scan.anchor(n),"status":"TEMPLATE_CANDIDATE_NOT_RENDERED"})
    return candidates,truncated
