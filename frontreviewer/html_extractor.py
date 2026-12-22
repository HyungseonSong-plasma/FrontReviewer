"""Bounded, source-aware HTML inventory and semantic observation extraction.

No script execution, CSS cascade, accessibility-tree emulation, or product
intent guesses. Lexical script hints and authored JSON models are not DOM.
"""
from __future__ import annotations
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from html.parser import HTMLParser
import hashlib,json,re
from principia import rule
from .core import validate_model,derive,ModelError
from .value_validation import field_schema

SCHEMA="frontreviewer.html-extract/0.1"
MAX_BYTES=8*1024*1024
MAX_NODES=40000
VOID=frozenset("area base br col embed hr img input link meta param source track wbr".split())
INERT_TREE={"template","noscript"}
IDREF_SINGLE={"for","form","list","aria-activedescendant","popovertarget","commandfor"}
IDREF_LIST={"aria-labelledby","aria-describedby","aria-controls","aria-owns","aria-details","aria-errormessage","headers","aria-flowto"}
CONTROL_ROLES={"button","link","checkbox","radio","switch","combobox","textbox","searchbox","slider","spinbutton","listbox","menuitem","menuitemcheckbox","menuitemradio","tab"}
LABELABLE={"button","input","select","textarea","meter","output","progress"}
CONTROL_TAGS={"button","input","select","textarea"}
SCRIPT_HINT=re.compile(r"<(button|input|select|textarea|form|table|tr|dialog)\b",re.I)
ACTION_LEXICAL=re.compile(r"\b(save|apply|create|submit|update|reserve|new|add|delete|remove|discard|cancel|reset|search|refresh|close|open)\b",re.I)

HTML_RULES=(
 rule("HTML.R.id_integrity",[("markup","declared_id")],("requires:id_integrity","unique_in_document"),"Document identifiers used as references require unambiguous identity."),
 rule("HTML.R.reference_integrity",[("markup","declared_id_reference")],("requires:reference_integrity","targets_resolve_uniquely"),"Explicit element references should target an existing unique identifier."),
 rule("HTML.R.source_name",[("control","interactive_element"),("name_evidence","assessable_markup")],("requires:source_name","name_candidate_present"),"An interactive element should declare a textual or programmatic name candidate; this is not a computed accessible name assertion."),
)

@dataclass
class Node:
    tag:str
    attrs:dict
    line:int
    col:int
    index:int
    parent:int|None
    children:list=field(default_factory=list)
    text_parts:list=field(default_factory=list)
    content:list=field(default_factory=list)
    path:str=""

