// Prefer measured paths: minimise unknown metres, then severe metres, then smoothness-weighted distance.
export function distance(a,b) {
    const radians=Math.PI/180, p=a[1]*radians, q=b[1]*radians;
    const h=Math.sin((q-p)/2)**2+Math.cos(p)*Math.cos(q)*Math.sin((b[0]-a[0])*radians/2)**2;
    return 12742000*Math.asin(Math.min(1,Math.sqrt(h)));
}
export function inside(point, polygon) {
    let result=false;
    for(let i=0,j=polygon.length-1;i<polygon.length;j=i++) {
        const a=polygon[i],b=polygon[j];
        if((a[1]>point[1])!==(b[1]>point[1]) && point[0]<(b[0]-a[0])*(point[1]-a[1])/(b[1]-a[1])+a[0]) result=!result;
    }
    return result;
}
export function edgeCost(metres,a,b) {
    if(a===null || b===null)return [metres,0,metres];
    let fraction=0;
    if(a>=.5 && b>=.5) fraction=1;
    else if(a>=.5 || b>=.5) fraction=(Math.max(a,b)-.5)/Math.abs(a-b);
    return [0,metres*fraction, metres*(1+Math.max(0,(a+b)/2+.5))];
}
const better=(a,b,c,d,e,f)=>a<d || (a===d && (b<e || (b===e && c<f)));
class Heap {
    values=[];
    push(item) {
        const a=this.values;let i=a.length;a.push(item);
        while(i) {const p=(i-1)>>1;if(!better(item[0],item[1],item[2],a[p][0],a[p][1],a[p][2]))break;a[i]=a[p];i=p;}a[i]=item;
    }
    pop() {
        const a=this.values,first=a[0],last=a.pop();if(!a.length)return first;
        let i=0;
        while(i*2+1<a.length){let c=i*2+1;if(c+1<a.length&&better(a[c+1][0],a[c+1][1],a[c+1][2],a[c][0],a[c][1],a[c][2]))c++;
            if(!better(a[c][0],a[c][1],a[c][2],last[0],last[1],last[2]))break;a[i]=a[c];i=c;}a[i]=last;return first;
    }
}

