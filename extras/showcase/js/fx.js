// Scroll progress, nav highlight, reveal-on-scroll, KPI count-up.
(function(){
const rm=matchMedia('(prefers-reduced-motion:reduce)').matches;
const bar=document.createElement('div');bar.id='pbar';document.body.appendChild(bar);
addEventListener('scroll',()=>{const h=document.documentElement;bar.style.width=(h.scrollTop/(h.scrollHeight-h.clientHeight)*100)+'%'},{passive:true});
const links=[...document.querySelectorAll('nav a')],by={};links.forEach(a=>by[a.hash.slice(1)]=a);
const so=new IntersectionObserver(es=>es.forEach(e=>{if(e.isIntersecting){links.forEach(a=>a.classList.remove('on'));by[e.target.id]&&by[e.target.id].classList.add('on')}}),{rootMargin:'-40% 0px -55% 0px'});
document.querySelectorAll('main section, section[id]').forEach(s=>so.observe(s));
// numbered eyebrows for sections that lack one
document.querySelectorAll('section[id]').forEach((s,i)=>{if(!s.querySelector('.eb')){const h=s.querySelector('h2');if(h){const d=document.createElement('div');d.className='eb';d.textContent=String(i).padStart(2,'0')+' · '+(by[s.id]?by[s.id].textContent:s.id);s.insertBefore(d,h)}}});
const ro=new IntersectionObserver((es,o)=>es.forEach(e=>{if(e.isIntersecting){e.target.classList.add('in');o.unobserve(e.target)}}),{threshold:.08});
document.querySelectorAll('.card,.step,.tw,.g2>*,.g3>*,.g4>*').forEach(e=>{if(!rm){e.classList.add('rv');ro.observe(e)}});
// KPI count-up (keeps the suffix text)
if(!rm)document.querySelectorAll('.kpis div').forEach(d=>{const t=d.firstChild;const m=t&&t.textContent.match(/^([~]?)([\d,.]+)(.*)$/);if(!m)return;const to=parseFloat(m[2].replace(/,/g,'')),dec=(m[2].split('.')[1]||'').length,t0=performance.now();
 (function f(n){const k=Math.min(1,(n-t0)/1200),v=to*(1-Math.pow(1-k,3));t.textContent=m[1]+v.toLocaleString('en',{minimumFractionDigits:dec,maximumFractionDigits:dec})+m[3];k<1&&requestAnimationFrame(f)})(t0)});
})();
