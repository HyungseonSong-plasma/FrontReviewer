"""Bounded static dependency discovery for ordinary inline JavaScript.

Parse-only optional Node/Acorn adapter; no target script execution, external
script fetching, browser emulation or claim of full interprocedural dataflow.
Lexical bindings, direct-call may-summaries and explicit DOM writes/guards
provide source-anchored hypotheses. Unknown syntax and aliasing are held.
"""
from __future__ import annotations
from collections import defaultdict,Counter
from dataclasses import dataclass,field
from hashlib import sha256
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import shutil
import subprocess
from typing import Any

SCHEMA="frontreviewer.dependency-discovery/0.1"
FUN={"FunctionDeclaration","FunctionExpression","ArrowFunctionExpression"}
PROJECTIONS={"textContent","innerHTML","innerText","hidden","disabled","value","checked","className","ariaLabel"}
DOM_INPUT={"value","checked","files","selectedIndex"}
MUTATORS={"push","pop","shift","unshift","splice","sort","reverse","set","add","delete","clear"}
MAX_SCRIPTS=24
MAX_TOTAL=1_500_000
MAX_EDGES=1500
MAX_GRAPH_EDGES=160
CAP=64
def _sha(s):return sha256(s.encode()).hexdigest()
def _digest(x):return _sha(json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(",",":")))
def _seal(x,key):return {**x,key:_digest(x)}
def _check(x,key):
    if x.get(key)!=_digest({k:v for k,v in x.items() if k!=key}):raise ValueError("Changed dependency report")
def _nodes(n):
    if not isinstance(n,dict):return
    for k,v in n.items():
        if isinstance(v,dict) and isinstance(v.get("type"),str):yield v
        elif isinstance(v,list):
            yield from (x for x in v if isinstance(x,dict) and isinstance(x.get("type"),str))
def _walk(n,*,own=False,root=True):
    if not isinstance(n,dict):return
    yield n
    if own and not root and n.get("type") in FUN:return
    for c in _nodes(n):yield from _walk(c,own=own,root=False)
def _pattern(n):
    if not isinstance(n,dict):return []
    t=n["type"]
    if t=="Identifier":return [n]
    if t=="RestElement":return _pattern(n["argument"])
    if t=="AssignmentPattern":return _pattern(n["left"])
    if t=="ArrayPattern":return [x for item in n["elements"] for x in _pattern(item)]
    if t=="ObjectPattern":return [x for p in n["properties"] for x in _pattern(p.get("value",p.get("argument")))]
    return []
def _prop(n):
    if not isinstance(n,dict) or n.get("type")!="MemberExpression":return None
    p=n["property"]
    return p.get("name") if not n.get("computed") and p["type"]=="Identifier" else p.get("value") if p["type"]=="Literal" and isinstance(p.get("value"),str) else None
def _literal(n):
    return n.get("value") if isinstance(n,dict) and n.get("type")=="Literal" and isinstance(n.get("value"),str) else None

class _Scripts(HTMLParser):
    def __init__(self,html):
        super().__init__(convert_charrefs=False)
        self.html=html;self.lines=[0]+[m.end() for m in re.finditer("\n",html)];self.scripts=[];self.active=None;self.inert=[];self.inline_handlers=0
        self.feed(html);self.close()
        if self.active:self.scripts.append({**self.active,"status":"UNCLOSED_SCRIPT","code":""})
    def pos(self):
        a,b=self.getpos();return self.lines[a-1]+b
    def handle_starttag(self,tag,attrs):
        self.inline_handlers+=sum(k.startswith("on") and bool(v) for k,v in attrs)
        if tag in ("template","noscript"):self.inert.append(tag)
        if tag!="script":return
        a=dict(attrs);typ=(a.get("type") or "").lower().split(";")[0].strip()
        status="ELIGIBLE" if typ in ("","text/javascript","application/javascript","module","text/ecmascript","application/ecmascript") else "NON_EXECUTABLE_OR_UNSUPPORTED_TYPE" if typ in ("application/json","application/ld+json","importmap","speculationrules","text/template","text/html") else "UNSUPPORTED_SCRIPT_TYPE"
        if self.inert:status="INERT_CONTAINER"
        elif "src" in a:status="EXTERNAL_NOT_FETCHED"
        self.active={"id":f"script:{len(self.scripts)}","start":self.pos()+len(self.get_starttag_text()),"module":typ=="module","status":status}
    def handle_startendtag(self,tag,attrs):
        # A slash does not reliably close an HTML script; withhold it.
        if tag=="script":self.scripts.append({"id":f"script:{len(self.scripts)}","start":self.pos(),"module":False,"status":"SELF_CLOSING_SCRIPT_UNSUPPORTED","code":""})
    def handle_endtag(self,tag):
        if tag=="script" and self.active:
            a=self.active;self.scripts.append({**a,"code":self.html[a["start"]:self.pos()] if a["status"]=="ELIGIBLE" else ""});self.active=None
        if tag in ("template","noscript") and tag in self.inert:
            self.inert.remove(tag)

