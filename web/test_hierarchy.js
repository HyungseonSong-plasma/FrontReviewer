const assert=require("node:assert/strict"),{deriveHierarchy,ambiguousLabels,layoutHierarchy,hierarchyPath}=require("./hierarchy");
const n=(id,label=id)=>({id,label}), a=n("catalog:a","a"), b=n("catalog:b","b"), c=n("catalog:c","c"), x=n("manual:x","x");
const children=r=>r.id===a.id?[b,c]:[];
const base=deriveHierarchy([a],children), mixed=deriveHierarchy([a,x],children);
assert.deepEqual(mixed.edges,base.edges);
assert.deepEqual(mixed.nodes.map(n=>n.id),[a.id,b.id,c.id,x.id]);
const opts={anchors:{[a.id]:{x:0,y:50},[b.id]:{x:177,y:20},[c.id]:{x:177,y:80}},anchorRelations:base.edges,top:20};
const original=layoutHierarchy(base,opts), extended=layoutHierarchy(mixed,opts);
for(const id of [a.id,b.id,c.id])assert.deepEqual(original.positions[id],extended.positions[id]);
assert(extended.positions[x.id].y>=Math.max(...Object.values(original.positions).map(p=>p.y+p.height)));
assert.deepEqual(ambiguousLabels(deriveHierarchy([a,n("manual:b","b")],children).nodes,r=>r.label),["b"]);
assert.deepEqual(ambiguousLabels(deriveHierarchy([n("manual:a","a")],children).nodes,r=>r.label),[]);
const diamond=deriveHierarchy([a,b],r=>r===a?[c]:r===b?[c]:[]);
assert.equal(diamond.nodes.length,3);assert.equal(diamond.edges.length,2);
assert.throws(()=>deriveHierarchy([a],r=>r===a?[b]:[a]),/Cyclic/);
assert.throws(()=>layoutHierarchy({nodes:[a],edges:[{from:a.id,to:b.id}]}),/Dangling/);
assert.throws(()=>layoutHierarchy({nodes:[a,b],edges:[{from:a.id,to:b.id},{from:b.id,to:a.id}]},{anchors:opts.anchors,anchorRelations:[{from:a.id,to:b.id},{from:b.id,to:a.id}]}),/Cyclic/);
const d=layoutHierarchy(diamond);
for(const e of diamond.edges)assert(hierarchyPath(d.positions[e.from],d.positions[e.to]).startsWith("M"));
function verifyBoxes(g,l){
 const p=g.nodes.map(n=>l.positions[n.id]);
 for(const box of p)assert(box.x>=0&&box.y>=0&&box.x+box.width<=l.width&&box.y+box.height<=l.height);
 for(let i=0;i<p.length;i++)for(let j=i+1;j<p.length;j++)assert(p[i].x+p[i].width<=p[j].x||p[j].x+p[j].width<=p[i].x||p[i].y+p[i].height<=p[j].y||p[j].y+p[j].height<=p[i].y);
}
verifyBoxes(mixed,extended);verifyBoxes(diamond,d);
let many=deriveHierarchy([a,...Array.from({length:40},(_,i)=>n("manual:"+i))],children);
verifyBoxes(many,layoutHierarchy(many,opts));
const partial=deriveHierarchy([b,x],children);assert.deepEqual(partial.edges,[]);verifyBoxes(partial,layoutHierarchy(partial,opts));
console.log("PASS hierarchy expansion, anchored mixed-root layout, provenance collision, shared child, cycle and box bounds");
