/* Semantic action glyphs. Names are stable; visual shape is independently auditable.
 * Each icon is present as actual markup, rather than a data attribute alone.
 */
const actionGlyphs=Object.freeze({
 add:"+",remove:"−",next:"→",back:"‹",
 settings:'<path d="M10 2h4l.7 3a7 7 0 0 1 1.6.9l2.8-.9 2 3.5-2.2 2.1a7 7 0 0 1 0 1.8l2.2 2.1-2 3.5-2.8-.9a7 7 0 0 1-1.6.9l-.7 3h-4l-.7-3a7 7 0 0 1-1.6-.9l-2.8.9-2-3.5 2.2-2.1a7 7 0 0 1 0-1.8L2.9 8.5l2-3.5 2.8.9a7 7 0 0 1 1.6-.9z"/><circle cx="12" cy="11.5" r="3"/>',
 save:'<path d="M4 3h13l3 3v15H4zM8 3v7h8V3M8 21v-7h8v7"/>',
 search:'<circle cx="10" cy="10" r="6.5"/><path d="m15 15 6 6"/>',
 monitor:'<rect x="2" y="3" width="20" height="14" rx="2"/><path d="M12 17v4m-5 0h10"/>',
 cloud:'<path d="M6 19a5 5 0 0 1-1-10 7 7 0 0 1 13-1 5.5 5.5 0 0 1 0 11z"/>',
 cube:'<path d="m12 2 9 5v10l-9 5-9-5V7zM3 7l9 5 9-5M12 12v10"/>',
 flask:'<path d="M9 2h6m-5 0v8l-6 9q-1 3 2 3h12q3 0 2-3l-6-9V2M8 15h8"/>',
 waves:'<path d="M2 5c4-5 6 5 10 0s6 5 10 0M2 12c4-5 6 5 10 0s6 5 10 0M2 19c4-5 6 5 10 0s6 5 10 0"/>',
 download:'<path d="M12 2v13m-5-5 5 5 5-5M3 15v6h18v-6"/>',
 play:'<path d="m5 3 16 9-16 9z"/>',
 bars:'<rect x="3" y="13" width="4" height="8" rx="1"/><rect x="10" y="8" width="4" height="13" rx="1"/><rect x="17" y="3" width="4" height="18" rx="1"/>',
 puzzle:'<path d="M4 4h6a3 3 0 1 1 4 0h6v6a3 3 0 1 1 0 4v6h-6a3 3 0 1 0-4 0H4v-6a3 3 0 1 0 0-4z"/>',
 folder:'<path d="M2 6h8l2 2h10v13H2zM2 6V3h8l2 3h8v2"/>',
 expand:'<path d="M9 3H3v6m12-6h6v6M3 15v6h6m12-6v6h-6"/>'
});
function iconMarkup(name){
 if(!Object.hasOwn(actionGlyphs,name))throw new Error("Unknown semantic icon: "+name);
 const glyph=actionGlyphs[name];
 return glyph.startsWith("<")?'<svg class="action-icon" data-icon="'+name+'" aria-hidden="true" focusable="false" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'+glyph+'</svg>':'<span class="action-icon text-icon" data-icon="'+name+'" aria-hidden="true">'+glyph+'</span>'
}
function actionContent(label,icon){
 const safe=String(label??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
 if(!icon)return safe;
 const glyph=iconMarkup(icon.name);
 if(icon.position==="only")return glyph;
 if(icon.position==="leading")return glyph+" "+safe;
 if(icon.position==="trailing")return safe+" "+glyph;
 throw new Error("Unknown icon placement")
}
if(typeof module!=="undefined")module.exports={iconMarkup,actionContent};
