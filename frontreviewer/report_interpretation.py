"""Conservative English report-contract parser and authored semantic grammar.

No training, source-specific adapters, or claims of semantic understanding.
Separate actual/expected sections are mandatory. Rules emit provisional,
source-bound interpretations or abstain. They do not admit principles.
"""
from dataclasses import dataclass
import hashlib
import json
import re

SCHEMA="frontreviewer.report-interpretation/0.1"
HEADINGS={
    "expected":{"expected","expected behavior","expected behaviour","expected result","expected results","expected outcome","what i expected to happen","what should happen"},
    "actual":{"actual","actual behavior","actual behaviour","actual result","actual results","actual outcome","current behavior","current behaviour","current result","what happened","what happens","what went wrong"},
    "description":{"description","describe the bug","bug description","issue summary","the bug","summary","problem"},
    "steps":{"steps to reproduce","steps to reproduce the bug","reproduction steps","to reproduce","reproduction","reproducing","repro steps","reproduce"},
}
ROLE={v:k for k,vals in HEADINGS.items() for v in vals}
HEADING=re.compile(r"^\s*(?:#{1,6}\s+(.+?)\s*#*|\*\*(.+?)\*\*\s*(.*)|(?:([A-Za-z][A-Za-z ]{1,55})\s*:\s*(.*)))\s*$")
FENCE=re.compile(r"^\s*(?:```|~~~)")
HTML_COMMENT=re.compile(r"<!--.*?(?:-->|\Z)",re.S)
LINK=re.compile(r"!?(?:\[[^\]\n]*\]\([^\)\n]*\))|https?://\S+|<[^>\n]+>")
PLACEHOLDER=re.compile(r"^(?:_?no response_?|none|n/a|not applicable|\(optional\)|\s*)$",re.I)

def clean(text):
    return " ".join(LINK.sub(" ",text).casefold().replace("’","'").replace("‘","'").split())

def _role_heading(line):
    m=HEADING.match(line)
    if not m:return None,None,False
    if m[1] is not None: name,inline=m[1],""
    elif m[2] is not None:name,inline=m[2],m[3]
    else:name,inline=m[4],m[5]
    name=" ".join(name.strip(" *:#?").casefold().split())
    # Ordinary colon-prefixed sentences are not boundaries; unknown explicit
    # Markdown headings end the current section.
    return ROLE.get(name),inline or "",bool(ROLE.get(name) or m[1] is not None or (m[2] and not (m[3] or "").strip()))

def parse_sections(body):
    if not isinstance(body,str) or len(body)>250000:
        return {}, "UNSUPPORTED_BODY"
    text=HTML_COMMENT.sub("",body)
    sections={}; current=None; fenced=False
    for line in text.splitlines():
        if FENCE.match(line):
            fenced=not fenced;continue
        if fenced:continue
        role,inline,boundary=_role_heading(line)
        if boundary:
            current=role
            if current:
                # Repeated conflicting section roles are not silently merged.
                sections.setdefault(current,[]).append([])
                if inline:sections[current][-1].append(inline)
            continue
        if current:sections[current][-1].append(line)
    if any(len(v)>1 for k,v in sections.items() if k in ("actual","expected")):
        return {}, "AMBIGUOUS_REPEATED_SECTION"
    out={k:clean("\n".join(" ".join(part) for part in v)) for k,v in sections.items()}
    out={k:v for k,v in out.items() if not PLACEHOLDER.fullmatch(v)}
    if "actual" not in out and "description" in out:
        out["actual"]=out["description"];out["actual_role"]="description"
    elif "actual" in out:out["actual_role"]="explicit_actual"
    if "actual" not in out or "expected" not in out:
        return out,"MISSING_SEPARATE_ACTUAL_EXPECTED"
    if out["actual"]==out["expected"]:
        return out,"IDENTICAL_ACTUAL_EXPECTED"
    return out,"PARSED"

@dataclass(frozen=True)
class Pattern:
    id:str
    context:tuple[str,...]
    actual:tuple[str,...]
    expected:tuple[str,...]
    conditions:tuple[tuple[str,str],...]
    observed:tuple[str,str]
    desired:tuple[str,str]
    rationale:str
    reject_expected:tuple[str,...]=()

