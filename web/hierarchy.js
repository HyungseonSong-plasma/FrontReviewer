/* Data-first hierarchy: explicit relations, stable record IDs, one renderer.
 * The adapter supplies evidence-backed child records. A new isolated root
 * never creates a relation to another root, nor changes existing relations.
 */
function deriveHierarchy(roots, childrenFor) {
    const nodes = new Map(), edges = [], edgeKeys = new Set(), visiting = new Set(), visited = new Set();
    function visit(node) {
        if (!node || typeof node.id !== "string" || !node.id) throw new TypeError("Hierarchy records require stable IDs");
        if (visiting.has(node.id)) throw new Error("Cyclic hierarchy");
        if (visited.has(node.id)) return;
        nodes.set(node.id, node); visiting.add(node.id);
        const children = childrenFor(node);
        if (!Array.isArray(children)) throw new TypeError("Child relations must be an explicit array");
        for (const child of children) {
            if (!child || typeof child.id !== "string" || !child.id) throw new TypeError("Child requires a stable ID");
            const key = JSON.stringify([node.id,child.id]);
            if (!edgeKeys.has(key)) { edges.push({from:node.id,to:child.id}); edgeKeys.add(key); }
            visit(child);
        }
        visiting.delete(node.id); visited.add(node.id);
    }
    for (const root of roots) visit(root);
    return {nodes:[...nodes.values()],edges};
}
function ambiguousLabels(nodes, labelFor) {
    const byLabel=new Map();
    for (const node of nodes) {
        const label=labelFor(node);
        if (!byLabel.has(label)) byLabel.set(label,new Set());
        byLabel.get(label).add(node.id);
    }
    return [...byLabel].filter(([,ids])=>ids.size>1).map(([label])=>label);
}
// Components with valid reference anchors retain the reference. New or
// unanchored components are laid out below them, using the same node/edge
// renderer. No exact root-set condition and no alternate list fallback.
function layoutHierarchy(graph, options={}) {
    const width=options.width??340, boxWidth=options.boxWidth??82, boxHeight=options.boxHeight??49;
    const top=options.top??32, gap=options.gap??16, padding=options.padding??20;
    const anchors=options.anchors??{}, anchorRelations=options.anchorRelations??[];
    const nodes=graph.nodes, ids=new Set(nodes.map(n=>n.id)), adj=new Map(nodes.map(n=>[n.id,new Set()]));
    if(ids.size!==nodes.length) throw new Error("Duplicate node ID");
    const out=new Map(nodes.map(n=>[n.id,[]])), indegree=new Map(nodes.map(n=>[n.id,0]));
    for(const e of graph.edges) {
        if(!ids.has(e.from)||!ids.has(e.to))throw new Error("Dangling relation");
        adj.get(e.from).add(e.to);adj.get(e.to).add(e.from);
        out.get(e.from).push(e.to);indegree.set(e.to,indegree.get(e.to)+1);
    }
    // Reject cycles even when supplied reference anchors would otherwise hide them.
    const checkDegrees=new Map(indegree),checkQueue=nodes.map(n=>n.id).filter(id=>checkDegrees.get(id)===0);
    for(let i=0;i<checkQueue.length;i++)for(const child of out.get(checkQueue[i])){
        checkDegrees.set(child,checkDegrees.get(child)-1);
        if(checkDegrees.get(child)===0)checkQueue.push(child);
    }
    if(checkQueue.length!==nodes.length)throw new Error("Cyclic hierarchy");
    const relationKeys=new Set(anchorRelations.map(e=>JSON.stringify([e.from,e.to])));
    const seen=new Set(), components=[];
    for(const node of nodes) {
        if(seen.has(node.id))continue;
        const group=[], queue=[node.id];seen.add(node.id);
        for(let i=0;i<queue.length;i++){
            const id=queue[i];group.push(id);
            for(const n of adj.get(id))if(!seen.has(n)){seen.add(n);queue.push(n)}
        }
        components.push(group);
    }
    const positions=Object.create(null), anchored=[], free=[];
    const overlaps=(a,b)=>a.x<b.x+boxWidth && a.x+boxWidth>b.x && a.y<b.y+boxHeight && a.y+boxHeight>b.y;
    const validAnchor=a=>a && Number.isFinite(a.x)&&Number.isFinite(a.y)&&a.x>=0&&a.y>=0&&a.x+boxWidth<=width+0.5;
    for(const group of components){
        const member=new Set(group), groupEdges=graph.edges.filter(e=>member.has(e.from));
        const candidates=group.map(id=>anchors[id]);
        if(candidates.every(validAnchor)&&groupEdges.every(e=>relationKeys.has(JSON.stringify([e.from,e.to])))&&
            !candidates.some((a,i)=>candidates.slice(i+1).some(b=>overlaps(a,b)))&&
            !candidates.some(a=>anchored.some(g=>g.ids.some(id=>overlaps(a,anchors[id]))))){
            anchored.push({ids:group,min:Math.min(...candidates.map(a=>a.y)),max:Math.max(...candidates.map(a=>a.y+boxHeight))});
        }else free.push(group);
    }
    // Keep overlapping vertical bands together: their nodes may occupy
    // different columns. Compress whitespace between bands, not their topology.
    const bands=[];
    for(const a of anchored.sort((a,b)=>a.min-b.min)){
        const last=bands[bands.length-1];
        if(last&&a.min<=last.max){last.ids.push(...a.ids);last.max=Math.max(last.max,a.max)}
        else bands.push({ids:[...a.ids],min:a.min,max:a.max});
    }
    let y=top, usedWidth=width;
    for(const band of bands){
        const dy=y-band.min;
        for(const id of band.ids)positions[id]={x:anchors[id].x,y:anchors[id].y+dy,width:boxWidth,height:boxHeight};
        y+=band.max-band.min+gap;
    }
    for(const group of free){
        const degrees=new Map(group.map(id=>[id,indegree.get(id)])), depth=new Map(group.map(id=>[id,0]));
        const queue=group.filter(id=>degrees.get(id)===0);
        for(let i=0;i<queue.length;i++){
            const id=queue[i];
            for(const n of out.get(id)){
                depth.set(n,Math.max(depth.get(n),depth.get(id)+1));degrees.set(n,degrees.get(n)-1);
                if(degrees.get(n)===0)queue.push(n);
            }
        }
        if(queue.length!==group.length)throw new Error("Cyclic hierarchy");
        const maxDepth=Math.max(...depth.values()), layers=Array.from({length:maxDepth+1},()=>[]);
        for(const id of group)layers[depth.get(id)].push(id);
        const cols=Math.max(1,maxDepth), componentWidth=Math.max(width,boxWidth+(boxWidth+34)*maxDepth);
        const rows=Math.max(...layers.map(l=>l.length)), h=rows*boxHeight+(rows-1)*gap;
        usedWidth=Math.max(usedWidth,componentWidth);
        layers.forEach((layer,d)=>{
            const offset=(h-(layer.length*boxHeight+(layer.length-1)*gap))/2;
            layer.forEach((id,i)=>positions[id]={x:d*(componentWidth-boxWidth)/cols,y:y+offset+i*(boxHeight+gap),width:boxWidth,height:boxHeight});
        });
        y+=h+gap;
    }
    return {positions,width:usedWidth,height:Math.max(options.minHeight??0,y-gap+padding)};
}
function hierarchyPath(from,to){
    const sx=from.x+from.width,sy=from.y+from.height/2,tx=to.x,ty=to.y+to.height/2;
    const mx=(sx+tx)/2;
    return `M${sx} ${sy} H${mx} V${ty} H${tx}`;
}
if(typeof module!=="undefined")module.exports={deriveHierarchy,ambiguousLabels,layoutHierarchy,hierarchyPath};
