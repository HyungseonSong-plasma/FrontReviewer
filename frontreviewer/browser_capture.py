"""Optional local browser capture for trusted HTML. No browser at import time.

The default capture disables authored JavaScript. Interactive probes require
explicit trust because a browser is not a general-purpose untrusted-code sandbox.
All network requests are blocked in the isolated context; no external services
or arbitrary business actions are tested.
"""
from __future__ import annotations
from pathlib import Path
from .html_extractor import extract_html,sha,MAX_BYTES

SCHEMA="frontreviewer.render-capture/0.1"
MEASURE_JS=r"""() => {
 const path=el=>{const p=[];for(let x=el;x&&x.nodeType===1;x=x.parentElement){
 let i=1;for(let a=x.previousElementSibling;a;a=a.previousElementSibling)if(a.localName===x.localName)i++;
 p.push(x.localName+':nth-of-type('+i+')');}return p.reverse().join('>')};
 const rect=r=>({x:r.x,y:r.y,width:r.width,height:r.height,left:r.left,right:r.right,top:r.top,bottom:r.bottom});
 const result={};
 for(const el of document.querySelectorAll('button,input,select,textarea,a[href],[role],tr,dialog,form')){
   const s=getComputedStyle(el),r=el.getBoundingClientRect(),a=[];
   for(let p=el.parentElement;p;p=p.parentElement){
     const ps=getComputedStyle(p);
     if(/hidden|clip|scroll|auto/.test(ps.overflowX+' '+ps.overflowY))a.push({selector:path(p),rect:rect(p.getBoundingClientRect()),overflowX:ps.overflowX,overflowY:ps.overflowY,clientWidth:p.clientWidth,scrollWidth:p.scrollWidth});
   }
   result[path(el)]={rect:rect(r),display:s.display,visibility:s.visibility,opacity:s.opacity,tabIndex:el.tabIndex,
     disabled:('disabled' in el)?el.disabled:null,ariaSelected:el.getAttribute('aria-selected'),clippingAncestors:a};
 }
 return {dom:document.documentElement.outerHTML,measurements:result,viewport:{width:innerWidth,height:innerHeight},
         activeElement:document.activeElement?path(document.activeElement):null};
}"""
POINTS_JS=r"""row => {
 const interactive='button,input,select,textarea,a[href],[contenteditable=true],[role=button],[role=checkbox],[role=radio],[role=link],[role=menuitem]';
 const points=[];
 for(const cell of row.querySelectorAll(':scope > td,:scope > th,:scope > [role=gridcell],:scope > [role=cell]')){
   const r=cell.getBoundingClientRect();
   let chosen=null;
   for(const rel of [.15,.5,.85]){
     const x=r.left+r.width*rel,y=r.top+r.height*.5;
     if(x<0||y<0||x>=innerWidth||y>=innerHeight)continue;
     const hit=document.elementFromPoint(x,y);
     if(hit&&cell.contains(hit)&&!hit.closest(interactive)){chosen={x,y};break;}
   }
   if(chosen)points.push(chosen);
 }
 return points;
}"""

def _unavailable(html,reason):
    return {"schema":SCHEMA,"status":"UNAVAILABLE","input_sha256":sha(html),"reason":reason,
            "runtime_facts":[],"runtime_probes":[],"boundary":"No rendered DOM or browser observation exists."}

def open_offline_page(browser,html,viewport,*,execute_scripts):
    """Fresh offline local browser context. Not a general-purpose sandbox."""
    context=browser.new_context(viewport={"width":viewport[0],"height":viewport[1]},
                                java_script_enabled=execute_scripts,offline=True,service_workers="block",accept_downloads=False)
    try:
        context.route("**/*",lambda route:route.abort())
        page=context.new_page()
        context.on("page",lambda p:p.close() if p!=page else None)
        page.set_default_timeout(2500)
        page.set_content(html,wait_until="domcontentloaded",timeout=10000)
        if page.url!="about:blank":raise RuntimeError("HTML initiated unexpected navigation")
        return context,page
    except Exception:
        context.close();raise

