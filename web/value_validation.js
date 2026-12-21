/* Same declarative field and collection value contract as the Python core. */
function finiteNumber(value){
 if(typeof value==="string"){value=value.trim();if(!/^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$/.test(value))return null;value=Number(value)}
 return typeof value==="number"&&Number.isFinite(value)?value:null
}
// Check the decimal spelling before Number() rounds away fractional digits.
function integerIssue(value,n){
 if(typeof value==="string"){
  const m=value.trim().match(/^[+-]?(\d*)(?:\.(\d*))?(?:[eE]([+-]?\d+))?$/);
  if(!m)return "integer";
  const digits=(m[1]+(m[2]||"")).replace(/^0+/,"");
  if(digits){
   const places=(m[2]||"").length-Number(m[3]||0);
   if(places>0&& (places>digits.length||/[1-9]/.test(digits.slice(-places))))return "integer";
  }
 }else if(!Number.isInteger(n))return "integer";
 return Number.isSafeInteger(n)?null:"integer_precision"
}
function jsonValueEqual(a,b){
 if(a===b)return true;
 if(a===null||b===null||typeof a!==typeof b||typeof a!=="object")return false;
 if(Array.isArray(a)||Array.isArray(b))return Array.isArray(a)&&Array.isArray(b)&&a.length===b.length&&a.every((x,i)=>jsonValueEqual(x,b[i]));
 const keys=Object.keys(a),other=Object.keys(b);return keys.length===other.length&&keys.every(k=>Object.hasOwn(b,k)&&jsonValueEqual(a[k],b[k]))
}
function validateValue(value,schema,path){
 const issue=code=>[{path,code}],kind=schema.kind;
 if(value==null||(typeof value==="string"&&!value.trim()))return schema.required!==false?issue("required"):[];
 if(kind==="number"){
  const n=finiteNumber(value);if(n===null)return issue("number");
  if(schema.integer){const problem=integerIssue(value,n);if(problem)return issue(problem)}
  if(Object.hasOwn(schema,"min")&&(n<schema.min||(schema.exclusive_min&&n===schema.min)))return issue("minimum");
  if(Object.hasOwn(schema,"max")&&(n>schema.max||(schema.exclusive_max&&n===schema.max)))return issue("maximum")
 }else if(kind==="text"&&typeof value!=="string")return issue("text");
 else if(kind==="boolean"&&typeof value!=="boolean")return issue("boolean");
 else if(kind==="choice"&&!schema.choices?.some(x=>jsonValueEqual(value,x)))return issue("choice");
 else if(kind==="collection"){
  if(!Array.isArray(value))return issue("collection");if(value.length<(schema.min_items??0))return issue("min_items");
  const problems=[],seen=[],keys=schema.unique_by??[];
  value.forEach((row,i)=>{
   const prefix=path+"."+i;if(row===null||typeof row!=="object"||Array.isArray(row)){problems.push({path:prefix,code:"record"});return}
   for(const [key,spec] of Object.entries(schema.items??{}))problems.push(...validateValue(row[key],spec,prefix+"."+key));
   if(keys.length){const id=keys.map(k=>typeof row[k]==="string"?row[k].trim():(row[k]??null));if(seen.some(x=>jsonValueEqual(x,id)))problems.push({path:prefix,code:"duplicate"});seen.push(id)}
  });return problems
 }return []
}
function collectionSum(rows,field){
 if(!Array.isArray(rows))return null;
 let sum=0;for(const r of rows){const x=finiteNumber(r?.[field]);if(x===null)return null;sum+=x}
 return Number.isFinite(sum)?sum:null
}
function collectionFeedback(rows,schema,{property,target,tolerance=1e-6},path){
 const memberIssues=validateValue(rows,schema,path);
 const total=collectionSum(rows,property);
 const sumIssues=total===null||Math.abs(total-target)>tolerance?[{path,code:"sum",expected:target,observed:total}]:[];
 return {valid:!memberIssues.length&&!sumIssues.length,total,memberIssues,sumIssues,issues:[...memberIssues,...sumIssues]}
}
function fieldActive(context,field,sample){const c=context.field_conditions?.[field];return !c||(Object.hasOwn(sample,c.field)&&jsonValueEqual(sample[c.field],c.equals))}
function fieldSchema(field){
 const schema={kind:field.kind,...field.validation};
 if(field.kind==="choice")schema.choices=field.choices;
 if(field.kind==="number"&&field.bounds){const [lo,hi]=field.bounds;if(!Object.hasOwn(schema,"min")||lo>schema.min){schema.min=lo;schema.exclusive_min=false}if(!Object.hasOwn(schema,"max")||hi<schema.max){schema.max=hi;schema.exclusive_max=false}}
 return schema
}
function validateContextValues(model,cid,sample,includeSums=true){
 if(!sample||typeof sample!=="object"||Array.isArray(sample))return [{path:"*",code:"sample"}];
 const ctx=model.contexts[cid],fields=model.fields,issues=[];let selected=null;
 if(ctx.sweep_mode==="exclusive_interval"){
  const sweep=sample.sweep;selected=sweep?.field;
  if(!ctx.sweep_fields.includes(selected)||!fieldActive(ctx,selected,sample)){issues.push({path:"sweep.field",code:"selection"});selected=null}
  else{
   const schema=fieldSchema(fields[selected]);issues.push(...validateValue(sweep.start,schema,"sweep.start"),...validateValue(sweep.end,schema,"sweep.end"),...validateValue(sweep.count,{kind:"number",min:2,integer:true},"sweep.count"));
   const a=finiteNumber(sweep.start),b=finiteNumber(sweep.end);if(a!==null&&b!==null&&a>=b)issues.push({path:"sweep",code:"interval_order"})
  }
 }
 const required=ctx.fields??[];
 for(const fid of [...required,...(ctx.optional_fields??[])]){
  const field=fields[fid];if(!Object.hasOwn(field,"validation")||fid===selected||!fieldActive(ctx,fid,sample))continue;
  const schema=fieldSchema(field);if(!required.includes(fid)&&!Object.hasOwn(field.validation,"required"))schema.required=false;
  issues.push(...validateValue(sample[fid],schema,fid))
 }
 if(includeSums)for(const inv of model.invariants??[]){
  if(inv.kind==="collection_sum"&&required.includes(inv.collection)){const total=collectionSum(sample[inv.collection],inv.property);if(total===null||Math.abs(total-inv.target)>(inv.tolerance??1e-6))issues.push({path:inv.collection,code:"sum",expected:inv.target,observed:total})}
 }
 return issues
}
if(typeof module!=="undefined")module.exports={jsonValueEqual,finiteNumber,validateValue,collectionSum,collectionFeedback,fieldActive,validateContextValues};
