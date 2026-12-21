// Assignment transfers are scoped to a live record and context. Drag and
// accessible alternative controls should invoke the same transition.
function planAssignment(context, membership, request, destinations) {
  if (!request || request.context !== context || !Array.isArray(destinations) ||
      !destinations.includes(request.from) || !destinations.includes(request.to) ||
      request.from === request.to || !Object.hasOwn(membership, request.id) ||
      membership[request.id] !== request.from) return null;
  return {id:request.id, from:request.from, to:request.to};
}
if(typeof module!=="undefined")module.exports={planAssignment};
