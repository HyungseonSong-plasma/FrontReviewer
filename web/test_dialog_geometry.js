const assert=require("node:assert/strict");
const {fitRect,resizeRect}=require("./dialog_geometry");
const start={left:200,top:150,width:400,height:300},size=[1200,800];
const expected={
  n:{left:200,top:130,width:400,height:320},
  ne:{left:200,top:130,width:420,height:320},
  e:{left:200,top:150,width:420,height:300},
  se:{left:200,top:150,width:420,height:320},
  s:{left:200,top:150,width:400,height:320},
  sw:{left:180,top:150,width:420,height:320},
  w:{left:180,top:150,width:420,height:300},
  nw:{left:180,top:130,width:420,height:320}
};
for(const [edge,result] of Object.entries(expected)){
  assert.deepEqual(resizeRect(start,edge,edge.includes("w")?-20:20,edge.includes("n")?-20:20,...size),result);
  // Every direction can shrink as well as expand while the opposite side remains fixed.
  const inward=resizeRect(start,edge,edge.includes("w")?20:-20,edge.includes("n")?20:-20,...size);
  if(edge.includes("w")||edge.includes("e"))assert.equal(inward.width,380);
  if(edge.includes("n")||edge.includes("s"))assert.equal(inward.height,280);
}
assert.deepEqual(resizeRect(start,"nw",-9999,-9999,...size),{left:16,top:16,width:584,height:434});
assert.deepEqual(resizeRect(start,"se",-9999,-9999,...size),{left:200,top:150,width:300,height:140});
assert.deepEqual(resizeRect(start,"se",9999,9999,...size),{left:200,top:150,width:984,height:634});
const fitted=fitRect(start,320,240);
assert.equal(fitted.width,288);assert.equal(fitted.height,208);assert.equal(fitted.left,16);assert.equal(fitted.top,16);
console.log("PASS: eight directions expand/shrink; minimum size, viewport and small-screen constraints.");