class Document(HTMLParser):
    def __init__(self,source,max_nodes=MAX_NODES):
        super().__init__(convert_charrefs=True)
        if not isinstance(source,str) or len(source.encode("utf8"))>MAX_BYTES:raise ValueError("HTML source size limit")
        self.nodes=[];self.stack=[];self.max_nodes=max_nodes;self.truncated=False;self.duplicate_attrs=[];self._counts=defaultdict(int)
        self.feed(source);self.close()
    def handle_starttag(self,tag,attrs):
        if len(self.nodes)>=self.max_nodes:self.truncated=True;return
        # Limited optional-end-tag handling. Real DOM snapshots should be used for
        # malformed HTML and browser tree-construction semantics.
        if tag in {"li","option","p","tr","td","th"} and self.stack:
            top=self.nodes[self.stack[-1]].tag
            if top==tag or (top in {"td","th"} and tag in {"td","th","tr"}):self.stack.pop()
        index=len(self.nodes);parent=self.stack[-1] if self.stack else None
        order_key=(parent,tag);self._counts[order_key]+=1;count=self._counts[order_key]
        path=(self.nodes[parent].path+">" if parent is not None else "")+tag+":nth-of-type("+str(count)+")"
        if len(self.stack)>=256:raise ValueError("HTML nesting limit")
        node=Node(tag,{},*self.getpos(),index,parent,path=path)
        for k,v in attrs:
            if k in node.attrs:self.duplicate_attrs.append((index,k));continue
            node.attrs[k]=v if v is not None else ""
        self.nodes.append(node)
        if parent is not None:
            self.nodes[parent].children.append(index);self.nodes[parent].content.append(index)
        if tag not in VOID:self.stack.append(index)
    def handle_startendtag(self,tag,attrs):
        self.handle_starttag(tag,attrs)
        if tag not in VOID and self.stack and self.nodes[self.stack[-1]].tag==tag:self.stack.pop()
    def handle_endtag(self,tag):
        for i in range(len(self.stack)-1,-1,-1):
            if self.nodes[self.stack[i]].tag==tag:
                del self.stack[i:];break
    def handle_data(self,data):
        if self.stack and not self.truncated:
            self.nodes[self.stack[-1]].text_parts.append(data);self.nodes[self.stack[-1]].content.append(data)
    def ancestors(self,n):
        while n.parent is not None:
            n=self.nodes[n.parent];yield n
    def descendants(self,n):
        pending=list(reversed(n.children))
        while pending:
            d=self.nodes[pending.pop()];yield d;pending.extend(reversed(d.children))
    def text(self,n,include_inert=False):
        # Source-order text candidate, never an accessible-name computation.
        def gather(x):
            if not include_inert and x.tag in ("script","style","template","noscript"):return
            for item in x.content:
                if isinstance(item,str):yield item
                else:yield from gather(self.nodes[item])
        return " ".join(" ".join(gather(n)).split())[:1000]
    def raw_text(self,n):return "".join(n.text_parts)
    def in_inert(self,n):return n.tag in INERT_TREE or any(x.tag in INERT_TREE for x in self.ancestors(n))
    def hidden_markup(self,n):
        for x in [n,*self.ancestors(n)]:
            a=x.attrs
            if "hidden" in a or "inert" in a or x.tag in INERT_TREE or (x.tag=="input" and a.get("type","").lower()=="hidden"):return True
            # Explicit inline declarations only, never infer computed visibility.
            if re.search(r"(?:^|;)\s*(?:display\s*:\s*none|visibility\s*:\s*hidden)\b",a.get("style",""),re.I):return True
        return False

def sha(text):return hashlib.sha256(text.encode("utf8")).hexdigest()
def subject(n):return "dom:"+str(n.index)
def _role(n):return n.attrs.get("role","").split()[0].lower() if n.attrs.get("role","").split() else ""
def _is_control(n):
    return (n.tag in CONTROL_TAGS and not(n.tag=="input" and n.attrs.get("type","").lower()=="hidden")) or (n.tag=="a" and "href" in n.attrs) or _role(n) in CONTROL_ROLES
def _ev(n,source_sha,kind,**extra):
    return {"source_sha256":source_sha,"source_kind":kind,"selector":n.path,"tag":n.tag,"line":n.line,"column":n.col,**extra}

def _name_candidate(doc,n,ids,labels):
    a=n.attrs
    if a.get("aria-labelledby","").strip():
        targets=a["aria-labelledby"].split()
        if all(len(ids.get(i,[]))==1 for i in targets):
            text=" ".join(doc.text(ids[i][0]) for i in targets).strip()
            if text:return text,"aria-labelledby",True
        # Broken association is handled separately. Do not fabricate a name.
    if a.get("aria-label","").strip():return a["aria-label"].strip(),"aria-label",True
    if n.tag in LABELABLE and a.get("id"):
        text=" ".join(doc.text(k) for k in labels.get(a["id"],[])).strip()
        if text:return text,"label_for",True
    if n.tag in LABELABLE:
        anc=next((x for x in doc.ancestors(n) if x.tag=="label" and not x.attrs.get("for")),None)
        if anc and doc.text(anc):return doc.text(anc),"wrapping_label",True
    itype=a.get("type","text").lower()
    if n.tag=="input" and itype in ("button","submit","reset"):
        return a.get("value") or ("Submit" if itype=="submit" else "Reset" if itype=="reset" else ""),"native_value",True
    if n.tag=="input" and itype=="image":return a.get("alt",""),"image_alt",True
    if n.tag in {"button","a"} or _role(n) in CONTROL_ROLES-{"textbox","searchbox","combobox","slider","spinbutton","listbox"}:
        text=doc.text(n)
        # An explicit image alternative can name an image-only action.
        alts=[x.attrs.get("alt","") for x in doc.descendants(n) if x.tag=="img"]
        if text.strip() or any(x.strip() for x in alts):return " ".join([text,*alts]).strip(),"contents_or_image_alt",True
        # SVG/use/custom icon rendering or CSS-generated content may carry a name.
        if any(x.tag in {"svg","use"} or "-" in x.tag for x in doc.descendants(n)):
            if a.get("title","").strip():return a["title"].strip(),"title_candidate",True
            return "","complex_icon_content",False
    if a.get("title","").strip():return a["title"].strip(),"title_candidate",True
    return "","none",True

