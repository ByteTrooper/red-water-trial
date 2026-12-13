const T=THREE, motion=matchMedia('(prefers-reduced-motion:reduce)');
const vec=(...args)=>new T.Vector3(...args);
const rgb=c=>new T.Color(c).convertSRGBToLinear();
const material=(c,metalness=0,roughness=.5,opts={})=>new T.MeshStandardMaterial({color:rgb(c),metalness,roughness,...opts});

function paint(w,h,fn){
  const cv=document.createElement('canvas');
  cv.width=w;cv.height=h;fn(cv.getContext('2d'),w,h);
  return cv;
}
// Broad studio panels give the connector shells reflections without HDR assets.
const env=new T.CubeTexture(Array.from({length:6},(_,i)=>paint(128,128,(ctx,w,h)=>{
  const g=ctx.createLinearGradient(0,0,0,h);
  g.addColorStop(0,'#c4c7cc');g.addColorStop(.54,'#76797d');g.addColorStop(1,'#282624');
  ctx.fillStyle=i===2?'#eeeae3':i===3?'#504940':g;
  ctx.fillRect(0,0,w,h);ctx.fillStyle='#fff';
  if(i!==3)ctx.fillRect(14,9,i%2?27:78,74);
})));
env.encoding=T.sRGBEncoding;env.needsUpdate=true;
const weave=new T.CanvasTexture(paint(64,64,(ctx)=>{
  ctx.fillStyle='#454644';ctx.fillRect(0,0,64,64);
  for(let y=0;y<8;y++)for(let x=0;x<9;x++){
    const u=8*x-4*(y%2),v=8*y+3;
    for(const [dy,col] of [[1.3,'#777773'],[0,'#161715']]){
      ctx.fillStyle=col;ctx.beginPath();ctx.ellipse(u,v+dy,2.9,3.4,.35,0,Math.PI*2);ctx.fill();
    }
  }
}));
weave.wrapS=weave.wrapT=T.RepeatWrapping;weave.encoding=T.sRGBEncoding;weave.anisotropy=4;
const shadowMap=new T.CanvasTexture(paint(512,512,ctx=>{
  ctx.filter='blur(32px)';ctx.fillStyle='#21191296';ctx.fillRect(96,83,330,355);
  ctx.filter='blur(10px)';ctx.fillStyle='#100c0899';ctx.fillRect(87,82,338,348);
}));
function mount(group,geometry,mat,x,y,z){
  const obj=new T.Mesh(geometry,mat);
  obj.position.set(x,y,z);group.add(obj);return obj;
}
// Round the corners while preserving the dimensional envelope.
function block(group,mat,w,h,d,x,y,z,r=0){
  const g=new T.BoxGeometry(w,h,d,r?16:1,r?14:1,r?10:1);
  if(r){
    const a=g.attributes.position,n=g.attributes.normal,uv=g.attributes.uv;
    const hi=vec(w/2-r,h/2-r,d/2-r),lo=hi.clone().negate();
    for(let i=0;i<a.count;i++){
      const p=vec().fromBufferAttribute(a,i),q=p.clone().clamp(lo,hi);
      const normal=p.sub(q).normalize();q.addScaledVector(normal,r);
      a.setXYZ(i,q.x,q.y,q.z);n.setXYZ(i,normal.x,normal.y,normal.z);
      if(mat.map===weave){
        const u=Math.abs(normal.y)>.7?q.x:Math.sign(q.x)*(47.5+33.5+q.y);
        uv.setXY(i,u/7,q.z/7);
      }
    }
  }
  return mount(group,g,mat,x,y,z);
}
function round(group,mat,r,h,x,y,z){
  const obj=mount(group,new T.CylinderGeometry(r,r,h,32),mat,x,y,z);
  obj.rotation.x=Math.PI/2;return obj;
}
function shadow(parent,w,h,x,y,z){
  return mount(parent,new T.PlaneGeometry(w,h),new T.MeshBasicMaterial({
    map:shadowMap,color:0x070706,opacity:.65,transparent:true,depthWrite:false,toneMapped:false}),x,y,z);
}
const steel=material(0xc3c6c6,.82,.32),black=material(0x171815,.05,.44);
const brass=material(0xffc65b,.72,.32),green=material(0x146449,.12,.48);
function piModel(root,m){
  const g=m.pi=new T.Group();g.position.z=27.4;root.add(g);
  block(g,green,85,56,1.6,0,0,.8,.75);
  for(const y of [-18,0,18]){
    block(g,steel,19,15,13,33,y,8.1,.6);
    for(const z of (y===18?[8]:[5,11])){
      block(g,black,.4,12,y===18?10:4.8,42.55,y,z);
      block(g,y===0?material(0x127db2):steel,.6,10,1,42.6,y,z-.6);
    }
  }
  for(const x of [-29,-12,6]){
    block(g,steel,10,8,3.6,x,-24,3.4,.6);
    block(g,black,8,.6,2,x,-28,3.4);
  }
  block(g,black,50,5,2.4,-12,24,2.8);
  for(let i=0;i<20;i++)for(const y of [22.8,25.2])block(g,brass,.65,.65,5.4,-36+2.54*i,y,6);
  block(g,black,14,15,2,8,1,2.6);
  block(g,steel,23,21,2,-16,1,2.6,.4);
  for(let i=0;i<11;i++)block(g,steel,1.1,20,5,-26+i*2,1,6);
  for(let i=0;i<12;i++)block(g,i%3?black:brass,1.8,3,1.4,-19+i*3,-14,2.2);
  for(const x of [-38,19])for(const y of [-24,24]){
    round(g,brass,2.4,.3,x,y,1.65);round(g,black,1.3,.4,x,y,1.7);
  }
  const driver=m.cone=new T.Group();m.speaker.add(driver);
  driver.position.set(0,1,6.4);
  const cone=round(driver,black,8,.65,0,0,0);
  cone.scale.z=1.62;
  const ring=mount(driver,new T.TorusGeometry(7.5,.65,8,40),material(0x575755),0,0,.3);
  ring.scale.y=1.62;
  mount(driver,new T.SphereGeometry(4,18,12),black,0,0,.4).scale.set(1,1.4,.36);
}
const components=[
  {k:'body',mat:()=>material(0xaac2c7,.1,.3,{transparent:true,opacity:.17,depthWrite:false,side:T.DoubleSide})},
  {k:'shelf',mat:()=>material(0x979892,.55,.35)},
  {k:'lid',mat:()=>material(0xdf3212,.03,.53)},
  {k:'speaker',mat:()=>material(0xa5a7a4,.7,.38),at:[-28,-1.5,2.4]},
  {k:'amp',mat:()=>material(0x116755,.08,.36),at:[6,-24,2.4]},
  {k:'mic',mat:()=>material(0x215582,.12,.38),at:[6,4,2.4]}
];
// Separate the board, solder pads and component packages by their STL heights.
function finishes(g,part){
  const base=part.mat();
  if(!['amp','mic','speaker'].includes(part.k))return base;
  const face=g.attributes.position,bins=[[],[],[],[]];
  for(let i=0;i<face.count;i+=3){
    const z=[face.getZ(i),face.getZ(i+1),face.getZ(i+2)];
    const top=Math.max(...z),bottom=Math.min(...z);
    const band=part.k==='speaker'?(top>5?3:bottom>=3.49?1:0)
      :top<1.58?0:top<1.66?2:top<1.9||top>3?3:1;
    bins[band].push(i,i+1,i+2);
  }
  let offset=0;
  bins.forEach((bin,i)=>{
    if(bin.length)g.addGroup(offset,bin.length,i);
    offset+=bin.length;
  });
  g.setIndex(bins.flat());
  return [base,black,brass,steel];
}
function viewer(id,parts,extra,config={},tick){
  const el=$(id),cv=document.createElement('canvas');
  const gl=cv.getContext('webgl2',{alpha:true,antialias:true})||cv.getContext('webgl',{alpha:true,antialias:true});
  if(!gl){
    const img=document.createElement('img');img.src='img/enclosure_assembly.png';img.alt='Static assembly view. WebGL unavailable.';
    el.append(img);return null;
  }
  const r=new T.WebGLRenderer({canvas:cv,context:gl,alpha:true,antialias:true});
  r.outputEncoding=T.sRGBEncoding;
  el.append(cv);cv.tabIndex=0;cv.setAttribute('aria-label',(el.getAttribute('aria-label')||el.nextElementSibling.textContent)+'. Arrow keys rotate, plus and minus zoom, Home resets.');
  const scene=new T.Scene(),root=new T.Group(),cam=new T.PerspectiveCamera(28,1,.5,2400);
  root.rotation.x=-Math.PI/2;scene.add(root);scene.environment=env;
  scene.add(new T.HemisphereLight(0xfffcf5,0xb8bcc4,.65));
  for(const [x,y,z,power] of [[-3,5,1,1.45],[3,1,2,.45],[1,2,-4,1]]){
    const l=new T.DirectionalLight(0xffffff,power);l.position.set(x,y,z);scene.add(l);
  }
  const m={};
  for(const part of parts){
    const g=new T.BufferGeometry();g.setAttribute('position',new T.BufferAttribute(parse(D.stl[part.k]),3));g.computeVertexNormals();
    m[part.k]=mount(root,g,finishes(g,part),...(config.solo?[0,0,0]:part.at||[0,0,0]));
  }
  if(extra)extra(root,m);
  const bounds=new T.Box3().setFromObject(root),size=bounds.getSize(vec()).length();
  const target=config.center||bounds.getCenter(vec());
  if(config.solo){
    const dims=bounds.getSize(vec());
    shadow(root,dims.x*1.5,dims.z*1.5,target.x,-target.z,bounds.min.y-.3).material.opacity=.38;
  }
  const home={theta:config.angle??.58,phi:config.phi??.83,zoom:1};
  const goal={...home},pos={...home};
  let down=false,x,y,visible=false,raf=0,last=0;
  function draw(now){
    raf=0;if(!visible||document.hidden)return;
    const dt=Math.min(.06,(now-last)/1000);last=now;
    let dirty=false;
    for(const k in goal){
      pos[k]+=(goal[k]-pos[k])*(motion.matches?1:1-Math.exp(-dt*16));
      if(Math.abs(goal[k]-pos[k])>.0001)dirty=true;
    }
    const frame={dt,center:target.clone(),span:config.span||size*.9,width:config.width||size*1.15};
    if(config.layout)dirty=config.layout(m,frame)||dirty;
    const distance=Math.max(frame.span,frame.width/cam.aspect)*2.01/pos.zoom;
    cam.position.setFromSphericalCoords(distance,pos.phi,pos.theta).add(frame.center);
    cam.lookAt(frame.center);cam.updateMatrixWorld();root.updateMatrixWorld(true);
    if(tick)dirty=tick(cam,m,frame)||dirty;
    r.render(scene,cam);
    if(dirty)request();
  }
  function request(){
    if(!raf&&visible&&!document.hidden)raf=requestAnimationFrame(draw);
  }
  function resize(){
    const w=el.clientWidth,h=el.clientHeight;if(!w||!h)return;
    cam.aspect=w/h;cam.updateProjectionMatrix();
    r.setPixelRatio(Math.min(devicePixelRatio,1.75));r.setSize(w,h,false);request();
  }
  new ResizeObserver(resize).observe(el);
  new IntersectionObserver(([entry])=>{
    visible=entry.isIntersecting;
    if(visible){last=performance.now();resize()}
    else{cancelAnimationFrame(raf);raf=0}
  }).observe(el);
  document.addEventListener('visibilitychange',request);
  motion.addEventListener('change',request);
  const reset=()=>{Object.assign(goal,home);request()};
  function adjust(dx,dy,zoom=1){
    goal.theta+=dx;goal.phi=T.MathUtils.clamp(goal.phi+dy,.17,1.63);
    goal.zoom=T.MathUtils.clamp(goal.zoom*zoom,.67,1.85);request();
  }
  cv.onpointerdown=e=>{down=true;x=e.clientX;y=e.clientY;cv.setPointerCapture(e.pointerId)};
  cv.onlostpointercapture=()=>down=false;
  cv.onpointermove=e=>{if(down){adjust((x-e.clientX)*.009,(y-e.clientY)*.009);x=e.clientX;y=e.clientY}};
  cv.onwheel=e=>{if(document.activeElement!==cv||e.ctrlKey)return;e.preventDefault();adjust(0,0,e.deltaY>0?.93:1.075)};
  cv.onkeydown=e=>{
    const dirs={ArrowRight:[.18,0],ArrowLeft:[-.18,0],ArrowDown:[0,.14],ArrowUp:[0,-.14],'+':[0,0,1.1],'-':[0,0,.9]};
    if(e.key==='Home'){reset();e.preventDefault()}
    else if(dirs[e.key]){e.preventDefault();adjust(...dirs[e.key])}
  };
  return {meshes:m,request,reset};
}