@dataclass
class Scope:
    parent:Any
    kind:str
    bindings:dict=field(default_factory=dict)

class Index:
    """Lexical binding table; function/block/loop/catch scopes stay independent."""
    def __init__(self,ast):
        self.root=Scope(None,"program");self.sc={};self.bindings={};self.functions={};self.fn_binding={};self.fn_scope={};self.params={};self.fns=[];self.issues=set()
        self.visit(ast,self.root,program=True)
        for n in _walk(ast):
            if n["type"] in ("AssignmentExpression","UpdateExpression"):
                b=self.resolve(n.get("left",n.get("argument")))
                if b in self.fn_binding:
                    self.fn_binding.pop(b);self.issues.add("REASSIGNED_FUNCTION_UNRESOLVED")
    def bind(self,n,s,kind):
        name=n["name"]
        if kind=="var":
            while s.kind not in ("program","function"):s=s.parent
        if name in s.bindings:
            b=s.bindings[name]
            if kind not in ("var","function"):self.issues.add("REDECLARATION_OR_UNSUPPORTED_BINDING")
            return b
        b=f"b:{n['start']}:{name}";s.bindings[name]=b
        self.bindings[b]={"name":name,"kind":kind,"global":s.kind=="program","start":n["start"],"node":n,"scope":s}
        return b
    def resolve(self,n):
        if not isinstance(n,dict) or n.get("type")!="Identifier":return None
        s=self.sc.get(id(n))
        while s:
            if n["name"] in s.bindings:return s.bindings[n["name"]]
            s=s.parent
        return None
    def visit(self,n,s,program=False,function_binding=None):
        if not isinstance(n,dict):return
        t=n.get("type");self.sc[id(n)]=s
        if t in FUN:
            b=function_binding
            if t=="FunctionDeclaration" and n.get("id"):b=self.bind(n["id"],s,"function")
            fs=Scope(s,"function");self.fn_scope[id(n)]=fs
            fid=f"fn:{n['start']}";self.fns.append((fid,n));self.functions[fid]=n;self.params[fid]={}
            if t=="FunctionExpression" and n.get("id"):
                local=self.bind(n["id"],fs,"function");self.fn_binding[local]=fid
            if b:self.fn_binding[b]=fid
            for i,p in enumerate(n.get("params",[])):
                for pat in _pattern(p):self.params[fid][self.bind(pat,fs,"param")]=i
                self.visit(p,fs)
            self.visit(n["body"],fs)
            return
        if t in ("BlockStatement","ForStatement","ForOfStatement","ForInStatement","SwitchStatement","CatchClause"):
            s=Scope(s,"block");self.sc[id(n)]=s
            if t=="CatchClause":
                for p in _pattern(n.get("param")):self.bind(p,s,"catch")
        if t=="VariableDeclaration":
            for d in n["declarations"]:
                self.sc[id(d)]=s
                ids=_pattern(d["id"]);bs=[self.bind(x,s,n["kind"]) for x in ids]
                self.visit(d["id"],s)
                init=d.get("init")
                if init:self.visit(init,s,function_binding=bs[0] if len(bs)==1 and init["type"] in FUN else None)
            return
        if t=="ClassDeclaration" and n.get("id"):self.bind(n["id"],s,"class")
        if t=="ImportDeclaration":
            for x in n["specifiers"]:self.bind(x["local"],s,"import")
            self.issues.add("MODULE_IMPORT_NOT_FETCHED")
        if t in ("WithStatement","ImportExpression"):self.issues.add("DYNAMIC_SCOPE_OR_IMPORT")
        if t=="CallExpression" and n.get("callee",{}).get("type")=="Identifier" and n["callee"].get("name") in ("eval","Function"):self.issues.add("DYNAMIC_CODE_NOT_ANALYZED")
        for c in _nodes(n):self.visit(c,s)

