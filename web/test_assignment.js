const assert=require("assert"),{planAssignment}=require("./assignment");
const membership={r:"a",s:"b"}, base={id:"r",context:"p",from:"a",to:"b"};
assert.deepStrictEqual(planAssignment("p",membership,base,["a","b"]),{id:"r",from:"a",to:"b"});
for(const patch of [{context:"other"},{id:"missing"},{from:"b"},{to:"z"},{to:"a"}])
 assert.equal(planAssignment("p",membership,{...base,...patch},["a","b"]),null);
assert.equal(planAssignment("p",{r:"b"},base,["a","b"]),null);
assert.deepEqual(membership,{r:"a",s:"b"});
console.log("PASS assignment transitions: scoped, live, nonmutating planning");
