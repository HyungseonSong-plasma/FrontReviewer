/* Framework-independent helpers for provenance-bound data and multi-selection. */
function scopedRecordKey(...parts){
    if(!parts.length||parts.some(p=>typeof p!=="string"||!p.length))throw new TypeError("Scope parts must be nonempty strings");
    return JSON.stringify(parts);
}
function inheritedFieldSet(source,record,fields,manual={}){
    if(!["catalog","manual"].includes(source))throw new TypeError("Unknown source");
    const values={};
    for(const key of fields){
        const chosen=source==="catalog"?record:manual;
        values[key]={value:chosen?.[key]??"",readonly:source==="catalog"};
    }
    return values;
}
// Input affordances are not an authorization boundary. Check current
// identity, visible membership, and origin-specific editable properties.
function canWriteScopedField(activeId, requestId, visibleIds, allowedFields, field){
    return typeof activeId==="string" && activeId===requestId &&
        visibleIds.includes(requestId) && allowedFields.includes(field);
}
function reconcileSelection(ids,visibleIds){
    const visible=new Set(visibleIds);
    return new Set([...ids].filter(id=>visible.has(id)));
}
function toggleSelection(ids,visibleIds,id,checked){
    const next=reconcileSelection(ids,visibleIds);
    if(!visibleIds.includes(id))return next;
    if(checked)next.add(id);else next.delete(id);
    return next;
}
function batchTargets(ids,visibleRecords,canChange){
    const selected=visibleRecords.filter(r=>ids.has(r.id));
    const blocked=selected.filter(r=>!canChange(r));
    return {selected,blocked,allowed:selected.length>0&&blocked.length===0};
}
if(typeof module!=="undefined")module.exports={scopedRecordKey,inheritedFieldSet,canWriteScopedField,reconcileSelection,toggleSelection,batchTargets};