def extract_html(html,*,source_kind="SOURCE_HTML",measurements=None,max_nodes=MAX_NODES):
    if source_kind not in ("SOURCE_HTML","RENDERED_DOM"):
        raise ValueError("Unsupported source kind")
    if measurements is not None and source_kind!="RENDERED_DOM":raise ValueError("Measurements require rendered DOM")
    if type(max_nodes) is not int or not 1<=max_nodes<=MAX_NODES:raise ValueError("Invalid node limit")
    doc=Document(html,max_nodes);h=sha(html)
    if doc.truncated:raise ValueError("HTML node budget exceeded; refusing partial identity checks")
    nodes=[n for n in doc.nodes if not doc.in_inert(n)]
    ids=defaultdict(list);labels=defaultdict(list)
    for n in nodes:
        if n.attrs.get("id"):ids[n.attrs["id"]].append(n)
        if n.tag=="label" and n.attrs.get("for"):labels[n.attrs["for"]].append(n)
    facts=[];probes=[];contexts=[];diagnostics=[];controls=[];forms=[];table_rows=[];overlays=[];scripts=[];contracts=[];regions=[]
    def fact(n,p,v,why):
        facts.append({"fact":[subject(n),p,v],"evidence":_ev(n,h,source_kind,reason=why)})
    def probe(n,prop,val,why,**details):
        probes.append({"id":f"{subject(n)}:{prop}","subject":subject(n),"property":prop,"status":"observed","observed":val,
                       "evidence":_ev(n,h,source_kind,reason=why,**details)})
    def context(n,kind,refs,**details):
        contexts.append({"subject":subject(n),"kind":kind,"selector":n.path,"facts":refs,**details})
    control_nodes=[n for n in nodes if _is_control(n)]
    for n in nodes:
        a=n.attrs
        if a.get("id"):
            fact(n,"markup","declared_id","non-inert element declares id")
            count=len(ids[a["id"]])
            probe(n,"id_integrity","unique_in_document" if count==1 else "duplicate_identifier","ID census",id=a["id"],count=count)
        refs={}
        for p in sorted(IDREF_SINGLE|IDREF_LIST):
            if p=="for" and n.tag not in ("label","output"):continue
            if p=="for" and n.tag=="output":targets=a.get(p,"").split()
            elif p not in a:continue
            elif p in IDREF_SINGLE:targets=[a[p].strip()] if a[p].strip() else []
            else:targets=a[p].split()
            if targets:refs[p]=targets
        if refs:
            fact(n,"markup","declared_id_reference","explicit ID-reference tokens")
            failed=[{"attribute":p,"target":i,"count":len(ids.get(i,[]))} for p,rr in refs.items() for i in rr if len(ids.get(i,[]))!=1]
            probe(n,"reference_integrity","targets_resolve_uniquely" if not failed else "missing_or_ambiguous_target","exact ID-reference resolution",references=refs,unresolved=failed)
        if n.tag=="label" and a.get("for") and len(ids.get(a["for"],[]))==1 and ids[a["for"]][0].tag not in LABELABLE:
            diagnostics.append({"kind":"label_target_not_native_labelable","severity":"review","evidence":_ev(n,h,source_kind,target=a["for"])})
        if not _is_control(n):continue
        name,origin,assessable=_name_candidate(doc,n,ids,labels)
        hidden=doc.hidden_markup(n);disabled=("disabled" in a or a.get("aria-disabled")=="true" or any(x.tag=="fieldset" and "disabled" in x.attrs for x in doc.ancestors(n)))
        # Name only source-visible candidates; CSS may later hide them; this is
        # source evidence, not rendered visibility or an accessibility verdict.
        if not hidden:
            fact(n,"control","interactive_element","native interactive tag or explicit role")
            if assessable:
                fact(n,"name_evidence","assessable_markup","native/name attributes or simple textual content")
                probe(n,"source_name","name_candidate_present" if name.strip() else "name_candidate_absent","explicit markup name candidate",name_origin=origin)
            else:
                diagnostics.append({"kind":"name_requires_rendered_accessibility_inspection","severity":"review","evidence":_ev(n,h,source_kind)})
        if name.strip() and not any(c.isalnum() for c in name):
            diagnostics.append({"kind":"symbol_only_name_candidate","severity":"review","evidence":_ev(n,h,source_kind,name_origin=origin)})
        role=_role(n)
        native=n.tag in CONTROL_TAGS or (n.tag=="a" and "href" in a)
        ctl={"subject":subject(n),"selector":n.path,"tag":n.tag,"role":role or None,"name_candidate":name,"name_origin":origin,
             "hidden_by_markup":hidden,"disabled_declared":disabled,"native_control":native,"native_required_declared":"required" in a,"required_declared":"required" in a or a.get("aria-required")=="true",
             "action_hints":sorted(set(m.lower() for m in ACTION_LEXICAL.findall(name))),
             "declared_markers":{k:a[k] for k in ("data-action","data-field","data-effect","data-context","data-review-target","data-record","data-review-record","data-select","data-project","data-row") if k in a},
             "declared_state":{k:a[k] for k in ("aria-selected","aria-checked","aria-pressed","aria-expanded","aria-current","aria-invalid","tabindex","checked","readonly") if k in a},
             "input_constraints":{k:a[k] for k in ("type","min","max","step","minlength","maxlength","pattern","multiple","autocomplete") if k in a},
             "region_subject":next((subject(p) for p in doc.ancestors(n) if p.tag in {"fieldset","section","nav","aside","main","article","dialog","form"} or _role(p) in {"region","group","navigation","dialog","alertdialog","form"}),None),
             "evidence":_ev(n,h,source_kind)}
        if measurements and n.path in measurements:ctl["render_measurement"]=measurements[n.path]
        controls.append(ctl)
        if a.get("aria-haspopup")=="menu" and not hidden:
            fact(n,"operation","open_menu","explicit menu trigger");fact(n,"surface","action_menu","explicit aria-haspopup=menu")
            context(n,"menu_trigger",[["operation","open_menu"],["surface","action_menu"]],controlled_ids=a.get("aria-controls","").split())
        if a.get("aria-haspopup")=="dialog" and not hidden:
            context(n,"dialog_trigger",[],controlled_ids=a.get("aria-controls","").split(),requires_runtime=True)
    form_owned=defaultdict(list)
    for x in control_nodes:
        explicit=x.attrs.get("form")
        owner=None
        if explicit:
            targets=ids.get(explicit,[])
            if len(targets)==1 and targets[0].tag=="form":owner=targets[0]
        elif "form" not in x.attrs:
            owner=next((p for p in doc.ancestors(x) if p.tag=="form"),None)
        if owner is not None:form_owned[owner.index].append(x)
    def enabled_conservative(x):
        return "disabled" not in x.attrs and x.attrs.get("aria-disabled")!="true" and not any(p.tag=="fieldset" and "disabled" in p.attrs for p in doc.ancestors(x))
    for n in nodes:
        if n.tag in {"fieldset","section","nav","aside","main","article","dialog","form"} or _role(n) in {"region","group","navigation","dialog","alertdialog","form"}:
            # Direct heading/legend or explicit label is contextual evidence,
            # not an inferred product goal. Don't borrow a nested panel heading.
            heading=next((doc.text(doc.nodes[i]) for i in n.children if doc.nodes[i].tag in {"legend","h1","h2","h3","h4","h5","h6"}), "")
            name=n.attrs.get("aria-label","") or heading
            labelled=n.attrs.get("aria-labelledby","").split()
            if labelled and all(len(ids.get(i,[]))==1 for i in labelled):
                name=" ".join(doc.text(ids[i][0]) for i in labelled).strip() or name
            regions.append({"subject":subject(n),"selector":n.path,"tag":n.tag,"role":_role(n) or None,"name_candidate":name,
                            "declared_markers":{k:n.attrs[k] for k in ("data-context","data-review-target") if k in n.attrs},
                            "parent_region":next((subject(p) for p in doc.ancestors(n) if p.tag in {"fieldset","section","nav","aside","main","article","dialog","form"} or _role(p) in {"region","group","navigation","dialog","alertdialog","form"}),None),
                            "hidden_by_markup":doc.hidden_markup(n),"evidence":_ev(n,h,source_kind)})
        if n.tag=="form":
            owned=form_owned[n.index]
            fields=[x for x in owned if x.tag in {"input","select","textarea"} and x.attrs.get("type","text").lower() not in {"button","submit","reset","image","hidden"} and not doc.hidden_markup(x) and enabled_conservative(x) and "readonly" not in x.attrs]
            submits=[x for x in owned if (x.tag=="button" and x.attrs.get("type","submit").lower()=="submit" or x.tag=="input" and x.attrs.get("type","").lower() in {"submit","image"}) and not doc.hidden_markup(x) and enabled_conservative(x)]
            refs=[]
            required=[subject(x) for x in fields if "required" in x.attrs or x.attrs.get("aria-required")=="true"]
            # A submit is not necessarily a commit (search/get forms exist).
            # Only explicit persistence-oriented action labels support a commit
            # hypothesis, requiring confirmation by model/user/task adapter.
            commit_hints=[subject(x) for x in submits if re.search(r"\b(save|create|apply|update|reserve|submit)\b",_name_candidate(doc,x,ids,labels)[0],re.I)]
            if fields:fact(n,"markup","editable_form","editable native fields exist");refs.append(["markup","editable_form"])
            if submits:fact(n,"markup","explicit_submit_control","form has a declared submit control");refs.append(["markup","explicit_submit_control"])
            forms.append({"subject":subject(n),"selector":n.path,"controls":[subject(x) for x in owned],"required_fields":required,"submit_controls":[subject(x) for x in submits],"commit_intent_candidates":commit_hints,
                          "hidden_by_markup":doc.hidden_markup(n),"method":n.attrs.get("method","get").lower(),"no_validate_declared":"novalidate" in n.attrs})
            context(n,"form",refs,commit_intent="NEEDS_CONTEXT" if commit_hints else "NOT_INFERRED",required_fields=required)
        if (n.tag=="tr" or _role(n)=="row") and n.attrs.get("aria-selected") in ("true","false") and not doc.hidden_markup(n) and any(p.tag=="table" or _role(p) in ("grid","table","treegrid") for p in doc.ancestors(n)):
            fact(n,"interaction","select_record","row explicitly declares aria-selected")
            fact(n,"surface","table_row","row is within a table or grid")
            table_rows.append({"subject":subject(n),"selector":n.path,"selected_declared":n.attrs["aria-selected"],"keyboard_target_declared":n.attrs.get("tabindex")=="0","declared_markers":{k:n.attrs[k] for k in ("data-record","data-review-record","data-row","id") if k in n.attrs}})
            context(n,"selectable_table_row",[["interaction","select_record"],["surface","table_row"]],selected_declared=n.attrs["aria-selected"])
        if n.tag=="dialog" or _role(n) in ("dialog","alertdialog"):
            overlays.append({"subject":subject(n),"selector":n.path,"native_dialog":n.tag=="dialog","modal_declared":n.attrs.get("aria-modal")=="true","open_declared":("open" in n.attrs) if n.tag=="dialog" else None,"hidden_by_markup":doc.hidden_markup(n)})
            context(n,"dialog",[],requires_runtime=True)
        if n.tag=="script":
            typ=n.attrs.get("type","").lower().split(";")[0].strip();body=doc.raw_text(n)
            if typ=="application/json":
                # Embedded structured contracts are authored declarations, not DOM.
                try:
                    object_=json.loads(body);model=object_.get("model",object_) if isinstance(object_,dict) else None
                    if isinstance(model,dict) and model.get("schema_version")==1 and {"operations","fields","contexts"}<=set(model):
                        validate_model(model)
                        obligations=derive(model)
                        contracts.append({"source":_ev(n,h,source_kind,script_sha256=sha(body)),"status":"DECLARED_MODEL_NOT_RENDERED",
                                          "operation_ids":list(model["operations"]),"field_ids":list(model["fields"]),
                                          "operation_specs":{k:{"effect":v.get("effect"),"availability":v.get("availability"),"target_context":v.get("target_context")} for k,v in model["operations"].items()},
                                          "field_specs":{k:{q:v.get(q) for q in ("kind","source","unit","semantic_role")} for k,v in model["fields"].items()},
                                          "field_schemas":{k:field_schema(v) for k,v in model["fields"].items()},
                                          "contexts":[{"id":k,"goal":v["goal"],"required_actions":v.get("actions",[]),"required_fields":v.get("fields",[]),"field_conditions":v.get("field_conditions",{}),"sweep_fields":v.get("sweep_fields",[]),"workload":v.get("workload"),"optional_actions":v.get("optional_actions",[]),"optional_fields":v.get("optional_fields",[]),"functional_capabilities":v.get("functional_capabilities",{}),"validate_values":v.get("validate_values",False)} for k,v in model["contexts"].items()],
                                          "obligations":[{"id":o.id,"principle":o.principle,"context":o.context,"subject":o.subject,"predicate":o.predicate,"expected":o.expected} for o in obligations]})
                except (ValueError,TypeError,KeyError,ModelError,RecursionError,AttributeError,OverflowError) as exc:
                    diagnostics.append({"kind":"embedded_json_or_contract_unrecognized","severity":"review","evidence":_ev(n,h,source_kind,error_type=type(exc).__name__)})
            elif typ in ("","text/javascript","application/javascript","module"):
                hints=Counter(x.lower() for x in SCRIPT_HINT.findall(body))
                scripts.append({"source":_ev(n,h,source_kind,script_sha256=sha(body)),"external":"src" in n.attrs,
                                "html_like_tokens":dict(hints),"classification":"LEXICAL_HINTS_NOT_DOM" if hints else "EXECUTABLE_SCRIPT_NOT_ANALYZED"})
    for i,k in doc.duplicate_attrs:
        diagnostics.append({"kind":"duplicate_attribute","severity":"review","evidence":_ev(doc.nodes[i],h,source_kind,attribute=k)})
    return {"schema":SCHEMA,"source_kind":source_kind,"source_sha256":h,
            "summary":{"nodes":len(nodes),"controls":len(controls),"regions":len(regions),"forms":len(forms),"selectable_rows":len(table_rows),"dialogs":len(overlays),
                       "script_blocks":len(scripts),"declared_models":len(contracts),"declared_model_contexts":sum(len(x["contexts"]) for x in contracts),
                       "script_html_like_tokens":sum(sum(s["html_like_tokens"].values()) for s in scripts),
                       "facts":len(facts),"observed_probes":len(probes),"review_diagnostics":len(diagnostics)},
            "controls":controls,"regions":regions,"contexts":contexts,"forms":forms,"selectable_rows":table_rows,"overlays":overlays,
            "scripts":scripts,"declared_models":contracts,"facts":facts,"probes":probes,"diagnostics":diagnostics,
            "boundary":"Markup and declared roles only; not browser accessibility, computed visual state, script effects, domain intent or workflow correctness."}