function enclosure(root,m){
  piModel(root,m);
  shadow(root,145,104,1,0,-1.2);
  const shell=m.shell=new T.Group();root.add(shell);
  block(shell,black,92,64,4,0,0,1.5,1.7);
  block(shell,material(0xffffff,.03,.87,{map:weave}),95,67,45.6,0,0,24.5,3.8);
  block(shell,black,94,66,2.6,0,0,46.7,1.2);
  block(shell,black,19,1.4,4,0,-33.5,24,.65);
  block(shell,material(0xff4219,0,.3,{emissive:rgb(0xff3610),emissiveIntensity:1}),12,.6,1.25,0,-34.28,24,.28);
  block(m.lid,material(0x400e08,.05,.4),92,64,1,0,0,47.8,.4);
  const mark=material(0xffedd9);
  [2,4,7,5,2].forEach((h,i)=>block(m.lid,mark,.95,h,.12,-36+i*1.6,-21,50.42));
  for(const x of [-1,1])for(const y of [-1,1]){
    round(m.lid,material(0xbc3014),1.35,.18,x*40,y*26,50.42);
    block(m.lid,material(0x87240e),1.45,.34,.1,x*40,y*26,50.54);
  }
}
const ex=$('#ex'),ax=$('#ax'),labels=document.createElementNS('http://www.w3.org/2000/svg','svg');
labels.classList.add('labels');labels.setAttribute('aria-hidden','true');$('#v-enc').append(labels);
const points=[
 ['Lid','lid',[-29,1,49]],['Shelf','shelf',[-38,-20,26]],['Speaker','speaker',[0,0,6]],
 ['Pi 5','pi',[32,0,10]],['Mic','mic',[7,7,3]],['Amp','amp',[7,3,2]]
];
labels.innerHTML=points.map(([name])=>'<g><path stroke="#b4b4af" fill="none"/><circle r="3" fill="#d33619" stroke="white"/><text>'+name+'</text></g>').join('');
let cur=0,auto=false,hold=0;const OPEN_RATE=3;
function stopAuto(){auto=false;ax.setAttribute('aria-pressed','false');ax.textContent=motion.matches?(Number(ex.value)>30?'Assemble':'Explode'):'Auto explode'}
const enc=viewer('#v-enc',components,enclosure,{angle:.56,phi:1.13,center:vec(0,24,0),layout(m,f){
  const delta=ex.value/60-cur;
  cur+=delta*(motion.matches?1:1-Math.exp(-f.dt*(delta>0?OPEN_RATE:6))); // opening felt faster than closing, so it eases slower
  if(Math.abs(delta)<.001)cur=ex.value/60;
  if(auto&&cur===ex.value/60){
    hold+=f.dt;
    if(hold>2){ex.value=cur?0:60;hold=0}
  }
  m.lid.position.z=cur*75;m.pi.position.z=27.4+cur*47;m.shelf.position.z=cur*25;
  for(const k of ['amp','mic','speaker'])m[k].position.z=2.4+cur*10;
  m.body.visible=cur>.02;
  m.shell.visible=cur<.24;
  if(m.shell.visible)m.shell.children.forEach(o=>{
    if(!o.userData.own){o.material=o.material.clone();o.userData.own=true}
    o.material.transparent=cur>0;o.material.opacity=Math.max(0,1-cur/.24);
  });
  f.center.y=21+40*cur;f.span=118+65*cur;f.width=152+18*cur;
  return auto||cur!==ex.value/60;
}},(cam,m)=>{
  labels.style.opacity=Math.min(1,Math.max(0,(cur-.22)*4));
  if(cur<.22)return;
  const w=labels.clientWidth,h=labels.clientHeight;
  points.forEach(([,k,p],i)=>{
    const q=m[k].localToWorld(vec(...p)).project(cam);
    const x=(1+q.x)*w/2,y=(1-q.y)*h/2;
    const left=i<3,tx=left?9:w-9,ty=h*[.21,.5,.73,.33,.65,.82][i];
    const end=left?tx+4:tx-4,el=labels.children[i],[path,dot,t]=el.children;
    path.setAttribute('d',`M${x} ${y}L${left?w*.21:w*.79} ${ty+7}H${end}`);
    dot.setAttribute('cx',x);dot.setAttribute('cy',y);
    t.setAttribute('x',tx);t.setAttribute('y',ty);t.setAttribute('text-anchor',left?'start':'end');
  });
});
if(enc){
  stopAuto();
  motion.addEventListener('change',stopAuto);
  ex.oninput=()=>{stopAuto();enc.request()};
  ax.onclick=()=>{
    if(auto)stopAuto();
    else{
      ex.value=cur>.5?0:60;hold=0;
      if(motion.matches)stopAuto();
      else{auto=true;ax.textContent='Pause';ax.setAttribute('aria-pressed','true')}
    }
    enc.request();
  };
  $('#reset').onclick=()=>{ex.value=0;stopAuto();enc.reset()};
  if(!motion.matches)ax.onclick(); // auto explode on by default
}else { $('.tools').hidden=true;$('#reset').hidden=true }
// Defer the hardware gallery's WebGL contexts until the visitor approaches it.
const gallery=new IntersectionObserver(entries=>{
  for(const entry of entries){
    if(!entry.isIntersecting)continue;
    gallery.unobserve(entry.target);
    const key=entry.target.dataset.part;
    viewer('#'+entry.target.id,components.filter(p=>p.k===key),null,{solo:true});
  }
},{rootMargin:'500px 0px'});
for(const [id,key] of [['amp','amp'],['mic','mic'],['spk','speaker']]){
  const el=$('#v-'+id);
  if(el){el.dataset.part=key;gallery.observe(el)}
}
const menu=$('#index');
document.addEventListener('click',e=>{if(!menu.contains(e.target)||e.target.closest('a'))menu.open=false});
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&menu.open){menu.open=false;menu.querySelector('summary').focus()}});
const sections=[...document.querySelectorAll('main section')],nav=$('nav');
sections.forEach((section,i)=>{
  if(!section.querySelector('.eb')){
    const label=document.createElement('div');
    label.className='eb';label.textContent=String(i+2).padStart(2,'0')+' / '+menu.querySelector('a[href="#'+section.id+'"]').textContent;
    section.prepend(label);
  }
});
function progress(){
  const active=sections.filter(el=>el.getBoundingClientRect().top<innerHeight*.3).pop();
  nav.style.setProperty('--progress',scrollY/(document.documentElement.scrollHeight-innerHeight)*100+'%');
  nav.querySelectorAll('a').forEach(a=>a.classList.toggle('on',!!active&&a.hash==='#'+active.id));
}
addEventListener('scroll',progress,{passive:true});progress();

