/* Portable geometry for adaptable, viewport-bounded dialog resizing.
   Coordinates are viewport-relative CSS pixels. Pure functions, no DOM. */
function fitRect(rect, vw, vh, options={}) {
  const margin=options.margin??16;
  const availableW=Math.max(0,vw-2*margin),availableH=Math.max(0,vh-2*margin);
  const minW=Math.min(options.minWidth??300,availableW),minH=Math.min(options.minHeight??140,availableH);
  const clamp=(v,min,max)=>Math.max(min,Math.min(max,v));
  const w=clamp(rect.width,minW,availableW),h=clamp(rect.height,minH,availableH);
  return {left:clamp(rect.left,margin,Math.max(margin,vw-margin-w)),
          top:clamp(rect.top,margin,Math.max(margin,vh-margin-h)),width:w,height:h};
}
function resizeRect(rect,edge,dx,dy,vw,vh,options={}) {
  const margin=options.margin??16;
  const minW=Math.min(options.minWidth??300,Math.max(0,vw-2*margin));
  const minH=Math.min(options.minHeight??140,Math.max(0,vh-2*margin));
  const start=fitRect(rect,vw,vh,options);
  let l=start.left,t=start.top,r=l+start.width,b=t+start.height;
  const clamp=(v,min,max)=>Math.max(min,Math.min(max,v));
  if(edge.includes("w"))l=clamp(l+dx,margin,r-minW);
  if(edge.includes("e"))r=clamp(r+dx,l+minW,vw-margin);
  if(edge.includes("n"))t=clamp(t+dy,margin,b-minH);
  if(edge.includes("s"))b=clamp(b+dy,t+minH,vh-margin);
  return {left:l,top:t,width:r-l,height:b-t};
}
if(typeof module!=="undefined" && module.exports)module.exports={fitRect,resizeRect};