class Scan:
    def __init__(self,script,ast):
        self.s=script;self.ast=ast;self.ix=Index(ast);self.units=[("init",ast)]+self.ix.fns;self.summary={fid:{"returns":set(),"reads":set(),"writes":set(),"bool":False} for fid,_ in self.units}
        self.issues=set(self.ix.issues);self.dom_globals={};self.helper={};self.reassigned_globals=set();self.global_writes=set();self.edges=[];self.edge_keys=set();self.truncated=False
        for n in _walk(ast):
            if n["type"] in ("AssignmentExpression","UpdateExpression"):
                b=self.ix.resolve(n.get("left",n.get("argument")))
                if self.glob(b):self.reassigned_globals.add(b)
        for b,fid in self.ix.fn_binding.items():
            f=self.ix.functions[fid];body=f["body"];params=f.get("params",[])
            ret=body if f["type"]=="ArrowFunctionExpression" and body["type"]!="BlockStatement" else body.get("body",[{}])[0].get("argument") if body["type"]=="BlockStatement" and len(body.get("body",[]))==1 and body["body"][0]["type"]=="ReturnStatement" else None
            if ret and len(params)==1 and params[0]["type"]=="Identifier" and ret["type"]=="CallExpression":
                c=ret["callee"];a=ret["arguments"]
                if _prop(c)=="getElementById" and c["object"].get("name")=="document" and self.ix.resolve(c["object"]) is None and len(a)==1 and a[0].get("name")==params[0]["name"]:
                    self.helper[b]="getElementById"
    def anchor(self,n):
        a=n["start"];b=min(n["end"],a+350)
        return {"start":self.s["start"]+a,"end":self.s["start"]+b,"quote":self.s["code"][a:b]}
    def glob(self,b):
        return b in self.ix.bindings and self.ix.bindings[b]["global"] and self.ix.bindings[b]["kind"] not in ("function","class","import","param") and b not in self.ix.fn_binding
    def known(self,n):
        if not isinstance(n,dict) or n.get("type")!="CallExpression":return None
        return self.ix.fn_binding.get(self.ix.resolve(n["callee"]))
    def root(self,n):
        while isinstance(n,dict) and n["type"]=="MemberExpression":n=n["object"]
        return self.ix.resolve(n)
    def dom(self,n,aliases):
        if not isinstance(n,dict):return set()
        if n["type"]=="Identifier":
            b=self.ix.resolve(n);return aliases.get(b,self.dom_globals.get(b,set()))
        if n["type"]=="CallExpression":
            c=n["callee"];a=n["arguments"];v=_literal(a[0]) if a else None
            if not v or len(v)>120:return set()
            if self.ix.resolve(c) in self.helper:return {v}
            if c["type"]=="MemberExpression" and c["object"].get("name")=="document" and self.ix.resolve(c["object"]) is None:
                p=_prop(c)
                if p=="getElementById":return {v}
                if p=="querySelector" and re.fullmatch(r"#[A-Za-z0-9_-]+",v):return {v[1:]}
        return set()
    def subst(self,values,callee,args):
        out=set()
        for x in values:
            prefix="param:"+callee+":"
            if x.startswith(prefix):
                i=int(x[len(prefix):])
                if i<len(args):out.update(args[i])
            else:out.add(x)
        return self.bound(out)
    def bound(self,s):
        if len(s)>CAP:self.truncated=True;return set(sorted(s)[:CAP])
        return s
    def dep(self,n,env,aliases,depth=0):
        if not isinstance(n,dict):return set()
        if depth>80:self.truncated=True;return set()
        t=n["type"]
        if t=="Identifier":
            b=self.ix.resolve(n)
            if self.glob(b) and b not in self.dom_globals:return {b}
            return set(env.get(b,set()))
        if t in FUN or t in ("Literal","ThisExpression","Super","MetaProperty"):return set()
        if t=="MemberExpression":
            d=self.dom(n["object"],aliases);p=_prop(n)
            if len(d)==1 and "__unknown__" not in d and p in DOM_INPUT:return {"dominput:"+next(iter(d))}
            out=self.dep(n["object"],env,aliases,depth+1)
            if n.get("computed"):out|=self.dep(n["property"],env,aliases,depth+1)
            return self.bound(out)
        if t=="CallExpression":
            a=[self.dep(x,env,aliases,depth+1) for x in n["arguments"]];fid=self.known(n)
            if fid:return self.subst(self.summary[fid]["returns"],fid,a)
            # Unknown call result is a conservative input may-dependency,
            # never evidence that hidden state was read or written.
            out=set().union(*a) if a else set()
            if n["callee"]["type"]=="MemberExpression":out|=self.dep(n["callee"]["object"],env,aliases,depth+1)
            return self.bound(out)
        if t=="Property":
            out=self.dep(n["value"],env,aliases,depth+1)
            if n.get("computed"):out|=self.dep(n["key"],env,aliases,depth+1)
            return self.bound(out)
        return self.bound(set().union(*(self.dep(x,env,aliases,depth+1) for x in _nodes(n))))
    def local(self,fid,unit):
        body=unit if fid=="init" else unit["body"]
        owned=list(_walk(body,own=True))
        # Function declarations/expressions are separate units. Do not scan
        # their bodies as part of a caller's immediate effects.
        env={b:{f"param:{fid}:{i}"} for b,i in self.ix.params.get(fid,{}).items()};aliases={};assigned=[]
        for n in owned:
            if n["type"]=="VariableDeclarator" and n.get("init"):
                for pat in _pattern(n["id"]):assigned.append((self.ix.resolve(pat),n["init"],n))
            elif n["type"]=="AssignmentExpression" and n["left"]["type"]=="Identifier":assigned.append((self.ix.resolve(n["left"]),n["right"],n))
        for _ in range(8):
            change=False
            for b,rhs,n in assigned:
                if b is None:continue
                d=self.dom(rhs,aliases)
                if d:
                    old=aliases.get(b,set());new=old|d
                    # A potentially reassigned/ambiguous alias is not promoted.
                    if new!=old:aliases[b]=new;change=True
                if self.glob(b):continue
                old=env.get(b,set());new=self.bound(old|self.dep(rhs,env,aliases))
                if old!=new:env[b]=new;change=True
            if not change:break
        else:self.truncated=True
        # Disqualify aliases with unknown assignments or multiple targets.
        for b,rhs,_ in assigned:
            if b in aliases and not self.dom(rhs,aliases):aliases[b].add("__unknown__")
        if fid=="init":
            for b,d in aliases.items():
                if self.glob(b) and b not in self.reassigned_globals and len(d)==1 and "__unknown__" not in d:self.dom_globals[b]=d
        reads=set();writes=set();ret=set();bools=set();has_return=False;has_branch=False
        for n in owned:
            t=n["type"]
            # Read only expression positions, not declaration identifiers,
            # object keys or assignment destinations of simple assignments.
            exprs=[]
            if t=="VariableDeclarator":exprs=[n.get("init")]
            elif t=="AssignmentExpression":exprs=[n["right"]]+([n["left"]] if n["operator"]!="=" else [])
            elif t in ("IfStatement","ConditionalExpression","WhileStatement","DoWhileStatement","ForStatement"):exprs=[n.get("test")]
            elif t=="SwitchStatement":exprs=[n["discriminant"]]
            elif t in ("ReturnStatement","ThrowStatement"):exprs=[n.get("argument")]
            elif t=="CallExpression":exprs=n["arguments"]+([n["callee"]["object"]] if n["callee"]["type"]=="MemberExpression" else [])
            elif t=="ExpressionStatement" and n["expression"]["type"] not in ("AssignmentExpression","CallExpression"):exprs=[n["expression"]]
            elif t in ("ForInStatement","ForOfStatement"):exprs=[n["right"]]
            for expr in exprs:reads.update(self.dep(expr,env,aliases))
            if t in ("AssignmentExpression","UpdateExpression"):
                lhs=n.get("left",n.get("argument"));b=self.root(lhs)
                if self.glob(b) and not self.dom(lhs,aliases) and b not in self.dom_globals:writes.add(b)
            if t=="CallExpression":
                f=self.known(n);args=[self.dep(a,env,aliases) for a in n["arguments"]]
                if f:
                    reads.update(self.subst(self.summary[f]["reads"],f,args));writes.update(self.summary[f]["writes"])
                elif _prop(n["callee"]) in MUTATORS:
                    b=self.root(n["callee"]["object"])
                    # Mutating-looking member methods are unresolved effects,
                    # not definite writes or commit evidence.
                    if self.glob(b):self.issues.add("POSSIBLE_MEMBER_MUTATION_NOT_RESOLVED")
            if t=="ReturnStatement":
                has_return=True;arg=n.get("argument");ret.update(self.dep(arg,env,aliases))
                if arg and arg["type"]=="Literal" and type(arg.get("value")) is bool:bools.add(arg["value"])
            if t in ("IfStatement","ConditionalExpression","SwitchStatement"):has_branch=True
        if fid!="init" and unit["type"]=="ArrowFunctionExpression" and body["type"]!="BlockStatement":
            has_return=True;ret.update(self.dep(body,env,aliases))
        # Returning a boolean/value behind branches may depend on control
        # inputs even when the return expression itself is a literal.
        if has_return and has_branch:ret.update(reads)
        return {"returns":self.bound(ret),"reads":self.bound(reads),"writes":self.bound(writes),"bool":bools=={True,False}},env,aliases,owned
    def add_edge(self,kind,root,target,sink,**extra):
        if root==target or not (self.glob(root) or root.startswith("dominput:")):return
        key=(kind,root,target,sink["start"])
        if key in self.edge_keys:return
        if len(self.edges)>=MAX_EDGES:self.truncated=True;return
        self.edge_keys.add(key)
        self.edges.append({"kind":kind,"source":root,"target":target,"sink":self.anchor(sink),
            "source_declaration":self.anchor(self.ix.bindings[root]["node"]) if root in self.ix.bindings else None,**extra})
    def guards(self,owned,fid,env,aliases):
        def boolean_pred(expr):
            neg=False
            if expr.get("type")=="UnaryExpression" and expr.get("operator")=="!":neg=True;expr=expr["argument"]
            f=self.known(expr)
            return (expr,f,neg) if f and self.summary[f]["bool"] else (None,None,False)
        def early_return(n):
            if n["type"]=="ReturnStatement":return True
            return n["type"]=="BlockStatement" and len(n.get("body",[]))==1 and n["body"][0]["type"]=="ReturnStatement"
        for n in owned:
            if n["type"] not in ("BlockStatement","SwitchCase","Program"):continue
            seq=n.get("body",n.get("consequent",[]))
            if not isinstance(seq,list):continue
            for i,stmt in enumerate(seq):
                if stmt["type"]!="IfStatement":continue
                call,f,neg=boolean_pred(stmt["test"])
                if not f:continue
                if neg and not stmt.get("alternate") and early_return(stmt["consequent"]):targets=seq[i+1:]
                elif not neg:targets=[stmt["consequent"]]
                else:continue
                # Positive branch or lexical early-return guard. Only a
                # statically known state-writing callee yields a candidate.
                argdeps=[self.dep(x,env,aliases) for x in call["arguments"]]
                roots=self.subst(self.summary[f]["reads"],f,argdeps)|self.subst(self.summary[f]["returns"],f,argdeps)
                for target in targets:
                    for c in _walk(target,own=True):
                        if c["type"]!="CallExpression":continue
                        g=self.known(c)
                        if not g or not self.summary[g]["writes"]:continue
                        for b in roots:self.add_edge("CONTROL_GUARD_MAY",b,"operation:"+g,c,
                            owning_function=fid,predicate=f,predicate_call=self.anchor(call),
                            predicate_definition=self.anchor(self.ix.functions[f]),written_state=sorted(self.summary[g]["writes"]),
                            conditional_dependency="Confirm this predicate is a prerequisite of the consequential write, not unrelated flow control.")
    def run(self):
        # Bounded, context-insensitive function summaries with symbolic
        # parameters substituted at direct call sites.
        converged=False
        for _ in range(12):
            changed=False
            for fid,n in self.units:
                cur,_,_,_=self.local(fid,n);old=self.summary[fid]
                if cur!=old:self.summary[fid]=cur;changed=True
            if not changed:converged=True;break
        if not converged:self.truncated=True;self.issues.add("SUMMARY_ITERATION_LIMIT")
        for fid,n in self.units:
            sm,env,aliases,owned=self.local(fid,n);self.global_writes.update(sm["writes"])
            for x in owned:
                t=x["type"]
                if t=="VariableDeclarator" and x.get("init") and x["id"]["type"]=="Identifier":
                    lhs=x["id"];rhs=x["init"]
                elif t=="AssignmentExpression":lhs=x["left"];rhs=x["right"]
                else:continue
                roots=self.dep(rhs,env,aliases)
                call_witnesses=[{"function":f,"call":self.anchor(c)} for c in _walk(rhs,own=True) if (f:=self.known(c))][:16]
                ds=self.dom(lhs["object"],aliases) if lhs["type"]=="MemberExpression" else set()
                if _prop(lhs) in PROJECTIONS and len(ds)==1 and "__unknown__" not in ds:
                    for b in roots:self.add_edge("STATE_PROJECTION_MAY",b,"dom:"+next(iter(ds)),x,
                         owning_function=fid,property=_prop(lhs),rhs=self.anchor(rhs),call_witnesses=call_witnesses,conditional_dependency="Verify runtime target, update timing and scope; no DOM coercion or execution was observed.")
                elif (b:=self.root(lhs)) and self.glob(b) and b not in self.dom_globals:
                    for src in roots:self.add_edge("DATA_FLOW_MAY",src,b,x,
                         owning_function=fid,rhs=self.anchor(rhs),call_witnesses=call_witnesses,conditional_dependency="Confirm this is maintained derived state, not an explicit snapshot, draft or unrelated field of a shared object.")
            self.guards(owned,fid,env,aliases)
        # Discard readonly global state roots from automatic change scenarios,
        # but retain syntactic read/assignment evidence in the report.
        symbols={}
        for b,x in self.ix.bindings.items():
            if self.glob(b) and b not in self.dom_globals:
                symbols[b]={"name":x["name"],"kind":x["kind"],"mutable_candidate":x["kind"] in ("let","var") or b in self.global_writes,"declaration":self.anchor(x["node"])}
        functions={f:{"label":(n.get("id") or {}).get("name") or f,"definition":self.anchor(n),
                      "reads":sorted(self.summary[f]["reads"]),"returns":sorted(self.summary[f]["returns"]),
                      "writes":sorted(self.summary[f]["writes"]),"boolean_return_witness":self.summary[f]["bool"]} for f,n in self.ix.fns}
        from .event_route_discovery import discover_routes,discover_templates
        event_routes,route_limited=discover_routes(self)
        template_markers,template_limited=discover_templates(self)
        if route_limited or template_limited:self.truncated=True;self.issues.add("EVENT_OR_TEMPLATE_BUDGET")
        return {"symbols":symbols,"functions":functions,"edges":self.edges,"event_routes":event_routes,"template_markers":template_markers,"issues":sorted(self.issues),
                "analysis_status":"PARTIAL_BUDGET" if self.truncated else "BOUNDED_STATIC_ANALYSIS",
                "summary_converged":converged,"edge_counts":dict(Counter(e["kind"] for e in self.edges))}

