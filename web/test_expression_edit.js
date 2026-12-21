const assert=require("assert");
const {insertToken}=require("./expression_edit");
assert.deepStrictEqual(insertToken("A + B",4,5,"sqrt","unary"),{text:"A + sqrt(B)",start:11,end:11});
assert.deepStrictEqual(insertToken("A + B",4,5,"pow","binary"),{text:"A + pow(B, )",start:11,end:11});
assert.deepStrictEqual(insertToken("A + ",4,4,"T_e"),{text:"A + T_e",start:7,end:7});
assert.deepStrictEqual(insertToken("",0,0,"exp","unary"),{text:"exp()",start:4,end:4});
assert.throws(()=>insertToken("a",0,7,"x"),RangeError);
console.log("PASS: insertion, wrapping, caret placement and bounds");
