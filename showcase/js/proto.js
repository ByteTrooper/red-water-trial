// Virtual prototype: wired 3D model + 2D schematic + scripted state machine. Timings are illustrative.
(function(){
const V=(a,b,c)=>new THREE.Vector3(a,b,c);
const NETS={
 mic:{c:0xf5b84b,pts:[V(13,11,7),V(13,16,16),V(12,22,24),V(10,26,30)],lab:'I2S mic in'},
 out:{c:0x3ecf8e,pts:[V(-6,26,30),V(-4,20,20),V(2,-8,14),V(8,-18,9),V(15,-14.5,5.4)],lab:'I2S audio out'},
 spk:{c:0xc9d1dc,pts:[V(8,-14,4),V(-6,-16,5),V(-20,-10,9),V(-26,-6,9)],lab:'speaker +/-'},
 pwr:{c:0xff5a4d,pts:[V(-66,0,30),V(-52,0,30),V(-44,-2,29),V(-40,-10,29)],lab:'5V USB-C'}};
const STAGES={idle:['aec','wake'],wake:['wake'],listening:['aec','wake','stt'],thinking:['stt','brain'],speaking:['brain','tts','aec','barge'],interrupted:['barge','aec','wake'],reject:['aec','wake']};
const LEVEL={idle:{mic:.25,out:0,spk:0,pwr:.3},wake:{mic:1,out:0,spk:0,pwr:.4},listening:{mic:1,out:0,spk:0,pwr:.4},thinking:{mic:.1,out:0,spk:0,pwr:.8},
 speaking:{mic:.35,out:1,spk:1,pwr:.9},interrupted:{mic:1,out:0,spk:0,pwr:.5},reject:{mic:1,out:0,spk:0,pwr:.3}};
const LED={idle:0x2b3a4a,wake:0x5aa9ff,listening:0x3ecf8e,thinking:0xf5b84b,speaking:0xff5a4d,interrupted:0xb06bff,reject:0xff6b6b};
const NAME={idle:'Asleep',wake:'Wake word matched',listening:'Listening',thinking:'Thinking',speaking:'Speaking',interrupted:'Barge-in: stopped',reject:'Noise rejected'};
const SC={
 ask:[[0,'wake','wake word matched, gate opens'],[900,'listening','capturing the question (local STT)'],[2600,'thinking','transcript to the rules brain, reply chosen'],[3800,'speaking','TTS plays; echo canceller on, barge-in armed'],[7200,'idle','reply done, gate closes']],
 over:[[0,'wake','wake word matched, gate opens'],[900,'listening','capturing the question'],[2400,'thinking','reply chosen'],[3400,'speaking','TTS plays, long answer'],[5400,'interrupted','you talk over it: barge-in fires, TTS cut (~120 ms, tuned room)'],[6600,'listening','capturing the new request'],[8000,'thinking','reply chosen'],[9000,'speaking','short answer plays'],[11600,'idle','done']],
 noise:[[0,'reject','speech-like noise, wake score under threshold: gate stays shut'],[2200,'idle','still asleep (0 false wakes in 672 laptop trials)']],
 act:[[0,'wake','wake word matched'],[900,'listening','"set a timer for five minutes"'],[2500,'thinking','brain proposes an action, does not run it'],[3600,'speaking','asks: "Set a 5 minute timer, ok?"'],[6000,'listening','waits for yes or no'],[7300,'thinking','"yes" heard, action approved'],[8300,'speaking','confirms the timer is set'],[10600,'idle','done']]};
const $=s=>document.querySelector(s);
let st='idle',timers=[],t0=0,started=false;
const lev={mic:0,out:0,spk:0,pwr:0};
const log=(m)=>{const l=$('#pr-log');const d=document.createElement('div');d.innerHTML=`<b>+${((performance.now()-t0)/1000).toFixed(1)}s</b> ${m}`;l.prepend(d);while(l.children.length>7)l.lastChild.remove()};
function setState(s,msg){st=s;$('#pr-state').textContent=NAME[s];$('#pr-state').dataset.s=s;if(msg){$('#pr-msg').textContent=msg;log(NAME[s]+': '+msg)}
 document.querySelectorAll('#pr-svg .stg').forEach(e=>e.classList.toggle('on',STAGES[s].includes(e.dataset.k)));
 document.querySelectorAll('#pr-svg .gate').forEach(e=>e.classList.toggle('rej',s==='reject'))}
function run(name){timers.forEach(clearTimeout);timers=[];t0=performance.now();$('#pr-log').innerHTML='';
 document.querySelectorAll('#pr-btns button').forEach(b=>b.classList.toggle('sel',b.dataset.sc===name));
 SC[name].forEach(([ms,s,m])=>timers.push(setTimeout(()=>setState(s,m),ms)))}
// 2D wire activity
function wires2d(){['mic','out','spk','pwr'].forEach(k=>{const e=document.querySelector('#pr-svg .w-'+k);if(e){e.style.opacity=.25+.75*Math.min(1,lev[k]*1.2);e.classList.toggle('on',lev[k]>.15)}})}
// scope
const SN=300,mA=new Float32Array(SN),sA=new Float32Array(SN);let ph=0;
function scope(){const cv=$('#pr-scope');if(!cv)return;const c=cv.getContext('2d'),W=cv.width,H=cv.height;
 const speech=st==='listening'||st==='wake'||st==='interrupted'||st==='reject';ph+=.5;
 let m=(Math.random()-.5)*.06+(speech?Math.sin(ph*.9)*Math.abs(Math.sin(ph*.11))*.8*(Math.random()*.5+.5):0)+(st==='speaking'?Math.sin(ph*.6)*.14:0);
 let s=st==='speaking'?Math.sin(ph*.6)*(.5+.4*Math.sin(ph*.13)):0;
 mA.copyWithin(0,1);sA.copyWithin(0,1);mA[SN-1]=m;sA[SN-1]=s;
 c.clearRect(0,0,W,H);c.font='11px ui-monospace,monospace';
 [[mA,'#f5b84b','mic (what the Pi hears)',H*.27],[sA,'#3ecf8e','speaker (what it plays)',H*.74]].forEach(([a,col,lab,y])=>{c.strokeStyle='#2a313c';c.beginPath();c.moveTo(0,y);c.lineTo(W,y);c.stroke();
  c.strokeStyle=col;c.lineWidth=1.6;c.beginPath();for(let i=0;i<SN;i++){const x=i*W/(SN-1),yy=y-a[i]*H*.22;i?c.lineTo(x,yy):c.moveTo(x,yy)}c.stroke();c.fillStyle=col;c.fillText(lab,8,y-H*.2)})}
// 3D
let proto;
function build(root,meshes){piModel(root,meshes);
 meshes.shelf.material.opacity=.45;meshes.pi.traverse(o=>{if(o.material){o.material.transparent=true;o.material.opacity=.6}});meshes.shelf.material.transparent=true;meshes.shelf.material.depthWrite=false;
 const psu=new THREE.Mesh(new THREE.BoxGeometry(18,26,14),new THREE.MeshStandardMaterial({color:0x2b3340,roughness:.6}));psu.position.set(-74,0,30);root.add(psu);
 const led=new THREE.Mesh(new THREE.SphereGeometry(2.4,16,12),new THREE.MeshStandardMaterial({color:0x2b3a4a,emissive:0x2b3a4a,emissiveIntensity:1}));led.position.set(0,-24,33);root.add(led);meshes.led=led;
 meshes.pulses=[];
 for(const k in NETS){const n=NETS[k],cu=new THREE.CatmullRomCurve3(n.pts);n.curve=cu;
  const tube=new THREE.Mesh(new THREE.TubeGeometry(cu,48,1.3,8),new THREE.MeshStandardMaterial({color:n.c,emissive:n.c,emissiveIntensity:.2,roughness:.4,depthTest:false,transparent:true,opacity:.95}));root.add(tube);tube.renderOrder=5;n.tube=tube;
  n.dots=[0,1,2,3,4].map(i=>{const d=new THREE.Mesh(new THREE.SphereGeometry(2.4,10,8),new THREE.MeshBasicMaterial({color:n.c,depthTest:false}));d.userData.o=i/5;d.renderOrder=6;root.add(d);return d})}}
function labels(el){const L={};for(const k in NETS){const d=document.createElement('div');d.textContent=NETS[k].lab;d.style.cssText=`position:absolute;left:0;top:0;pointer-events:none;font:600 11px/1 ui-monospace,monospace;color:#e8ecf2;background:#0a0d12cc;border:1px solid #${NETS[k].c.toString(16).padStart(6,'0')};border-radius:999px;padding:3px 8px;white-space:nowrap`;el.appendChild(d);L[k]=d}return L}
function init(){
 const el=$('#v-proto');if(!el||started)return;started=true;el.style.position='relative';let L,last=performance.now(),tt=0;
 proto=viewer('#v-proto',[{k:'body',c:0xc8ccd4,o:.22},{k:'shelf',c:0x5aa9ff},{k:'lid',c:0xff5a4d,o:.5},
  {k:'speaker',c:0xb0b8c4,at:[-28,-1.5,2.4]},{k:'amp',c:0x3ecf8e,at:[6,-24,2.4]},{k:'mic',c:0xf5b84b,at:[6,4,2.4]}],build,1.2,(cam)=>{
  if(!proto)return;if(!L)L=labels(el);const now=performance.now(),dt=Math.min(.05,(now-last)/1000);last=now;tt+=dt;
  const tg=LEVEL[st];for(const k in lev)lev[k]+=(tg[k]-lev[k])*.12;
  const m=proto.meshes;m.led.material.color.setHex(LED[st]);m.led.material.emissive.setHex(LED[st]);m.led.material.emissiveIntensity=.6+.6*Math.sin(tt*(st==='thinking'?9:4));
  m.speaker.position.z=2.4+(st==='speaking'?Math.sin(tt*60)*.35*lev.spk:0);
  const W=el.clientWidth,H=el.clientHeight;
  for(const k in NETS){const n=NETS[k],l=lev[k];n.tube.material.emissiveIntensity=.15+.9*l;
   n.dots.forEach(d=>{const u=(tt*(.25+.9*l)+d.userData.o)%1;d.position.copy(n.curve.getPoint(u));d.visible=l>.12;d.scale.setScalar(.6+l*.7)});
   const p=n.curve.getPoint(.5).clone();m.led.parent.localToWorld(p);p.project(cam);const oy={mic:-34,out:-6,spk:22,pwr:-6}[k];L[k].style.opacity=p.z<1?1:0;L[k].style.transform=`translate(${(p.x*.5+.5)*W+8}px,${(-p.y*.5+.5)*H+oy}px)`}
  wires2d();scope()});
 const lid=proto.meshes.lid;lid.visible=false;
 $('#pr-lid').onclick=e=>{lid.visible=!lid.visible;e.target.textContent=lid.visible?'Hide lid':'Show lid'};
}
document.querySelectorAll('#pr-btns button').forEach(b=>b.onclick=()=>run(b.dataset.sc));
init();
// autoplay once when it scrolls into view
new IntersectionObserver((e,o)=>{if(e[0].isIntersecting){o.disconnect();run('ask')}},{threshold:.35}).observe($('#proto'));
setState('idle','powered on, listening for the wake word');
})();