// Narrow diagrams reuse the same labels as the full schematic.
const circuit=$('#hw .card svg'),connections=document.createElement('div');
connections.className='connections';
const headings=circuit.querySelectorAll('.h');
for(const [i,line] of [...circuit.querySelectorAll('path.w')].entries()){
  if(i===0||i===5){
    const h=document.createElement('strong');
    h.textContent=i===0?headings[1].textContent+' → '+headings[0].textContent:headings[0].textContent+' → '+headings[2].textContent;
    connections.append(h);
  }
  const pair=document.createElement('div'),right=line.previousElementSibling;
  pair.append(right.previousElementSibling.textContent,document.createElement('i'),right.textContent);
  pair.style.setProperty('--wire',line.getAttribute('stroke'));connections.append(pair);
}
circuit.after(connections);
const pathList=document.createElement('ol');
pathList.className='compact-path';
for(const box of document.querySelectorAll('#pr-svg .bx')){
  const item=document.createElement('li');
  item.className='stg';item.dataset.k=box.dataset.k;
  item.textContent=Array.from(box.querySelectorAll('text'),e=>e.textContent).join(' ');
  pathList.append(item);
}
$('#pr-svg').after(pathList);
for(const table of document.querySelectorAll('table')){
  const headers=[...table.rows[0].cells].map(cell=>cell.textContent);
  if(headers.length<3)continue;
  table.classList.add('stack');
  for(const row of [...table.rows].slice(1)){
    [...row.cells].forEach((cell,i)=>cell.dataset.label=headers[i]);
  }
}
