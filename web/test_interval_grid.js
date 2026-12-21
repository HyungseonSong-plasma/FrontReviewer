const assert=require("node:assert/strict");
const {intervalGrid,adjustInterval}=require("./interval_grid");
let b=[1,40,.01],d={start:12,end:13.05};
assert.deepEqual(adjustInterval(b,d,"start",13.05),{start:13.04,end:13.05});
assert.deepEqual(adjustInterval(b,d,"end",12),{start:12,end:12.01});
assert.deepEqual(adjustInterval(b,d,"start",-10),{start:1,end:13.05});
assert.deepEqual(adjustInterval([.1,2,.25],{start:.35,end:1.1},"start",.84),{start:.85,end:1.1});
assert.equal(adjustInterval(b,d,"end",""),null);
assert.equal(intervalGrid([1,1.001,.01]),null);
assert.equal(intervalGrid([1,40,0]),null);
for(let i=0;i<1000;i++){
 const x=adjustInterval(b,d,i%2?"start":"end",(i*71%4000)/100);
 assert(x.start<x.end&&intervalGrid(b).onGrid(x.start)&&intervalGrid(b).onGrid(x.end));d=x
}
console.log("PASS grid constraints and 1000 deterministic transitions");
