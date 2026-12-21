const assert=require("node:assert/strict");
const {validateContextValues}=require("./value_validation");
const F=require("../examples/value_contract_cases.json");
for(const c of F.cases)assert.deepEqual(validateContextValues(F.model,c.context,{...F.base,...c.patch}).map(i=>i.code),c.codes,c.name);
console.log("PASS shared value contracts:",F.cases.length);
const {collectionFeedback}=require("./value_validation");
const schema={kind:"collection",...F.model.fields.parts.validation};
const invariant=F.model.invariants[0];
for(const [rows,valid,total] of [
 [F.base.parts,true,100],
 [[{name:"A",weight:100},{name:"",weight:""}],false,null],
 [[{name:"A",weight:100},{name:"",weight:0}],false,100],
 [[{name:"A",weight:100},{name:"A",weight:0}],false,100],
 [[{name:"A",weight:101},{name:"B",weight:-1}],false,100]
]){
 const feedback=collectionFeedback(rows,schema,invariant,"parts");
 assert.equal(feedback.valid,valid);assert.equal(feedback.total,total);
 assert.deepEqual(feedback.issues,validateContextValues(F.model,"single",{...F.base,parts:rows}));
}
console.log("PASS collection feedback parity");
