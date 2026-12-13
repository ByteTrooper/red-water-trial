// Virtual prototype: wired 3D model + 2D schematic + scripted state machine. Timings are illustrative.
(function(){
const V=(a,b,c)=>new THREE.Vector3(a,b,c);
const NETS={
 mic:{c:0xf5b84b,pts:[[13,12,7],[13,12,14],[33,9,19],[47,9,28],[50,9,46],[44,9,59],[23,10,61],[16,10,55],[16,10,42]],lab:'I2S mic in'},
 out:{c:0x3ecf8e,pts:[[-12,0,44],[-10,-5,51],[-10,-15,48],[-9,-20,35],[1,-20,24],[14,-17,17],[14,-17,5]],lab:'I2S audio out'},
 spk:{c:0xc9d1dc,pts:[[8,-12,5],[8,-12,10],[3,-13,13],[-14,-13,13],[-22,-11,12],[-22,-9,8]],lab:'Speaker +/−'},
 pwr:{c:0xff694d,pts:[[-73,-14,18],[-64,-14,18],[-54,-12,23],[-52,-5,40],[-46,-6,44],[-29,-6,44],[-29,0,44]],lab:'5V USB-C'}
};
const STAGES={idle:['aec','wake'],wake:['wake'],listening:['aec','wake','stt'],thinking:['stt','brain'],speaking:['brain','tts','aec','barge'],interrupted:['barge','aec','wake'],reject:['aec','wake']};
for(const [state,stages] of Object.entries(STAGES)){
  if(state!=='thinking')stages.push('mic');
  if(state==='speaking')stages.push('amp','speaker');
}
STAGES.confirm=['brain'];
const LEVEL={confirm:{mic:0,out:0,spk:0,pwr:.3},idle:{mic:.25,out:0,spk:0,pwr:.3},wake:{mic:1,out:0,spk:0,pwr:.4},listening:{mic:1,out:0,spk:0,pwr:.4},thinking:{mic:.1,out:0,spk:0,pwr:.8},
 speaking:{mic:.35,out:1,spk:1,pwr:.9},interrupted:{mic:1,out:0,spk:0,pwr:.5},reject:{mic:1,out:0,spk:0,pwr:.3}};
const LED={confirm:0xffb851,idle:0x919793,wake:0x5aa9ff,listening:0x3ecf8e,thinking:0xf5b84b,speaking:0xff5a4d,interrupted:0xb06bff,reject:0xff6b6b};
const NAME={confirm:'Confirm timer',idle:'Asleep',wake:'Wake word matched',listening:'Listening',thinking:'Thinking',speaking:'Speaking',interrupted:'Barge-in: stopped',reject:'Noise rejected'};
const SC={
 ask:[[0,'wake','“Red Water” opens the wake gate.'],[900,'listening','Transcribing your question locally.'],[2600,'thinking','The rules engine picks a reply.'],[3800,'speaking','The microphone stays open while the reply plays.'],[7200,'idle','Reply complete. Waiting for “Red Water”.']],
 over:[[0,'wake','“Red Water” opens the wake gate.'],[900,'listening','capturing the question'],[2400,'thinking','reply chosen'],[3400,'speaking','TTS plays, long answer'],[5400,'interrupted','Your voice cuts the reply short. The microphone stays open.'],[6600,'listening','capturing the new request'],[8000,'thinking','reply chosen'],[9000,'speaking','short answer plays'],[11600,'idle','done']],
 noise:[[0,'reject','The sound doesn’t match the wake phrase. The speaker stays quiet.'],[2200,'idle','No reply. The laptop simulation recorded 0 false wakes in 672 trials.']],
 act:[[0,'wake','“Red Water, set a timer for five minutes.”'],[800,'thinking','Preparing a timer in this browser.'],[1750,'speaking','Start a five-minute timer in this tab?'],[2600,'confirm','Start a five-minute countdown in this tab?']]};
const $=s=>document.querySelector(s);
let st='idle',timers=[],t0=0,started=false;
const lev={mic:0,out:0,spk:0,pwr:0};
const log=(m)=>{const l=$('#pr-log');const d=document.createElement('div');const stamp=document.createElement('b');stamp.textContent='+'+((performance.now()-t0)/1000).toFixed(1)+'s';d.append(stamp,m);l.prepend(d);while(l.children.length>7)l.lastChild.remove()};
function setState(s,msg,step=0){
  NAME.confirm=$('#simulation').hidden?'Confirm action':'Confirm timer';
  st=s;
  $('#proto').style.setProperty('--signal','#'+LED[s].toString(16).padStart(6,'0'));
  $('#pr-state').textContent=NAME[s];
  $('#pr-state').dataset.s=s;
  $('#pr-msg').textContent=msg;
  if(t0)log(NAME[s]+' · '+msg);
  $('#pr-log').scrollTop=0;
  document.querySelectorAll('.timeline i').forEach((e,i)=>e.classList.toggle('lit',i<=step));
  document.querySelectorAll('#proto .stg').forEach(e=>e.classList.toggle('on',STAGES[s].includes(e.dataset.k)));
  document.querySelectorAll('#pr-svg .gate').forEach(e=>e.classList.toggle('rej',s==='reject'));
  wires2d();
  requestScope();
  proto?.request();
}
function settle(message){
  $('#approval').hidden=true;
  setState('idle',message,SC.act.length);
}
$('#approve').onclick=()=>{
  settle(meetingTimer.propose()?'Timer started. You can undo it or open Meeting mode.':'A timer is already active. Reset it in Meeting mode to replace it.');
};
$('#decline').onclick=()=>settle('Request declined. No timer was started.');
$('#undo-timer').onclick=()=>meetingTimer.undo();
window.addEventListener('timerreset',()=>{
  if($('#approval').hidden&&$('.sel')?.dataset.sc==='act')settle('Timer cancelled.');
});
window.addEventListener('timerfinished',()=>{
  if($('#approval').hidden&&$('.sel')?.dataset.sc==='act')settle('Time is up.');
});
function run(name){
  $('#approval').hidden=true;
  timers.forEach(clearTimeout);timers=[];t0=performance.now();
  $('#pr-log').replaceChildren();mA.fill(0);sA.fill(0);
  $('.timeline').innerHTML='<i></i>'.repeat(SC[name].length);
  document.querySelectorAll('#pr-btns button').forEach(b=>{
    b.classList.toggle('sel',b.dataset.sc===name);
    b.setAttribute('aria-pressed',b.dataset.sc===name);
  });
  SC[name].forEach(([ms,s,m],i)=>timers.push(setTimeout(()=>{
    setState(s,m,i);
    if(name==='act'&&i===SC.act.length-1)$('#approval').hidden=false;
  },ms)));
}
function wires2d(){
  for(const k in NETS)document.querySelectorAll('#pr-svg .w-'+k).forEach(e=>{
    e.style.opacity=.32+.68*LEVEL[st][k];e.classList.toggle('on',LEVEL[st][k]>.15);
  });
}
// scope
const SN=300,mA=new Float32Array(SN),sA=new Float32Array(SN);let ph=0;
function scope(dt){const cv=$('#pr-scope');if(!cv)return;const c=cv.getContext('2d'),W=cv.width,H=cv.height;
 const speech=st==='listening'||st==='wake'||st==='interrupted'||st==='reject';
 for(let j=0;j<Math.max(1,Math.round(dt*165));j++){
 ph+=1.3;
 let m=(Math.random()-.5)*.06+(speech?Math.sin(ph*.9)*Math.abs(Math.sin(ph*.11))*.8*(Math.random()*.5+.5):0)+(st==='speaking'?Math.sin(ph*.6)*.14:0);
 let s=st==='speaking'?Math.sin(ph*.6)*(.5+.4*Math.sin(ph*.13)):0;
 mA.copyWithin(0,1);sA.copyWithin(0,1);mA[SN-1]=$('#simulation').hidden?Math.min(1,liveLevel*10)*Math.sin(ph):m;sA[SN-1]=s;}
 if(motion.matches){
   for(let i=0;i<SN;i++){
     mA[i]=speech?Math.sin(i*.6)*Math.sin(i*.08)*.6:0;
     sA[i]=st==='speaking'?Math.sin(i*.8)*Math.sin(i*.05)*.6:0;
   }
 }
 c.clearRect(0,0,W,H);c.font='15px ui-monospace,monospace';
 [[mA,'#f5b84b','mic · input level',H*.32],[sA,'#3ecf8e','speaker · activity',H*.82]].forEach(([a,col,lab,y])=>{c.strokeStyle='#535550';c.beginPath();c.moveTo(0,y);c.lineTo(W,y);c.stroke();
  c.strokeStyle=col;c.lineWidth=1.6;c.beginPath();for(let i=0;i<SN;i++){const x=i*W/(SN-1),yy=y-a[i]*H*.18;i?c.lineTo(x,yy):c.moveTo(x,yy)}c.stroke();c.fillStyle=col;c.fillText(lab,8,y-H*.19)})}
// On phones the scope and assembly can scroll out of view independently.
let scopeVisible=false,scopeFrame=0,lastTrace=0;
function requestScope(){
  if(!scopeVisible||scopeFrame||document.hidden)return;
  scopeFrame=requestAnimationFrame(now=>{
    scopeFrame=0;
    if(!scopeVisible)return;
    scope(Math.min(.08,(now-lastTrace)/1000));
    lastTrace=now;
    if(!motion.matches)requestScope();
  });
}
new IntersectionObserver(([entry])=>{
  scopeVisible=entry.isIntersecting;
  requestScope();
}).observe($('#pr-scope'));
motion.addEventListener('change',requestScope);
document.addEventListener('visibilitychange',requestScope);
const glowMap=new THREE.CanvasTexture(paint(64,64,ctx=>{
  const g=ctx.createRadialGradient(32,32,0,32,32,32);
  g.addColorStop(0,'white');g.addColorStop(.27,'rgba(255,255,255,.45)');g.addColorStop(1,'rgba(255,255,255,0)');
  ctx.fillStyle=g;ctx.fillRect(0,0,64,64);
}));
function halo(parent,c,size){
  const sprite=new THREE.Sprite(new THREE.SpriteMaterial({map:glowMap,color:rgb(c),
    blending:THREE.AdditiveBlending,transparent:true,depthWrite:false}));
  sprite.scale.set(size,size,1);parent.add(sprite);return sprite;
}
function build(root,m){
  piModel(root,m);
  m.body.material.opacity=.12;
  m.pi.position.set(0,28,40);m.lid.position.set(0,28,16);
  m.shelf.position.set(0,28,11);
  m.shelf.material.transparent=true;m.shelf.material.opacity=.45;m.shelf.material.depthWrite=false;
  shadow(root,144,104,0,0,-1);
  block(root,black,20,24,14,-84,-14,18,3);
  block(root,steel,2,11,5,-74,-14,18,.8);
  round(root,steel,3.3,2,1,-27,9);
  m.led=mount(root,new THREE.SphereGeometry(2.65,20,12),new THREE.MeshBasicMaterial(),1,-27,10);
  m.halo=halo(m.led,LED.idle,24);
  m.sound=halo(m.cone,0x35edac,34);
  for(const n of Object.values(NETS)){
    const path=n.pts.map(p=>V(...p));
    const cu=n.curve=new THREE.CatmullRomCurve3(path);
    n.tube=mount(root,new THREE.TubeGeometry(cu,72,1.08,10),material(n.c,.05,.4,{emissive:rgb(n.c)}),0,0,0);
    for(const end of [0,1]){
      const tangent=cu.getTangentAt(end).multiplyScalar(end?-1:1);
      for(const [distance,radius,len,mat] of [[.8,1.5,1.6,steel],[3,1.95,3.2,black],[5.4,1.4,1.8,black]]){
        const center=cu.getPointAt(end).addScaledVector(tangent,distance);
        const sleeve=mount(root,new THREE.CylinderGeometry(radius,radius,len,12),mat,...center.toArray());
        sleeve.quaternion.setFromUnitVectors(V(0,1,0),tangent);
      }
    }
    n.dots=[0,.5].map(offset=>{
      const dot=mount(root,new THREE.SphereGeometry(1.5,10,8),new THREE.MeshBasicMaterial({color:0xffffff}),0,0,0);
      dot.userData.offset=offset;halo(dot,n.c,10);return dot;
    });
  }
}
let proto,time=0;
const legend=document.createElement('div');legend.className='legend';
for(const {c,lab} of Object.values(NETS)){
  const label=document.createElement('span');
  label.style.setProperty('--wire','#'+c.toString(16));label.textContent=lab;legend.append(label);
}
$('#v-proto').after(legend);
proto=viewer('#v-proto',components,build,{angle:.32,phi:.98,span:134,width:179,center:V(-16,23,-12)},(cam,m,{dt})=>{
  const reduced=motion.matches;
  if(!reduced)time+=dt;
  for(const k in lev)lev[k]+=(LEVEL[st][k]-lev[k])*(reduced?1:1-Math.exp(-12*dt));
  const c=rgb(LED[st]);
  m.led.material.color.lerp(c,reduced?1:1-Math.exp(-12*dt));
  m.halo.material.color.copy(m.led.material.color);
  m.halo.material.opacity=st==='idle'?.1:reduced?.8:.72+.25*Math.sin(time*(st==='thinking'?9:4));
  m.sound.material.opacity=lev.spk*(reduced?.7:.6+.32*Math.sin(time*14));
  m.cone.position.z=6.4+(reduced?0:Math.sin(time*42)*.48*lev.spk);
  for(const k in NETS){
    const n=NETS[k],l=lev[k];n.tube.material.emissiveIntensity=.06+.5*l;
    n.dots.forEach(d=>{
      d.visible=l>.12;
      d.position.copy(n.curve.getPointAt((time*.62+d.userData.offset+.23)%1));
      d.scale.setScalar(.5+l*.65);
    });
  }
  return !reduced;
});
$('#pr-lid').onclick=e=>{
  const lid=proto.meshes.lid;lid.visible=!lid.visible;
  e.currentTarget.textContent=lid.visible?'Hide lid':'Show lid';
  proto.request();
};
if(proto)proto.meshes.lid.visible=false;else $('#pr-lid').hidden=true;
document.querySelectorAll('#pr-btns button').forEach(b=>b.onclick=()=>run(b.dataset.sc));
new IntersectionObserver(([entry])=>{
  $('#proto').classList.toggle('in-view',entry.isIntersecting);
}).observe($('#pr-svg'));
started=true;
window.signalView={
  reset(){
    timers.forEach(clearTimeout);timers=[];t0=performance.now();
    $('#pr-log').replaceChildren();$('.timeline').replaceChildren();
    $('#approval').hidden=true;mA.fill(0);sA.fill(0);
  },
  state:setState,log,run,
  sample(value){liveLevel=value}
};
let liveLevel=0;
setState('idle','Start the mic or type a message below.');
new IntersectionObserver(([entry])=>{

  if(entry.intersectionRatio>=.4&&!started&&!motion.matches&&!t0){started=true;run('ask')}
},{threshold:.4}).observe($('#v-proto'));
})();