def discover_dependencies(html,*,parser_mode="auto",node_bin=None):
    """Parse eligible inline scripts; preserve unavailable/partial coverage."""
    if not isinstance(html,str) or len(html.encode())>8*1024*1024:raise ValueError("Expected bounded HTML source")
    if parser_mode not in ("auto","node_internal","off"):raise ValueError("Unknown parser mode")
    extractor=_Scripts(html);scripts=extractor.scripts;eligible=[];total=0
    for s in scripts:
        if s["status"]!="ELIGIBLE":continue
        if len(eligible)>=MAX_SCRIPTS or len(s["code"].encode("utf-16-le"))//2>500000 or total+len(s["code"])>MAX_TOTAL:
            s["status"]="SCRIPT_BUDGET";continue
        eligible.append(s);total+=len(s["code"])
    batch={};status="NO_ELIGIBLE_INLINE_SCRIPT"
    if eligible:
        node=node_bin or shutil.which("node")
        if parser_mode=="off":status="PARSER_DISABLED"
        elif not node:status="NODE_UNAVAILABLE"
        else:
            cmd=[node]
            if parser_mode=="node_internal":cmd+=["--expose-internals"]
            cmd+=[str(Path(__file__).parent/"js"/"parse_static.cjs")]
            if parser_mode=="node_internal":cmd+=["--allow-node-internal"]
            try:
                p=subprocess.run(cmd,input=json.dumps({"scripts":[{k:s[k] for k in ("id","code","module")} for s in eligible]}),text=True,capture_output=True,timeout=25,check=False)
                batch=json.loads(p.stdout) if p.returncode==0 and len(p.stdout)<=25_000_000 else {}
                status=batch.get("status","PARSER_PROCESS_ERROR")
            except (OSError,subprocess.TimeoutExpired,ValueError,RecursionError):status="PARSER_PROCESS_ERROR"
    parsed={s["id"]:s for s in batch.get("scripts",[])};results=[]
    for s in scripts:
        row={k:v for k,v in s.items() if k!="code"}
        if s["status"]=="ELIGIBLE":
            p=parsed.get(s["id"],{})
            row["status"]=p.get("status",status)
            if row["status"]=="PARSED":
                try:
                    row.update(Scan(s,p["ast"]).run());row["node_count"]=p["node_count"]
                except (RecursionError,KeyError,TypeError,ValueError):
                    row["status"]="ANALYSIS_UNSUPPORTED_OR_BUDGET"
        results.append(row)
    counts=Counter(s["status"] for s in results)
    uncovered=sum(v for k,v in counts.items() if k not in ("PARSED","NON_EXECUTABLE_OR_UNSUPPORTED_TYPE","INERT_CONTAINER"))
    partial=bool(uncovered or extractor.inline_handlers or len(eligible)>1 or any(s.get("analysis_status")=="PARTIAL_BUDGET" or s.get("issues") for s in results))
    return _seal({"schema":SCHEMA,"source_sha256":_sha(html),"parser_status":status,
                  "parser_provider":batch.get("provider"),"parser_version":batch.get("version"),"scripts":results,
                  "coverage":{"statuses":dict(counts),"uncovered_scripts":uncovered,"inline_handlers_not_analyzed":extractor.inline_handlers,"partial":partial,
                              "scope":"Independent inline scripts only; no external code, event attributes, dynamic calls, runtime reachability, DOM existence or backend operations verified."},
                  "release_gate":"INCOMPLETE_RUNTIME_VERIFICATION"},"report_sha256")