# Context terms establish applicability; separate contrasts establish the
# reported actual and requested behavior. Patterns cover semantic interaction
# types and are not fitted to a report's title, repository, or issue number.
WAIT=r"\b(?:hangs?|hung|stuck|never (?:ends?|finishes?|returns?|resolves?|closes?)|does not (?:finish|close|resolve)|doesn't (?:finish|close|resolve)|indefinitely|forever)\b"
DIRTY=r"\b(?:unsaved|uncommitted|modified (?:file|document)|pending changes|dirty)\b"
EXIT=r"\b(?:close|closing|quit|exit|leave|navigate|navigation|back|switch(?:ing)? (?:tabs?|pages?))\b"
LOSS=r"\b(?:lost|lose|loses|discarded|discards|data loss|disappear(?:s|ed)?)\b"
NOCONFIRM=r"\b(?:without (?:a |any )?(?:warning|confirmation|prompt|asking|notification)|no (?:warning|confirmation|prompt)|does not (?:ask|warn|prompt|show)|doesn't (?:ask|warn|prompt|show)|never (?:asks|warns|prompts))\b"
GUARD=r"\b(?:confirm(?:ation)?|prompt|warn(?:ing)?|ask|preserve|retain|restore|keep|recover|save)\b"
NEG_FOCUS=r"\b(?:cannot|can't|unable to|not possible to|does not|doesn't|never|not)\s+(?:be )?(?:\w+\s+){0,3}(?:focus(?:ed|able)?|reach(?:ed)?|tab(?:bed)?)\b"
FOCUS_OK=r"\b(?:focus(?:able|ed)?|tab(?:bing)?|reachable|reach(?:ed)?)\b"
CLIPPED=r"\b(?:cut off|clipped|cropped|truncated|hidden|off[- ]screen|not (?:fully )?visible|overlap(?:s|ping)?)\b"
REACHABLE=r"\b(?:fully (?:visible|accessible|reachable)|not (?:be )?(?:cut off|clipped|cropped|hidden|overlap(?:ping)?)|wrap|scroll|fit|visible|reachable)\b"
PATTERNS=(
    Pattern("edit.exit_guard",(DIRTY,EXIT),(LOSS,NOCONFIRM),(GUARD,),
      (("operation","leave_editor"),("draft_state","unsaved"),("navigation_effect","may_lose_draft")),
      ("exit_guard","silent_loss"),("exit_guard","preserve_or_confirm"),
      "Leaving a dirty editor must preserve data or obtain informed consent on supported routes.",
      (r"\b(?:no|without) (?:warning|confirmation|prompt)\b",)),
    Pattern("edit.save_pending",(r"\bsav(?:e|es|ed|ing)\b",EXIT,r"\b(?:running|pending|in progress|waiting|already saving)\b"),
      (WAIT,),(r"\b(?:close|finish|complete|resolve|return|recover)\w*\b",),
      (("operation","save_on_exit"),("save_result","pending")),
      ("save_completion","unresolved"),("save_completion","terminal_or_recoverable"),
      "A pending persistence operation needs a terminal result or a recoverable draft-preserving state.",
      (WAIT,)),
    Pattern("table.row_hit",(r"\b(?:table|grid)\b",r"\brow(?:s)?\b"),
      (r"\b(?:empty|blank|whitespace|white space|between|noninteractive)\b",r"\b(?:not|nothing|only|doesn't|cannot|can't)\b",r"\b(?:select\w*|click\w*|highlight\w*)\b"),
      (r"\b(?:whole|entire|full|anywhere|all|empty|blank)\b",r"\brow(?:s)?\b",r"\b(?:select\w*|click\w*|highlight\w*)\b"),
      (("interaction","select_record"),("surface","table_row")),
      ("selection_target","content_only"),("selection_target","full_noninteractive_row"),
      "Selection belongs to the record across its non-interactive row, not only the populated content.",
      (r"\b(?:only (?:the )?(?:label|text)|not (?:select|click))\b",)),
    Pattern("access.keyboard_reach",(r"\b(?:keyboard|tab key|tabbing)\b",r"\b(?:button|link|input|menu item|scroll (?:area|region)|control)\b"),
      (NEG_FOCUS,),(FOCUS_OK,),
      (("operation","navigate_control"),("surface","interactive_control"),("input_modalities","keyboard_supported")),
      ("keyboard_reachability","unreachable"),("keyboard_reachability","reachable"),
      "An interactive control exposed to keyboard navigation must be reachable without pointer input.",
      (NEG_FOCUS,)),
    Pattern("layout.control_reach",(r"\b(?:viewport|mobile|small screen|narrow|zoom|resize|window width|screen width)\b",r"\b(?:button|control|input|menu|pagination|action)\w*\b"),
      (CLIPPED,),(REACHABLE,),
      (("operation","access_control"),("viewport","constrained"),("surface","responsive_control")),
      ("control_reachability","clipped_or_hidden"),("control_reachability","fully_reachable"),
      "Essential controls must remain reachable under supported viewport or zoom constraints.",
      (r"\b(?:should|must) (?:be )?(?:hidden|clipped|cropped)\b",)),
    Pattern("edit.cancel_exit",(DIRTY,EXIT,r"\bcancel\b"),
      (r"\b(?:already closed|closes before|closed before|window closes|editor closes|app closes)\b",),
      (r"\b(?:stay(?:s)? open|remain(?:s)? open|not close|keeps? (?:the )?(?:editor|window) open)\b",),
      (("operation","confirm_exit"),("draft_state","unsaved"),("dismiss","cancel_exit_available")),
      ("cancel_exit_effect","editor_already_closed"),("cancel_exit_effect","preserve_open_editor_and_draft"),
      "A cancelable exit must be held until confirmation completes; cancel preserves the open draft."),
    Pattern("access.return_focus",(r"\b(?:dialog|modal|popover|menu)\b",r"\b(?:clos(?:e|ed|ing)|dismiss(?:ed|al)?|escape)\b"),
      (r"\b(?:focus (?:is )?(?:lost|gone|reset)|loses? focus|focus (?:moves|jumps) to (?:the )?(?:body|top)|does not return focus|doesn't return focus)\b",),
      (r"\b(?:return|restore|move|set)\w* (?:the )?focus\b",r"\b(?:trigger|invoker|opener|original|previous|button)\b"),
      (("operation","dismiss_overlay"),("focus_origin","known_live_trigger")),
      ("focus_restoration","lost_or_wrong_target"),("focus_restoration","restore_live_trigger_or_logical_fallback"),
      "After closing a transient overlay, restore focus to its live trigger or a logical fallback.",
      (r"\b(?:not|never) (?:return|restore) focus\b",)),
    Pattern("forms.offscreen_error",(r"\b(?:form|field|input)\w*\b",r"\b(?:validat\w*|invalid|required)\b"),
      (r"\b(?:off[- ]screen|outside (?:the )?viewport|not visible|below the fold)\b",r"\berror\w*\b"),
      (r"\b(?:scroll|focus|summary|visible|show|navigate|feedback)\b",),
      (("operation","commit_configuration"),("validation","failed"),("error_location_context","offscreen")),
      ("error_discovery","offscreen_inline_only"),("error_discovery","summary_or_navigation_to_error"),
      "After a failed commit, help the user discover errors outside the visible region."),
)

