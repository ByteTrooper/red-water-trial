const meetingTimer=(()=>{
  const clock=$('#clock'),start=$('#start'),mini=$('#mini-clock');
  const presets=[...document.querySelectorAll('[data-min]')];
  let duration=300000,remaining=duration,deadline=0,interval=0,fromRequest=false;
  function display(){
    const seconds=Math.ceil(remaining/1000);
    const time=[Math.floor(seconds/60),seconds%60].map(n=>String(n).padStart(2,'0')).join(':');
    const status=deadline?'Running':!remaining?'Time is up':remaining<duration?'Paused':'Ready';
    if(clock.textContent!==time)clock.textContent=time;
    if($('#timer-label').textContent!==status)$('#timer-label').textContent=status;
    $('#ring').style.strokeDashoffset=1-remaining/duration;
    start.textContent=deadline?'Pause':!remaining?'Restart':remaining<duration?'Resume':'Start timer';
    mini.hidden=!deadline&&remaining===duration;
    mini.textContent=!remaining?'Time is up':time;
    mini.title=status+' · Meeting timer';
    presets.forEach(b=>{
      b.disabled=!!deadline||remaining>0&&remaining<duration;
      b.setAttribute('aria-pressed',Number(b.dataset.min)*60000===duration);
    });
    $('#confirmed').hidden=!fromRequest;
    $('#undo-timer').hidden=!fromRequest;
    if(deadline||remaining>0&&remaining<duration){
      $('#confirmed').hidden=false;
    }
  }
  function tick(){
    if(!deadline)return;
    remaining=Math.max(0,deadline-Date.now());
    if(!remaining){
      stop();
      if(fromRequest)window.dispatchEvent(new Event('timerfinished'));
      fromRequest=false;
    }
    display();
  }
  function stop(){
    clearInterval(interval);
    deadline=0;
  }
  function reset(){
    stop();
    remaining=duration;
    const notify=fromRequest;
    fromRequest=false;
    display();
    if(notify)window.dispatchEvent(new Event('timerreset'));
  }
  function run(){
    if(!remaining)remaining=duration;
    deadline=Date.now()+remaining;
    interval=setInterval(tick,250);
    display();
  }
  start.onclick=()=>{
    if(deadline){tick();stop();display()}
    else run();
  };
  $('#timer-reset').onclick=reset;
  presets.forEach(b=>b.onclick=()=>{duration=Number(b.dataset.min)*60000;reset()});
  document.addEventListener('visibilitychange',tick);
  display();
  return {
    propose(){
      tick();
      if(deadline||remaining>0&&remaining<duration)return false;
      duration=remaining=300000;fromRequest=true;run();
      return true;
    },
    undo(){if(fromRequest)reset()}
  };
})();