def build_dependency_graph(html,report,*,focus=(),max_edges=MAX_GRAPH_EDGES):
    """Convert source-anchored candidate edges to a conditional semantic graph."""
    from .consequence_reasoning import graph_from_static_mapping
    _check(report,"report_sha256")
    if report["source_sha256"]!=_sha(html):raise ValueError("Report belongs to another source")
    if type(max_edges) is not int or not 1<=max_edges<=MAX_GRAPH_EDGES:raise ValueError("Invalid graph budget")
    if isinstance(focus,str):raise ValueError("Focus must be a collection of exact symbol names")
    focus=set(focus);nodes={};edges=[];scenarios={};omitted=0;filtered=0;seen=set()
    relations={"DATA_FLOW_MAY":"derived_value","STATE_PROJECTION_MAY":"state_projection","CONTROL_GUARD_MAY":"requires_valid_state"}
    def make_id(script,b):return "dd:"+_sha(script["id"]+"|"+b)[:24]
    def label(script,b):
        if b in script["symbols"]:return script["symbols"][b]["name"]
        if b.startswith("operation:"):return script["functions"][b.removeprefix("operation:")]["label"]
        return "#"+b.split(":",1)[1]
    def node(script,b,evidence):
        ident=make_id(script,b)
        return {"id":ident,"scope":script["id"],"owner":("DOM "+label(script,b) if b.startswith(("dom:","dominput:")) else "Operation "+label(script,b) if b.startswith("operation:") else "Script state "+label(script,b))[:500],"label":label(script,b)[:500],"capabilities":{},"evidence":evidence}
    for script in report["scripts"]:
        candidates=script.get("edges",[])
        if not candidates:continue
        symbols=script["symbols"]
        # Focus is an optional subgraph, not evidence of exhaustive scope.
        roots={b for b,v in symbols.items() if v["name"] in focus}
        if focus:
            for _ in range(len(symbols)+1):
                nxt=roots|{e["target"] for e in candidates if e["source"] in roots}
                if nxt==roots:break
                roots=nxt
            filtered+=sum(e["source"] not in roots for e in candidates)
            candidates=[e for e in candidates if e["source"] in roots]
        candidates=sorted(candidates,key=lambda e:({"CONTROL_GUARD_MAY":0,"STATE_PROJECTION_MAY":1,"DATA_FLOW_MAY":2}[e["kind"]],e["sink"]["start"],e["source"],e["target"]))
        for e in candidates:
            src,target=e["source"],e["target"];a,b=make_id(script,src),make_id(script,target);rel=relations[e["kind"]]
            key=(a,b,rel)
            if key in seen:continue
            if len(edges)>=max_edges or len(nodes)+len({a,b}-nodes.keys())>256:omitted+=1;continue
            seen.add(key)
            nodes.setdefault(a,node(script,src,e["source_declaration"] or e["sink"]))
            nodes.setdefault(b,node(script,target,e["sink"]))
            edges.append({"id":"de:"+_sha("|".join(key))[:24],"source":a,"target":b,"relation":rel,
                          "evidence":e["sink"],"conditional_dependency":e["conditional_dependency"]})
            if src.startswith("dominput:") or symbols.get(src,{}).get("mutable_candidate"):
                if a not in scenarios:
                    if len(scenarios)>=64:omitted+=1;continue
                    scenarios[a]={"id":"ds:"+_sha(a)[:24],"node":a,"impact":"value_may_change","description":"Potential change of "+label(script,src)[:300],"evidence":nodes[a]["evidence"]}
    return graph_from_static_mapping(html,{"nodes":list(nodes.values()),"edges":edges,"scenarios":list(scenarios.values())},
                incomplete=bool(report["coverage"]["partial"] or omitted or filtered or focus),omitted_scopes=omitted+filtered)

def main(argv=None):
    import argparse
    from .consequence_reasoning import analyze_consequences
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("html",type=Path);p.add_argument("--out",type=Path,required=True)
    p.add_argument("--parser-mode",choices=("auto","node_internal","off"),default="auto");p.add_argument("--focus",action="append",default=[])
    args=p.parse_args(argv);html=args.html.read_text(encoding="utf8")
    report=discover_dependencies(html,parser_mode=args.parser_mode);graph=build_dependency_graph(html,report,focus=args.focus)
    args.out.write_text(json.dumps({"dependency_discovery":report,"static_consequence_reasoning":analyze_consequences(graph)},ensure_ascii=False,indent=2),encoding="utf8")
    print(report["parser_status"],report["coverage"]["statuses"],len(graph["edges"]),"conditional graph edges")
    return 2
if __name__=="__main__":raise SystemExit(main())