def interpret_report(item,receipt,patterns=PATTERNS):
    """Get one proposal, or a reason for abstention; do not persist raw text."""
    ident=receipt["id"]
    def abstain(reason,**extra):
        return {"schema":SCHEMA,"source_id":ident,"status":"NEEDS_INTERPRETATION","reason":reason,**extra}
    if receipt.get("screening_flags") or receipt.get("duplicate_of"):
        return abstain("SCREENED_OUT")
    title,body=item.get("title"),item.get("body")
    if not isinstance(title,str) or not isinstance(body,str):return abstain("UNSUPPORTED_BODY")
    sha=hashlib.sha256(json.dumps([title,body],ensure_ascii=False,separators=(",",":")).encode()).hexdigest()
    if sha!=receipt.get("content_sha256"):raise ValueError("Report bytes do not match source receipt")
    sections,status=parse_sections(body)
    if status!="PARSED":return abstain(status,roles=sorted(k for k in sections if k!="actual_role"))
    actual,expected=sections["actual"],sections["expected"]
    context=" ".join((clean(title),actual,expected,sections.get("steps","")))
    def allmatch(expressions,value):return all(re.search(e,value) for e in expressions)
    matches=[p for p in patterns if allmatch(p.context,context) and allmatch(p.actual,actual) and
             allmatch(p.expected,expected) and not any(re.search(e,expected) for e in p.reject_expected)]
    if len(matches)!=1:
        return abstain("AMBIGUOUS_PATTERNS" if matches else "NO_EXPLICIT_CONTRAST_MATCH",patterns=[p.id for p in matches],actual_role=sections["actual_role"])
    p=matches[0]
    anchors={k:hashlib.sha256(sections[k].encode()).hexdigest() for k in ("actual","expected")}
    mapping={"source_id":ident,"content_sha256":sha,"summary":"Provisional contrast matching "+p.id.replace("."," / "),
             "conditions":p.conditions,"observed":p.observed,"expected":p.desired,"rationale":p.rationale,
             "interpretation_mode":"PROVISIONAL_GRAMMAR","pattern":p.id}
    return {"schema":SCHEMA,"source_id":ident,"status":"PROVISIONAL_MAPPING",
            "actual_role":sections["actual_role"],"section_hashes":anchors,"mapping":mapping,
            "semantic_validity":"NOT_EVALUATED"}
