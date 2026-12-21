/* Framework-independent draft expression editor. Never evaluates expressions. */
function insertToken(text,start,end,token,form="literal") {
  if(typeof text!=="string"||typeof token!=="string"||!["literal","unary","binary"].includes(form))throw new TypeError("Invalid edit");
  if(!Number.isInteger(start)||!Number.isInteger(end)||start<0||end<start||end>text.length)throw new RangeError("Invalid selection");
  const selected=text.slice(start,end);
  const entry=form==="literal"?token:form==="unary"?token+"("+selected+")":token+"("+selected+", )";
  const caret=form==="literal"?start+entry.length:form==="unary"?start+token.length+1+(selected?selected.length+1:0):start+token.length+1+(selected?selected.length+2:0);
  return {text:text.slice(0,start)+entry+text.slice(end),start:caret,end:caret};
}
if(typeof module!=="undefined")module.exports={insertToken};
