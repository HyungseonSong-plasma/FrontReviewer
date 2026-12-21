/* Offline math notation adapter. Converts a small draft grammar to LaTeX and
   semantic MathML. Nothing is evaluated, and this is not a solver parser. */
function mathEscape(value){
    return String(value).replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;").replaceAll('"',"&quot;").replaceAll("'","&#39;");
}
function mathLex(source){
    if(source.length>2048)throw new Error("Expression too long");
    const tokens=[];let pos=0;
    while(pos<source.length){
        const m=/^(?:\s+|(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?|[A-Za-z\u0370-\u03ff][A-Za-z0-9\u0370-\u03ff]*(?:_[A-Za-z0-9\u0370-\u03ff]+)*|[+\-−*/×·^(),])/.exec(source.slice(pos));
        if(!m)throw new Error("Unsupported notation");
        pos+=m[0].length;
        if(!/^\s+$/.test(m[0]))tokens.push(m[0].replace("−","-").replace(/[×·]/,"*"));
    }
    return tokens;
}
function mathParse(source){
    const tokens=mathLex(source);let at=0, incomplete=false,depth=0;
    const peek=()=>tokens[at], take=()=>tokens[at++], hole=()=>{incomplete=true;return {kind:"hole"};};
    const atom=()=>{
        let t=peek();
        if(t===undefined||t===")"||t===",")return hole();
        if(t==="+"||t==="-"){take();return {kind:"unary",op:t,value:expr(3)};}
        if(t==="("){
            take();let value=expr(0);
            if(peek()===")")take();else incomplete=true;
            return {kind:"group",value};
        }
        if(/^\d|^\./.test(t)){take();return {kind:"number",value:t};}
        if(/^[A-Za-z\u0370-\u03ff]/.test(t)){
            take();
            if(peek()!=="(")return {kind:"id",value:t};
            take();const args=[expr(0)];
            while(peek()===","){take();args.push(expr(0));}
            if(peek()===")")take();else incomplete=true;
            if(t==="sqrt"&&args.length!==1)throw new Error("sqrt takes one draft argument");
            if(t==="exp"&&args.length!==1)throw new Error("exp takes one draft argument");
            if(t==="pow"&&args.length===2)return {kind:"binary",op:"^",left:args[0],right:args[1]};
            return {kind:"function",name:t,args};
        }
        throw new Error("Unsupported notation");
    };
    function expr(min){
        if(++depth>80)throw new Error("Expression too nested");
        let left=atom();
        const precedence={"+":1,"-":1,"*":2,"/":2,"^":4};
        while(peek()!==undefined&&peek()!==")"&&peek()!==","){
            let op=peek(),implicit=false,p=precedence[op];
            if(p===undefined){
                if(/^[A-Za-z\u0370-\u03ff(0-9.]/.test(op)){op="*";p=2;implicit=true;}
                else throw new Error("Unsupported operator");
            }
            if(p<min)break;
            if(!implicit)take();
            const right=expr(op==="^"?p:p+1);
            left={kind:"binary",op,left,right};
        }
        --depth;return left;
    }
    if(!tokens.length)return {ast:{kind:"hole"},status:"empty"};
    const ast=expr(0);
    if(at!==tokens.length)throw new Error("Unmatched delimiter");
    return {ast,status:incomplete?"incomplete":"formatted"};
}
function mathIdLatex(id){
    const parts=id.split("_");let first=parts.shift();if(first.length>1)first="\\mathrm{"+first+"}";
    for(const sub of parts)first+="_{" + sub + "}";
    return first;
}
function mathIdML(id){
    const parts=id.split("_");let base="<mi>"+mathEscape(parts.shift())+"</mi>";
    for(const sub of parts)base="<msub>"+base+"<mi>"+mathEscape(sub)+"</mi></msub>";
    return base;
}
function mathAstFormat(n){
    const f=mathAstFormat, group=(n)=>n.kind==="group"?n.value:n;
    const wrap=(tag,content)=>"<"+tag+">"+content+"</"+tag+">";
    const row=(content)=>wrap("mrow",content);
    const op=(s)=>wrap("mo",mathEscape(s));
    if(n.kind==="hole")return {latex:"\\square",ml:"<mo>□</mo>"};
    if(n.kind==="number")return {latex:n.value,ml:wrap("mn",mathEscape(n.value))};
    if(n.kind==="id")return {latex:mathIdLatex(n.value),ml:mathIdML(n.value)};
    if(n.kind==="group"){
        const v=f(n.value);return {latex:"\\left("+v.latex+"\\right)",ml:row(op("(")+v.ml+op(")"))};
    }
    if(n.kind==="unary"){
        let v=f(n.value);return {latex:n.op+v.latex,ml:row(op(n.op==="-"?"−":n.op)+v.ml)};
    }
    if(n.kind==="function"){
        const args=n.args.map(f),v=args[0];
        if(n.name==="sqrt")return {latex:"\\sqrt{"+v.latex+"}",ml:wrap("msqrt",v.ml)};
        const name=n.name==="exp"?"\\exp":"\\operatorname{"+n.name+"}";
        return {latex:name+"\\left("+args.map(a=>a.latex).join(",")+"\\right)",ml:row('<mi mathvariant="normal">'+mathEscape(n.name)+"</mi>"+op("(")+args.map(a=>a.ml).join(op(","))+op(")"))};
    }
    if(n.kind==="binary"){
        const a=f(n.left),b=f(n.right);
        if(n.op==="/"){let l=f(group(n.left)),r=f(group(n.right));return {latex:"\\frac{"+l.latex+"}{"+r.latex+"}",ml:wrap("mfrac",l.ml+r.ml)};}
        if(n.op==="^"){let r=f(group(n.right));return {latex:"{"+a.latex+"}^{"+r.latex+"}",ml:wrap("msup",a.ml+r.ml)};}
        return {latex:a.latex+(n.op==="*"?"\\cdot ":n.op)+b.latex,ml:row(a.ml+op(n.op==="*"?"·":n.op==="-"?"−":n.op)+b.ml)};
    }
    throw new Error("Unknown math node");
}
function renderMathExpression(source){
    source=String(source??"");
    try{
        const {ast,status}=mathParse(source),result=mathAstFormat(ast);
        const ml='<math xmlns="http://www.w3.org/1998/Math/MathML" display="inline"><semantics>'+result.ml+'<annotation encoding="application/x-tex">'+mathEscape(result.latex)+'</annotation></semantics></math>';
        return {latex:result.latex,mathml:ml,status};
    }catch{
        return {latex:null,mathml:'<math xmlns="http://www.w3.org/1998/Math/MathML"><mtext>'+mathEscape(source)+'</mtext></math>',status:"unsupported"};
    }
}
if(typeof module!=="undefined")module.exports={mathParse,renderMathExpression};
