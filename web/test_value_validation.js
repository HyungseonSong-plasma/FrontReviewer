const assert=require("node:assert/strict");
const {validateContextValues}=require("./value_validation");
const F=require("../examples/value_contract_cases.json");
for(const c of F.cases)assert.deepEqual(validateContextValues(F.model,c.context,{...F.base,...c.patch}).map(i=>i.code),c.codes,c.name);
console.log("PASS shared value contracts:",F.cases.length);
