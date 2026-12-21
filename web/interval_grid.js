/* Grid-based dual-endpoint edits: all arithmetic is on integer ticks.
 * Bounds and step are presentation constraints, not solver capabilities.
 */
function decimalPlaces(n){
 const [mantissa,exponent="0"]=String(n).toLowerCase().split("e");
 return Math.max(0,(mantissa.split(".")[1]||"").length-Number(exponent))
}
function intervalGrid(bounds){
 const [lo,hi,step]=bounds.map(Number);
 if(![lo,hi,step].every(Number.isFinite)||!(lo<hi&&step>0))return null;
 const precision=Math.max(...[lo,hi,step].map(decimalPlaces));
 if(precision>15)return null;
 const scale=10**precision,scaled=[lo,hi,step].map(n=>Math.round(n*scale));
 if(!scaled.every(Number.isSafeInteger))return null;
 const [a,b,s]=scaled,span=b-a;
 if(s<=0||!Number.isSafeInteger(span))return null;
 const maxTick=Math.floor(span/s);
 if(maxTick<1)return null;
 const tick=v=>{if(v===null||v===""||typeof v==="boolean"||!Number.isFinite(Number(v)))return null;
  return Math.min(maxTick,Math.max(0,Math.round((Math.min(hi,Math.max(lo,Number(v)))*scale-a)/s)))};
 const value=t=>Number(((a+t*s)/scale).toFixed(precision));
 const onGrid=v=>tick(v)!==null&&Number(v)===value(tick(v));
 return {maxTick,tick,value,onGrid}
}
function adjustInterval(bounds,current,part,input){
 const g=intervalGrid(bounds);
 if(!g||!["start","end"].includes(part))return null;
 let a=g.tick(current.start),b=g.tick(current.end),t=g.tick(input);
 if(a===null||b===null||t===null||a>=b)return null;
 if(part==="start")a=Math.min(t,b-1);else b=Math.max(t,a+1);
 return {start:g.value(a),end:g.value(b)}
}
if(typeof module!=="undefined")module.exports={intervalGrid,adjustInterval};
