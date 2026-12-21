/* Framework-independent draft expression editor. Never evaluates expressions. */
function insertToken(text,start,end,token,form="literal") {
  if(typeof text!=="string"||typeof token!=="string"||!["literal","unary","binary","power","fraction"].includes(form))throw new TypeError("Invalid edit");
  if(!Number.isInteger(start)||!Number.isInteger(end)||start<0||end<start||end>text.length)throw new RangeError("Invalid selection");
  const selected=text.slice(start,end);
  const noBase=(form==="power"||form==="fraction")&&!selected&&!/[A-Za-z0-9_.)\u0370-\u03ff]\s*$/.test(text.slice(0,start));
  const entry=form==="power"?(selected?"("+selected+")^()":noBase?"()^()":"^()"):form==="fraction"?(selected?"("+selected+")/()":noBase?"()/()":"/()"):form==="literal"?token:form==="unary"?token+"("+selected+")":token+"("+selected+", )";
  const caret=noBase?start+1:(form==="power"||form==="fraction")?start+entry.length-1:form==="literal"?start+entry.length:form==="unary"?start+token.length+1+(selected?selected.length+1:0):start+token.length+1+(selected?selected.length+2:0);
  return {text:text.slice(0,start)+entry+text.slice(end),start:caret,end:caret};
}
if(typeof module!=="undefined")module.exports={insertToken};