def capture_html(html,*,executable_path=None,viewport=(1280,800),execute_scripts=False,interactive=False,max_interactions=12,native_only=False):
    if not isinstance(html,str) or len(html.encode("utf8"))>MAX_BYTES:raise ValueError("HTML size limit")
    if native_only and not interactive:raise ValueError("Native-only probing requires interactive mode")
    if interactive and not execute_scripts:raise ValueError("Interactive probing requires explicitly trusted executable HTML")
    if any(type(v) is not int or not 240<=v<=4096 for v in viewport) or len(viewport)!=2:raise ValueError("Invalid viewport")
    if type(max_interactions) is not int or not 1<=max_interactions<=30:raise ValueError("Invalid interaction limit")
    if executable_path is not None and not Path(executable_path).is_file():return _unavailable(html,"Specified browser executable is missing")
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:return _unavailable(html,"Optional Playwright package not installed")
    try:
        with sync_playwright() as pw:
            kwargs={"headless":True,"timeout":15000}
            if executable_path is not None:kwargs["executable_path"]=str(executable_path)
            browser=pw.chromium.launch(**kwargs)
            try:
                def new_page():
                    return open_offline_page(browser,html,viewport,execute_scripts=execute_scripts)
                context,page=new_page()
                try:snapshot=page.evaluate(MEASURE_JS)
                finally:context.close()
                if len(snapshot["dom"].encode("utf8"))>MAX_BYTES:raise ValueError("Rendered DOM exceeds capture budget")
                dom_hash=sha(snapshot["dom"])
                result={"schema":SCHEMA,"status":"CAPTURED","input_sha256":sha(html),"dom_sha256":dom_hash,"dom":snapshot["dom"],
                        "measurements":snapshot["measurements"],"viewport":snapshot["viewport"],"active_element":snapshot["activeElement"],
                        "browser_version":browser.version,"capture_origin":"LOCAL_PLAYWRIGHT_CHROMIUM","execute_scripts":execute_scripts,"interactive":interactive,"runtime_facts":[],"runtime_probes":[],
                        "boundary":"Local Chromium capture with network blocked; externally sourced CSS/scripts may be absent. Sampling does not certify every interaction or full accessibility."}
                if not interactive:return result
                inventory=extract_html(snapshot["dom"],source_kind="RENDERED_DOM")
                probes=result["runtime_probes"];facts=result["runtime_facts"]
                budget=max_interactions
                if native_only:
                    from .native_validity import sample_native_trials
                    result["native_validity"]=sample_native_trials(inventory,new_page,budget=budget)
                    result["interaction_budget_remaining"]=budget-result["native_validity"]["used"]
                    return result
                def add_probe(subject,prop,status,evidence,observed=None):
                    p={"id":"runtime:"+subject+":"+prop,"subject":subject,"property":prop,"status":status,
                       "evidence":{"source_sha256":dom_hash,"source_kind":"EXECUTED_BROWSER","viewport":snapshot["viewport"],**evidence}}
                    if status=="observed":p["observed"]=observed
                    probes.append(p)
                # Row selection: do not click nested interactive controls, and
                # only sample rows with explicit aria-selected=false semantics.
                for row in inventory["selectable_rows"]:
                    if budget<=0:break
                    if row["selected_declared"]!="false":continue
                    selector=row["selector"];subject=row["subject"];budget-=1
                    c=None
                    try:
                        c,p=new_page()
                        target=p.locator(selector)
                        if target.count()!=1 or target.get_attribute("aria-selected")!="false":
                            add_probe(subject,"selection_target","unobserved",{"selector":selector,"reason":"row identity or initial state changed"});continue
                        points=target.evaluate(POINTS_JS)
                    except Exception:
                        add_probe(subject,"selection_target","unobserved",{"selector":selector,"reason":"row sampling failed"});continue
                    finally:
                        if c is not None:c.close()
                    outcomes=[];truncated=False
                    for point in points:
                        if budget<=0:truncated=True;break
                        budget-=1;c=None
                        try:
                            c,p=new_page();target=p.locator(selector)
                            if target.count()!=1 or target.get_attribute("aria-selected")!="false":raise RuntimeError("precondition")
                            available=target.evaluate(POINTS_JS)
                            if point not in available:raise RuntimeError("hit point changed")
                            p.mouse.click(point["x"],point["y"])
                            # Bounded settle time, not a guarantee of async completion.
                            try:p.wait_for_function("(selector)=>document.querySelector(selector)?.getAttribute('aria-selected')==='true'",arg=selector,timeout=1000)
                            except Exception:pass
                            outcomes.append({"point":point,"selected":target.get_attribute("aria-selected"),"observation_window_ms":1000})
                        except Exception:outcomes.append({"point":point,"selected":None,"reason":"probe unavailable"})
                        finally:
                            if c is not None:c.close()
                    ev={"selector":selector,"sampled_points":outcomes,"eligible_points":len(points),"sampling_scope":"one eligible point per visible noninteractive cell; unsampled cells not certified","budget_truncated":truncated}
                    if any(x["selected"]=="false" for x in outcomes):
                        add_probe(subject,"selection_target","observed",ev,"not_all_tested_noninteractive_cells_select")
                    elif len(points)>=2 and not truncated and len(outcomes)==len(points) and all(x["selected"]=="true" for x in outcomes):
                        add_probe(subject,"selection_target","observed",ev,"full_noninteractive_row")
                    else:add_probe(subject,"selection_target","unobserved",{**ev,"reason":"no decisive fully sampled case"})
                    # Only test an explicitly focusable row. Do not arbitrarily
                    # activate nested controls that might perform another action.
                    if row["keyboard_target_declared"]:
                        key_trials=[]
                        for key in ("Enter","Space"):
                            if budget<=0:break
                            budget-=1;c=None
                            try:
                                c,p=new_page();target=p.locator(selector)
                                if target.count()!=1 or target.get_attribute("aria-selected")!="false":raise RuntimeError("precondition")
                                target.focus()
                                if not target.evaluate("el=>document.activeElement===el"):raise RuntimeError("focus precondition")
                                p.keyboard.press(key)
                                try:p.wait_for_function("(selector)=>document.querySelector(selector)?.getAttribute('aria-selected')==='true'",arg=selector,timeout=1000)
                                except Exception:pass
                                key_trials.append({"key":key,"selected":target.get_attribute("aria-selected"),
                                                   "focus_on_row":target.evaluate("el=>document.activeElement===el")})
                            except Exception:key_trials.append({"key":key,"selected":None,"focus_on_row":None})
                            finally:
                                if c is not None:c.close()
                            if key_trials[-1]["selected"]=="true" and key_trials[-1]["focus_on_row"]:break
                        ev={"selector":selector,"key_trials":key_trials,"scope":"explicitly focusable row; tab order not certified"}
                        if any(x["selected"]=="true" and x["focus_on_row"] for x in key_trials):
                            add_probe(subject,"keyboard_selection","observed",ev,"native_or_equivalent")
                        else:add_probe(subject,"keyboard_selection","unobserved",{**ev,"reason":"other keyboard routes or logical focus targets not established"})
                # Focus restoration: only an explicitly declared dialog trigger
                # and a uniquely linked dialog. Never invoke arbitrary buttons
                # by text or commit a form.
                for ctx in inventory["contexts"]:
                    if budget<=0:break
                    if ctx["kind"]!="dialog_trigger" or len(ctx.get("controlled_ids",[]))!=1:continue
                    selector=ctx["selector"];subject=ctx["subject"];ident=ctx["controlled_ids"][0];budget-=1;c=None
                    try:
                        c,p=new_page();opener=p.locator(selector)
                        # Locator value escaped as JSON, not concatenated CSS.
                        target_selector=p.evaluate("(id)=>{const xs=[...document.querySelectorAll('[id]')].filter(x=>x.id===id);if(xs.length!==1)return null;const x=xs[0];return x.tagName==='DIALOG'||x.getAttribute('role')==='dialog'||x.getAttribute('role')==='alertdialog'?'[id='+CSS.escape(id)+']':null}",ident)
                        if not target_selector or opener.count()!=1:raise RuntimeError("ambiguous dialog linkage")
                        dialog=p.locator(target_selector)
                        if dialog.count()!=1 or dialog.is_visible() or not opener.is_visible():raise RuntimeError("opening precondition")
                        opener.click();dialog.wait_for(state="visible",timeout=1500)
                        p.keyboard.press("Escape")
                        dialog.wait_for(state="hidden",timeout=1500)
                        live=opener.count()==1 and opener.is_visible() and opener.is_enabled()
                        if not live:raise RuntimeError("No live origin remains; logical fallback requires task context")
                        observed=p.evaluate("(selector)=>document.activeElement===document.querySelector(selector)",selector)
                        facts.extend([{"fact":[subject,"operation","dismiss_overlay"],"evidence":{"source_sha256":dom_hash,"source_kind":"EXECUTED_BROWSER","selector":selector,"linked_dialog":ident}},
                                      {"fact":[subject,"focus_origin","known_live_trigger"],"evidence":{"source_sha256":dom_hash,"source_kind":"EXECUTED_BROWSER","selector":selector,"linked_dialog":ident}}])
                        add_probe(subject,"focus_restoration","observed",{"selector":selector,"linked_dialog":ident,"opened_then_closed":True,"opener_focus_restored":observed},
                                  "restore_live_trigger_or_logical_fallback" if observed else "opener_focus_not_restored_fallback_unverified")
                        # Fallback can be legitimate. If opener is no longer live
                        # or focus is intentionally transferred, abstain rather than
                        # assert mismatch on restoration semantics.
                        if not observed:
                            p0=probes[-1];p0["status"]="unobserved";p0.pop("observed",None);p0["evidence"]["reason"]="logical focus fallback not established"
                    except Exception:
                        add_probe(subject,"focus_restoration","unobserved",{"selector":selector,"reason":"open/close prerequisite not established"})
                    finally:
                        if c is not None:c.close()
                # Use any remaining interaction budget for independent
                # native validity trials. No business commit is ever clicked.
                from .native_validity import sample_native_trials
                native=sample_native_trials(inventory,new_page,budget=budget)
                result["native_validity"]=native
                budget-=native["used"]
                result["interaction_budget_remaining"]=budget
                return result
            finally:browser.close()
    except Exception as e:
        # Do not fabricate measurements or leak document content via error text.
        return _unavailable(html,"Browser launch or capture failed: "+type(e).__name__)
