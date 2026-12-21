/* JSON-in/JSON-out evaluator for independent cross-runtime validation probes. */
const {validateValue,fieldActive,validateContextValues}=require("./value_validation");
const fs=require("node:fs");
const cases=JSON.parse(fs.readFileSync(0,"utf8"));
const result=cases.map(c=>{
 switch(c.kind){
  case "value":return validateValue(c.value,c.schema,c.path||"value");
  case "condition":return fieldActive(c.context,c.field,c.sample);
  case "context":return validateContextValues(c.model,c.context_id,c.sample);
  default:throw new Error("Unsupported probe kind: "+c.kind)
 }
});
console.log(JSON.stringify(result));