(()=>{
  const input=$('#memo'),form=$('#entry'),list=$('#entries'),feedback=$('#feedback');
  const kinds=['Decision','Action','Question'];
  let notes=[],editing=null,sequence=0,history=[];
  function checkpoint(){
    history.push(notes.map(note=>({...note})));
    if(history.length>30)history.shift();
  }
  function button(text,fn){
    const b=document.createElement('button');
    b.type='button';b.textContent=text;b.onclick=fn;return b;
  }
  function finishEdit(){
    editing=null;input.value='';$('#save').textContent='Add';$('#cancel-edit').hidden=true;form.onchange();
  }
  function draw(message){
    list.replaceChildren();
    for(const note of notes){
      const row=document.createElement('div'),kind=document.createElement('small'),body=document.createElement('span');
      kind.textContent=note.kind;body.textContent=note.text;
      row.append(kind,body,button('Edit',()=>{
        form.elements.kind.value=note.kind;
        editing=note.id;input.value=note.text;input.focus();
        $('#save').textContent='Save';$('#cancel-edit').hidden=false;form.onchange();
      }),button('Delete',()=>{
        checkpoint();
        notes=notes.filter(n=>n.id!==note.id);
        if(editing===note.id)finishEdit();
        draw('Note deleted. Undo to restore it.');
      }));
      list.append(row);
    }
    $('#blank').hidden=notes.length>0;
    $('#recap').disabled=!notes.length;
    $('#clear').disabled=!notes.length&&!history.length;
    $('#undo-note').disabled=!history.length;
    feedback.textContent=message;
  }
  form.onchange=()=>{
    input.placeholder=['What did you decide?','Who will do what?','What’s still open?'][kinds.indexOf(form.elements.kind.value)];
  };
  $('#cancel-edit').onclick=()=>{finishEdit();input.focus()};
  form.onsubmit=e=>{
    e.preventDefault();
    const text=input.value.trim();
    if(!text){input.focus();feedback.textContent='Type a note first.';return}
    checkpoint();
    const note={kind:form.elements.kind.value,text,id:editing??++sequence};
    if(editing===null)notes.push(note);
    else notes=notes.map(n=>n.id===editing?note:n);
    finishEdit();draw('Saved in this tab.');list.scrollTop=list.scrollHeight;input.focus();
  };
  $('#undo-note').onclick=()=>{
    if(!history.length)return;
    notes=history.pop();finishEdit();draw('Last change undone.');
  };
  $('#privacy').onclick=e=>{
    const hide=!$('#notebook').hidden;
    $('#notebook').hidden=hide;
    $('#hidden-note').hidden=!hide;
    e.currentTarget.setAttribute('aria-pressed',hide);
    e.currentTarget.textContent=hide?'Show notes':'Hide notes';
  };
  $('#clear').onclick=()=>{
    if(!confirm('Erase these notes and undo history from this tab?'))return;
    notes=[];history=[];finishEdit();draw('Notes cleared.');
  };
  $('#recap').onclick=()=>{
    const lines=['Red Water · Meeting recap'];
    kinds.forEach((kind,i)=>{
      const group=notes.filter(n=>n.kind===kind);
      if(group.length)lines.push('',['Decisions','Action items','Open questions'][i],...group.map(n=>'• '+n.text));
    });
    const link=document.createElement('a');
    link.href=URL.createObjectURL(new Blob([lines.join('\n')],{type:'text/plain;charset=utf-8'}));
    link.download='red-water-recap.txt';link.click();
    setTimeout(()=>URL.revokeObjectURL(link.href),5000);
    feedback.textContent='Recap prepared from saved notes.';
  };
})();

