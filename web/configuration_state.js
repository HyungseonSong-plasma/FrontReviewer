/* Scoped drafts are isolated from committed records and from other entities. */
function createScopedDraftStore(){
 const drafts=new Map();
 return {has:key=>drafts.has(key),get:key=>drafts.has(key)?structuredClone(drafts.get(key)):null,
  set:(key,value)=>drafts.set(key,structuredClone(value)),delete:key=>drafts.delete(key)}
}
function decisionValue(value,{active=true,interval=null}={}){
 if(active===false)return {kind:"inactive"};
 if(interval)return {kind:"interval",start:interval.start,end:interval.end,count:interval.count};
 if(value==null||value==="")return {kind:"unknown"};
 return {kind:"scalar",value}
}
function formatDecisionValue(v,unit=""){
 const suffix=unit?" "+unit:"";
 if(v.kind==="inactive")return "Inactive";
 if(v.kind==="unknown")return "—";
 return (v.kind==="interval"?v.start+"–"+v.end:v.value)+suffix
}
// Retain useful filters; reveal a newly selected record that would be hidden.
function matchesTextFilter(label,filter){return String(label).toLowerCase().includes(String(filter).toLowerCase())}
function filterForSelection(label,filter){return matchesTextFilter(label,filter)?filter:""}
// These keys are data, even when equal to properties of Object.prototype.
function createRecordIndex(entries){const index=Object.create(null);for(const [key,value] of entries)index[key]=value;return index}
function replacementSelection(records,filter,label=x=>x){
 const item=records.find(x=>matchesTextFilter(label(x),filter))??records[0]??null;
 return {item,filter:item===null?"":filterForSelection(label(item),filter)}
}
function issuesByPath(issues){const map=new Map();for(const issue of issues){if(!map.has(issue.path))map.set(issue.path,issue)}return map}
if(typeof module!=="undefined")module.exports={createScopedDraftStore,decisionValue,formatDecisionValue,matchesTextFilter,filterForSelection,createRecordIndex,replacementSelection,issuesByPath};