export function createWheelchairRouter(data) {
    const g=data.grid,w=g.width,h=g.height,cells=Int32Array.from(g.cells),campusCount=cells.length;
    const lookup=new Int32Array(w*h).fill(-1);cells.forEach((cell,i)=>lookup[cell]=i);
    const south=Math.min(...g.bounds.map(b=>b[0])),north=Math.max(...g.bounds.map(b=>b[0]));
    const west=Math.min(...g.bounds.map(b=>b[1])),east=Math.max(...g.bounds.map(b=>b[1]));
    const mercator=lat=>Math.log(Math.tan(Math.PI/4+lat*Math.PI/360)),top=mercator(north),bottom=mercator(south);
    const coord=id=> {
        if(id>=campusCount)return data.street.coordinates[id-campusCount];
        const cell=cells[id],x=cell%w,y=Math.floor(cell/w);
        return [west+(x+.5)/w*(east-west),(2*Math.atan(Math.exp(top-(y+.5)/h*(top-bottom)))-Math.PI/2)*180/Math.PI];
    };
    const scores=[...g.scores,...data.street.scores];
    const count=scores.length,extra=new Map();
    const add=(a,b,metres,unknown,primary,secondary,portal=null)=> {
        if(!extra.has(a))extra.set(a,[]);extra.get(a).push({to:b,metres,unknown,primary,secondary,portal});
    };
    for(const [u,v,directed] of data.street.edges) {
        const a=u+campusCount,b=v+campusCount,m=distance(coord(a),coord(b)),[uCost,p,s]=edgeCost(m,scores[a],scores[b]);
        add(a,b,m,uCost,p,s);if(!directed)add(b,a,m,uCost,p,s);
    }
    for(const entrance of data.entrances) {
        const a=campusCount+entrance.external,b=lookup[entrance.cell];
        if(b<0)throw new Error(`Entrance ${entrance.name} is not connected to campus`);
        let metres=0,unknown=0,primary=0,secondary=0;
        for(let i=1;i<entrance.coordinates.length;i++) {
            const m=distance(entrance.coordinates[i-1],entrance.coordinates[i]);
            const [uCost,p,s]=edgeCost(m,entrance.zScores[i-1],entrance.zScores[i]);metres+=m;unknown+=uCost;primary+=p;secondary+=s;
        }
        add(a,b,metres,unknown,primary,secondary,{...entrance,reverse:false});
        add(b,a,metres,unknown,primary,secondary,{...entrance,reverse:true});
    }
    const dx=distance([west,(south+north)/2],[west+(east-west)/w,(south+north)/2]);
    const dy=distance([west,south],[west,south+(north-south)/h]);
    const moves=[[-1,0,dx],[1,0,dx],[0,-1,dy],[0,1,dy],[-1,-1,Math.hypot(dx,dy)],[-1,1,Math.hypot(dx,dy)],[1,-1,Math.hypot(dx,dy)],[1,1,Math.hypot(dx,dy)]];
    function snap(point) {
        if(!Array.isArray(point)||point.length!==2||!point.every(Number.isFinite))throw new Error('Choose two valid locations on the map.');
        const [minLon,minLat,maxLon,maxLat]=data.bounds;
        if(point[0]<minLon||point[0]>maxLon||point[1]<minLat||point[1]>maxLat)throw new Error('Choose locations within the mapped campus and nearby streets.');
        const isCampus=inside(point,data.campusBoundary);let best=-1,bestSquared=Infinity;
        const start=isCampus?0:campusCount,end=isCampus?campusCount:count;
        for(let i=start;i<end;i++) {
            const c=coord(i),sq=((c[0]-point[0])*66400)**2+((c[1]-point[1])*111195)**2;
            if(sq<bestSquared){best=i;bestSquared=sq;}
        }
        if(best<0||bestSquared>75**2)throw new Error('That location is too far from a mapped path. Choose a point nearer a path.');
        // Prefer a nearby recorded path over a parallel unknown grid cell. Never
        // transfer a measurement to another cell or snap through an obstacle.
        if(isCampus && scores[best]===null && bestSquared<=9) {
            const origin=cells[best],ox=origin%w,oy=Math.floor(origin/w);
            let measured=-1,measuredSquared=9;
            for(let i=0;i<campusCount;i++) {
                if(scores[i]===null)continue;
                const c=coord(i),sq=((c[0]-point[0])*66400)**2+((c[1]-point[1])*111195)**2;
                if(sq>measuredSquared)continue;
                const cell=cells[i],tx=cell%w,ty=Math.floor(cell/w);
                const steps=Math.max(Math.abs(tx-ox),Math.abs(ty-oy))*4;
                let px=ox,py=oy,visible=true;
                for(let step=1;step<=steps;step++) {
                    const x=Math.round(ox+(tx-ox)*step/steps),y=Math.round(oy+(ty-oy)*step/steps);
                    if(lookup[y*w+x]<0 || (x!==px && y!==py && (lookup[py*w+x]<0 || lookup[y*w+px]<0))) {visible=false;break;}
                    px=x;py=y;
                }
                if(visible){measured=i;measuredSquared=sq;}
            }
            if(measured>=0){best=measured;bestSquared=measuredSquared;}
        }
        return {id:best,coordinate:coord(best),distanceMetres:Math.sqrt(bestSquared)};
    }
    function route(start,end) {
        const a=snap(start),b=snap(end);
        if(a.id===b.id)throw new Error('Choose two different locations.');
        const unknown=new Float64Array(count).fill(Infinity);
        const primary=new Float64Array(count).fill(Infinity),secondary=new Float64Array(count).fill(Infinity);
        const parents=new Int32Array(count).fill(-1),parentPortals=new Map(),heap=new Heap();
        unknown[a.id]=0;primary[a.id]=0;secondary[a.id]=0;heap.push([0,0,0,a.id]);
        function relax(from,to,metres,u,p,s,portal=null){
            const cu=unknown[from]+u,cp=primary[from]+p,cs=secondary[from]+s;
            if(better(cu,cp,cs,unknown[to],primary[to],secondary[to])) {
                unknown[to]=cu;primary[to]=cp;secondary[to]=cs;parents[to]=from;
                if(portal)parentPortals.set(to,portal);else parentPortals.delete(to);
                heap.push([cu,cp,cs,to]);
            }
        }
        while(heap.values.length) {
            const [u,p,s,id]=heap.pop();if(u!==unknown[id]||p!==primary[id]||s!==secondary[id])continue;
            if(id===b.id)break;
            if(id<campusCount) {
                const cell=cells[id],x=cell%w,y=Math.floor(cell/w);
                for(const [mx,my,m] of moves) {
                    const nx=x+mx,ny=y+my;if(nx<0||ny<0||nx>=w||ny>=h)continue;
                    const to=lookup[ny*w+nx];if(to<0)continue;
                    if(mx&&my&&(lookup[y*w+nx]<0||lookup[ny*w+x]<0))continue;
                    const [eu,ep,es]=edgeCost(m,scores[id],scores[to]);relax(id,to,m,eu,ep,es);
                }
            }
            for(const e of extra.get(id)||[])relax(id,e.to,e.metres,e.unknown,e.primary,e.secondary,e.portal);
        }
        if(parents[b.id]<0)throw new Error('No connected wheelchair route was found between these locations.');
        const ids=[b.id];while(ids.at(-1)!==a.id)ids.push(parents[ids.at(-1)]);ids.reverse();
        const coordinates=[coord(a.id)],zScores=[scores[a.id]],entrances=[];
        for(const id of ids.slice(1)) {
            const portal=parentPortals.get(id);
            if(portal) {
                const points=portal.reverse?[...portal.coordinates].reverse():portal.coordinates;
                const zs=portal.reverse?[...portal.zScores].reverse():portal.zScores;
                coordinates.push(...points.slice(1));zScores.push(...zs.slice(1));entrances.push(portal.name);
            } else {coordinates.push(coord(id));zScores.push(scores[id]);}
        }
        let length=0;for(let i=1;i<coordinates.length;i++)length+=distance(coordinates[i-1],coordinates[i]);
        return {type:'Feature',geometry:{type:'LineString',coordinates},properties:{zScores,
            distanceMetres:Math.round(length),unknownMetres:Math.round(unknown[b.id]*10)/10,severeMetres:Math.round(primary[b.id]*10)/10,
            entrances:[...new Set(entrances)],start:a.coordinate,end:b.coordinate,
            startSnapMetres:Math.round(a.distanceMetres),endSnapMetres:Math.round(b.distanceMetres),version:data.version}};
    }
    return {route,snap};
}