(()=>{
  const start=$('#mic-start'),stop=$('#mic-stop'),status=$('#mic-title'),advice=$('#advice');
  let session=null;
  function release(s){
    clearInterval(s.interval);
    s.stream?.getTracks().forEach(t=>t.stop());
    if(s.context&&s.context.state!=='closed')s.context.close().catch(()=>{});
  }
  function end(title,message){
    const s=session;session=null;
    if(s)release(s);
    status.textContent=title;advice.textContent=message;
    $('#countdown').textContent='';$('#meter').style.clipPath='inset(0 100% 0 0)';
    start.disabled=false;start.textContent='Check again';stop.hidden=true;
  }
  function cancel(){if(session)end('Mic off','Check stopped. No audio was saved.')}
  stop.onclick=cancel;
  document.addEventListener('visibilitychange',()=>{if(document.hidden)cancel()});
  window.addEventListener('pagehide',cancel);
  new IntersectionObserver(([entry])=>{if(!entry.isIntersecting)cancel()},{rootMargin:'-78px 0px 0px'}).observe($('#sound'));
  const db=power=>10*Math.log10(power);
  const level=({sum,n})=>sum&&n?db(sum/n):null;
  const fmt=value=>value===null?'—':value.toFixed(1)+' dBFS';
  start.onclick=async()=>{
    if(navigator.userActivation&&!navigator.userActivation.isActive){advice.textContent='Press the button to allow microphone access.';return}
    if(session)return;
    if(!navigator.mediaDevices?.getUserMedia||!window.AudioContext){
      end('Mic unavailable','Use a browser with microphone access on localhost.');return;
    }
    const s=session={};
    start.disabled=true;stop.hidden=false;status.textContent='Waiting for permission';
    advice.textContent='Allow microphone access to begin. Stay quiet at first.';
    $('#room').textContent=$('#voice').textContent='—';
    try{
      s.context=new AudioContext();
      await s.context.resume();
      if(session!==s)return;
      const stream=await navigator.mediaDevices.getUserMedia({audio:{
        echoCancellation:false,noiseSuppression:false,autoGainControl:false
      }});
      if(session!==s){stream.getTracks().forEach(t=>t.stop());return}
      s.stream=stream;
      stream.getTracks().forEach(t=>t.onended=()=>{if(session===s)cancel()});
      const analyser=s.context.createAnalyser();
      analyser.fftSize=2048;
      s.context.createMediaStreamSource(stream).connect(analyser);
      const samples=new Float32Array(analyser.fftSize),began=performance.now();
      const room={sum:0,n:0},speech={sum:0,n:0};
      let peak=0;
      status.textContent='Stay quiet';advice.textContent='Measuring the room. Wait for the speaking cue.';
      s.interval=setInterval(()=>{
        const elapsed=performance.now()-began;
        const quiet=elapsed<3000;
        if(elapsed>=8000){
          const a=level(room),b=level(speech);
          const delta=a===null||b===null?null:b-a;
          const result=delta===null?'No usable signal in one or both parts. Check your input and try again.':
            'Speaking level '+Math.abs(delta).toFixed(1)+' dB '+(delta>=0?'above':'below')+' the room level. '+
            (peak>=.99?'Near full scale. Lower mic gain and retry.':delta<6?'Try moving closer or reducing background noise.':'Try the same phrase from another seat.');
          end('Mic off · check complete',result);return;
        }
        if(!quiet&&speech.n===0){
          status.textContent='Speak now';
          advice.textContent='Say “Red Water, what did we decide?” at your usual volume.';
        }
        $('#countdown').textContent=Math.ceil(((quiet?3000:8000)-elapsed)/1000)+'s';
        analyser.getFloatTimeDomainData(samples);
        let power=0;
        for(const x of samples){power+=x*x;peak=Math.max(peak,Math.abs(x))}
        power/=samples.length;
        const phase=quiet?room:speech;
        phase.sum+=power;phase.n++;
        $(quiet?'#room':'#voice').textContent=fmt(level(phase));
        const reading=motion.matches?level(phase):db(power);
        const percent=Math.max(0,Math.min(100,((reading??-72)+72)*100/72));
        $('#meter').style.clipPath='inset(0 '+(100-percent)+'% 0 0)';
      },50);
    }catch(error){
      if(session===s)end('Mic off',error.name==='NotAllowedError'?'Permission was not granted. You can retry after changing site permissions.':'Could not read the mic. Check your input device and retry.');
    }
  };
})();

for(const button of document.querySelectorAll('[data-room]')){
  button.onclick=()=>{
    for(const option of document.querySelectorAll('[data-room]'))option.setAttribute('aria-pressed',button===option);
    for(const row of document.querySelectorAll('#echo [data-setup]')){
      row.hidden=button.dataset.room!=='all'&&row.dataset.setup!==button.dataset.room;
    }
  };
}

// Keep the engineering notes addressable from the index and shared links.
for(const section of sections.slice(sections.indexOf($('#test')),sections.indexOf($('#hw')))){
  const title=section.querySelector('h2');
  const toggle=document.createElement('button');
  toggle.textContent=title.textContent;
  title.replaceChildren(toggle);
  section.classList.add('chapter');
  function expand(on){
    toggle.setAttribute('aria-expanded',on);
    section.classList.toggle('collapsed',!on);
    progress();
  }
  toggle.onclick=()=>expand(section.classList.contains('collapsed'));
  const link=menu.querySelector('a[href="#'+section.id+'"]');
  link?.addEventListener('click',()=>expand(true));
  window.addEventListener('hashchange',()=>{if(location.hash==='#'+section.id)expand(true)});
  expand(location.hash==='#'+section.id);
}
