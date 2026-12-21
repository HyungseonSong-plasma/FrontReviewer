const assert=require("node:assert/strict");
const {actionContent,iconMarkup}=require("./action_affordance");
assert(actionContent("Create",{name:"add",position:"leading"}).includes(">+</span> Create"));
assert(actionContent("Open",{name:"next",position:"trailing"}).includes("Open <span"));
assert(iconMarkup("save").includes("<path"));
assert(iconMarkup("save").includes('aria-hidden="true"'));
assert.equal(actionContent("<unsafe>",null),"&lt;unsafe&gt;");
assert.throws(()=>iconMarkup("__proto__"));
console.log("PASS semantic action icons and placements");
