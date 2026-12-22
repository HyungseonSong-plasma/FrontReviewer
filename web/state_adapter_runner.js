/* Generic trusted local test adapter: no product-specific code, no expected outcomes.
   Node VM is NOT a security sandbox. The caller explicitly trusts the app. */
'use strict';
const fs = require('fs'), vm = require('vm');
const packet = JSON.parse(fs.readFileSync(0,'utf8'));
const ctx = vm.createContext({});
const run = code => vm.runInContext(code,ctx,{timeout:2000});
const request = packet.request;
for (const code of packet.scripts) run(code);
const name = x => {
  if (typeof x !== 'string' || !/^[A-Za-z_$][A-Za-z0-9_$]{0,79}$/.test(x) ||
      ['__proto__','prototype','constructor','eval','Function','globalThis','process','require'].includes(x)) throw Error('invalid identifier');
  return x;
};
const path = xs => xs.map(name).join('.');
const arg = a => Object.hasOwn(a,'literal') ? JSON.stringify(a.literal) : name(a.global);
const factoryExpr = path(request.factory.path)+'('+request.factory.args.map(arg).join(',')+')';
run('globalThis.__frBoundApp = '+factoryExpr);
run('if (__frBoundApp && typeof __frBoundApp.then === "function") throw Error("async factory unsupported")');
const projection = request.projection;
const ownPath = (x,keys) => {
  for (const k of keys) {
    name(k);
    if (x===null || typeof x!=='object' || !Object.hasOwn(x,k)) throw Error('unobserved path');
    x=x[k];
  }
  return x;
};
const getOptional = (v,keys) => {
  try {return ownPath(v,keys);} catch {return undefined;}
};
function capture() {
  const serialized = run('JSON.stringify(__frBoundApp['+JSON.stringify(name(request.reader))+']())');
  if (typeof serialized !== 'string') throw Error('reader did not return JSON');
  const v = JSON.parse(serialized);
  const rows=ownPath(v,projection.records.path);
  if (!Array.isArray(rows)) throw Error('record read path not array');
  const records=Object.create(null), permissions=Object.create(null);
  for (const row of rows) {
    const key=ownPath(row,projection.records.key);
    if (typeof key!=='string'||!key||Object.hasOwn(records,key)) throw Error('ambiguous record identity');
    records[key]=row;
    if (projection.permissions) {
      const p=Object.create(null);
      for(const [k,keys] of Object.entries(projection.permissions))p[k]=ownPath(row,keys);
      if(typeof p.origin!=='string'||typeof p.edit!=='boolean'||typeof p.delete!=='boolean')throw Error('permission observation missing');
      permissions[key]=p;
    }
  }
  const selected=ownPath(v,projection.selected),draft=ownPath(v,projection.draft);
  if(typeof selected!=='string'||!Object.hasOwn(records,selected)||!draft||typeof draft!=='object'||Array.isArray(draft))throw Error('invalid state projection');
  const result={selected,records,draft};
  if(projection.permissions)result.permissions=permissions;
  for(const k of ['edit_available','navigation_confirmation']) {
    if(projection[k]) {
      const val=getOptional(v,projection[k]);
      if(typeof val==='boolean')result[k]=val;
    }
  }
  if(projection.independent_edit_precondition) {
    const d=projection.independent_edit_precondition;
    const value=d.declared===true?true:getOptional(v,d.path);
    if(typeof value==='boolean')result.independent_edit_precondition=value;
  }
  return result;
}
const trace=[capture()];
for(const step of packet.steps) {
  if(!Object.hasOwn(request.actions,step.op))throw Error('unbound step');
  const action=request.actions[step.op];
  const args=action.args.map(a=>Object.hasOwn(a,'literal')?a.literal:step[a.step]);
  // Arguments are serialized, never interpolated as executable code.
  run('(()=>{const r=__frBoundApp['+JSON.stringify(name(action.method))+'](...'+JSON.stringify(args)+');if(r&&typeof r.then==="function")throw Error("async action unsupported")})()');
  trace.push(capture());
}
process.stdout.write(JSON.stringify(trace));
