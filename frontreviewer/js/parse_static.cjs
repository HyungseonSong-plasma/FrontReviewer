// Parse input as data. Never eval, import, execute, or fetch target scripts.
"use strict";
const fs=require("node:fs");
let acorn,provider;
try {acorn=require("acorn");provider="npm-acorn";}
catch(err){
 if(process.argv.includes("--allow-node-internal")){
  try{acorn=require("internal/deps/acorn/acorn/dist/acorn");provider="node-internal-acorn-experimental";}
  catch(_){}
 }
}
if(!acorn){process.stdout.write(JSON.stringify({status:"PARSER_UNAVAILABLE",message:"Install optional acorn dependency."}));process.exit(0)}
try{
 const input=JSON.parse(fs.readFileSync(0,"utf8"));
 if(!Array.isArray(input.scripts)||input.scripts.length>24)throw Error("Script budget");
 const scripts=[];let total=0;
 for(const s of input.scripts){
  if(typeof s.code!=="string"||typeof s.id!=="string"||s.code.length>500000)throw Error("Script budget");
  try{
   const ast=acorn.parse(s.code,{ecmaVersion:"latest",sourceType:s.module?"module":"script",allowHashBang:true});
   // Convert UTF-16 offsets to Unicode code-point offsets once.
   const map=new Uint32Array(s.code.length+1);let cp=0;
   for(let i=0;i<s.code.length;){const n=s.code.codePointAt(i)>0xffff?2:1;map[i]=cp;if(n===2)map[i+1]=cp;i+=n;cp++;map[i]=cp;}
   const stack=[ast];let nodes=0;
   while(stack.length){const n=stack.pop();if(!n||typeof n!=="object")continue;
    if(typeof n.type==="string"){nodes++;if(nodes>100000)throw Error("AST node budget");n.start=map[n.start];n.end=map[n.end];}
    for(const k of Object.keys(n)){const v=n[k];if(Array.isArray(v)){for(const x of v)if(x&&typeof x==="object")stack.push(x)}else if(v&&typeof v==="object")stack.push(v)}
   }
   const encoded=JSON.stringify(ast,(_k,v)=>typeof v==="bigint"?String(v):v);
   total+=encoded.length;
   if(total>20000000){scripts.push({id:s.id,status:"AST_OUTPUT_BUDGET"});continue}
   scripts.push({id:s.id,status:"PARSED",ast:JSON.parse(encoded),node_count:nodes});
  }catch(e){scripts.push({id:s.id,status:"PARSE_OR_BUDGET_ERROR",error_type:e.name,position:Number.isInteger(e.pos)?e.pos:null})}
 }
 process.stdout.write(JSON.stringify({status:"PARSED_BATCH",provider,version:acorn.version,scripts}));
}catch(e){process.stdout.write(JSON.stringify({status:"PARSER_INPUT_ERROR",error_type:e.name}));}
