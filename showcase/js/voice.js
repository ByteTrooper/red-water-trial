(()=>{
  const ui=window.signalView;
  const inspection=window.turnReview;
  const mode=$('meta[name=redwater-runtime]')?.content,review=mode==='review';
  const loopback=['127.0.0.1','localhost','[::1]'].includes(location.hostname);
  const params=new URLSearchParams(location.search);
  const port=(name,fallback)=>{
    const value=params.get(name);
    return /^\d{1,5}$/.test(value)&&Number(value)>0&&Number(value)<65536?value:fallback;
  };
  const svc=port('svc','8766'),helper=port('tts','8792');
  const url=mode?(location.protocol==='https:'?'wss://':'ws://')+location.host+'/ws':
    loopback?'ws://127.0.0.1:'+svc+'/ws':null;
  const engineNames={rules:'Rules',ollama:'Ollama',hosted:'Hosted API'};
  const phases={off:'Mic off',connecting:'Connecting',permission:'Allow microphone',idle:'Asleep · say “Red Water”',
    listening:'Listening',transcribing:'Transcribing',thinking:'Thinking',speaking:'Speaking',
    interrupted:'Interrupted',approval:'Check the task',disconnected:'Disconnected',retrying:'Reconnecting'};
  let socket,connecting,stream,worklet,context,micSource,player,synth,request,idleTimer,startTimer;
  let cid=crypto.randomUUID(),epoch=0,generation=0,playing=false,speaking=false,quiet=0,count=0,lead=[];
  let pending,executed,turns=[],source='',lastEnd=0,lastVoice=0,adaptive=false,clips=false;
  let upload=0,busy=false,waitingClip=false,clipTimer,selected='rules',confirmed,info,infoRun=0;
  let serverNotes=false,previousRequest='',editPending=false,ready=false,speechOK=true;
  const examples=[...document.querySelectorAll('.examples button')];
  const meter=$('#input-meter');
  const bars=Array.from({length:30},()=>meter.appendChild(document.createElement('i')));
  const reduced=matchMedia('(prefers-reduced-motion:reduce)');
  let levels=[],meterVisible=false;
  new IntersectionObserver(([entry])=>{meterVisible=entry.isIntersecting}).observe(meter);
  function meterLevel(value){
    if(value===null){
      levels=[];meter.classList.remove('active');
      bars.forEach(b=>b.style.removeProperty('height'));return;
    }
    if(!meterVisible||reduced.matches)return;
    meter.classList.add('active');
    levels.unshift(Math.min(24,3+value*220));levels.length=Math.min(levels.length,bars.length);
    bars.forEach((bar,i)=>bar.style.height=(levels[i]||3)+'px');
  }
  function guide(step){
    examples.forEach((button,i)=>{
      button.classList.toggle('complete',i<step);
      if(i===step)button.setAttribute('aria-current','step');
      else button.removeAttribute('aria-current');
    });
  }
  let muted=false,noteGroups=new Map(),noteFilter='',noteText='';
  let noteDrafts=new Map(),notePlain='';
  const captureButton=$('#capture-toggle'),answerBox=$('#notes-answer');
  const questions=[...document.querySelectorAll('#ask-notes button')];
  let capturing=true,noteRequest='',answering=false;
  function dismissAnswer(){
    noteRequest='';answering=false;
    if(answerBox){
      answerBox.hidden=true;
      answerBox.querySelector('strong').textContent=answerBox.querySelector('p').textContent='';
    }
    for(const button of questions)button.removeAttribute('aria-pressed');
  }
  function answer(text,voice=false){
    if(!answerBox||answerBox.hidden)return;
    answerBox.querySelector('p').textContent=text;$('#answer-stop').hidden=!voice;
    noteRequest='';answering=false;
  }
  function showCapture(enabled){
    capturing=enabled;
    if(!captureButton)return;
    captureButton.disabled=false;
    captureButton.setAttribute('aria-pressed',enabled);
    captureButton.querySelector('span').textContent=enabled?'Notes on':'Notes paused';
    $('#notes-help').textContent=enabled?
      'The recap groups meeting excerpts by decision, follow-up, question and risk. Check names and dates against what you heard.':
      'Notes paused. Earlier notes are still available. New speech stays in the conversation and is excluded from recaps.';
    renderEngine();
  }
  if(captureButton)captureButton.onclick=()=>{
    if(ready){
      captureButton.disabled=send('capture',{enabled:!capturing});
    }else if(!connecting){
      showCapture(!capturing);
    }
  };
  function resetNotes(){
    noteDrafts.clear();notePlain='';
    dismissAnswer();$('#make-recap').textContent='Build recap';
    noteGroups=new Map();noteFilter=noteText='';
    $('#note-browser').hidden=$('#ask-notes').hidden=$('#save-notes').hidden=true;
    $('#note-search').value='';$('#note-filters').replaceChildren();
    $('#insights').replaceChildren();$('#copy-status').textContent='';$('#copy-notes').hidden=true;
  }
  const status=text=>$('#local-message').textContent=text;
  const phase=name=>{
    const item=$('#voice-phase');
    item.dataset.s=name;item.textContent=phases[name];
    $('#retry-conn').hidden=name!=='disconnected';
  };
  function connection(state){
    const item=$('#connection');
    item.dataset.state=state;
    item.textContent={idle:'Connects on first use',connecting:'Connecting…',offline:'Service offline',
      online:review?'Review server online':'Voice service online'}[state];
  }
  function send(type,fields={}){
    if(socket?.readyState!==WebSocket.OPEN)return false;
    socket.send(JSON.stringify({type,t:performance.now(),...fields}));return true;
  }
  function chat(who,text,tag){
    if(!text)return;
    const line=document.createElement('p');line.className='chat-line '+who;
    const label=document.createElement('b');label.textContent=who==='assistant'?'Red Water':'You';
    const body=document.createElement('span');body.textContent=text;
    if(tag){const t=document.createElement('small');t.className='engine-tag';t.textContent=tag;body.append(t)}
    line.append(label,body);
    const log=$('#chat-log');log.append(line);
    while(log.children.length>24)log.firstElementChild.remove();
    log.scrollTop=log.scrollHeight;
  }
  function remember(text,question=false){
    if(capturing&&!question){
      turns.push(text);if(turns.length>200)turns.shift();
      if(noteGroups.size){
        $('#make-recap').textContent='Refresh recap';
        $('#copy-status').textContent='New speech since this recap. Refresh to include it.';
      }
    }
    chat('user',text);ui.log('You · '+text);
  }
  function actions(){
    $('#voice-actions').hidden=!pending&&!executed;
    $('#accept-action').hidden=$('#edit-action').hidden=$('#reject-action').hidden=!pending;
    $('#reverse-action').hidden=!executed||!!pending;
    $('#action-state').textContent=pending?'Check the owner and task · awaiting approval':'Mock task added';
    $('#action-summary').textContent=(pending||executed)?.summary||'';
    $('#voice-actions').querySelectorAll('button').forEach(b=>b.disabled=!ready||busy);
  }
  const ms=value=>Number.isFinite(value)?(value<1?'<1 ms':Math.round(value)+' ms'):'—';
  function newTurn(kind='',at=0){
    inspection?.begin(kind);
    source=kind;lastEnd=at;$('#timing').hidden=!kind;
    $('#stages').hidden=$('#engine-fallback').hidden=true;
    $('#play-label').textContent=({text:'Send to playback',clip:'Upload end to playback',mic:'Speech end to playback'})[kind]||'Playback start';
    $('#reply-latency').textContent=$('#turn-ms').textContent=kind?'…':'—';
    $('#turn-note').textContent=kind?'Waiting for the voice service.':'The next reply will show its timing here.';
  }
  function silent(note,reason='No match'){
    inspection?.finish({},reason);
    lastEnd=0;$('#reply-latency').textContent='No reply';$('#turn-ms').textContent='—';
    $('#stages').hidden=true;$('#turn-note').textContent=note;
  }
  function timing(e){
    inspection?.heard(e);inspection?.finish(e);
    $('#turn-ms').textContent=ms(e.total_ms);
    $('#turn-note').textContent='Server time starts at final decode or text receipt. Playback uses the browser callback. Stages can overlap.';
    $('#ms-pause').textContent=ms(e.endpoint_ms);$('#ms-decode').textContent=ms(e.stt_ms);
    $('#ms-brain').textContent=ms(e.brain_ms);$('#ms-tts').textContent=ms(e.tts_ms);
    if(e.text_only){
      $('#turn-note').textContent='Text only. The server skipped voice synthesis.';
      $('#ms-tts').textContent='Off';
    }
    $('#stages').hidden=false;
  }
  function stopAudio(){
    epoch++;clearTimeout(idleTimer);clearTimeout(startTimer);
    request?.abort();request=null;
    if(player){player.onended=null;player.stop();player=null}
    if(synth){synth.onstart=synth.onend=synth.onerror=null;speechSynthesis.cancel();synth=null}
    playing=false;$('#silence').disabled=true;
    if(answerBox)$('#answer-stop').hidden=true;
  }
  function idleSoon(){
    clearTimeout(idleTimer);
    idleTimer=setTimeout(()=>{
      if(!speaking&&!pending&&!busy&&!playing){
        send('idle');ui.state('idle','Waiting for “Red Water”.');phase(stream?'idle':'off');
        status(stream?'Say “Red Water” to start again.':'Try a sample or type a new request.');
      }
    },8000);
  }
  function done(){
    stopAudio();send('speech_done');
    ui.state(pending?'confirm':'listening',pending?.summary||'Ready for a follow-up.');
    phase(pending?'approval':stream?'listening':'off');
    status(pending?'Check the name and task before approving.':executed?'Mock task added. Undo is available.':
      editPending?'Original cancelled. Correct the request below, then send it again.':'Reply finished. Ask a follow-up now or use “Red Water” later.');
    idleSoon();
  }
  function unlock(){
    if(!context||context.state==='closed')context=new AudioContext({sampleRate:16000});
    return context.resume();
  }
  async function say(text,encoded,tag,textOnly){
    text=text.replace(/\buser:\s*/gi,'');
    stopAudio();
    const current=epoch;
    chat('assistant',text,tag);
    if(answering)answer(text,!muted&&!textOnly);
    if(muted||textOnly){
      lastEnd=0;$('#reply-latency').textContent='Text only';
      done();return;
    }
    ui.state('speaking',text);phase('speaking');
    $('#silence').disabled=false;
    const failed=()=>{
      if(current!==epoch)return;
      inspection?.playback(null);
      $('#reply-latency').textContent='Text only';lastEnd=0;
      done();status('Audio unavailable. The reply is shown above.'+(pending?' Review the task below.':''));
    };
    const started=()=>{
      if(current!==epoch)return;
      clearTimeout(startTimer);
      if(context?.state!=='running'){failed();return}
      playing=true;
      status(pending?'Check the name and task before approving.':stream?
        'Talk over me with a new request, or say “Stop” for quiet.':'Press Stop reply to interrupt.');
      if(lastEnd){
        const elapsed=performance.now()-lastEnd;
        inspection?.playback(elapsed);
        $('#reply-latency').textContent=ms(elapsed);lastEnd=0;
      }
      send('first_audio');
    };
    try{
      let wav;
      if(encoded)wav=Uint8Array.from(atob(encoded),c=>c.charCodeAt(0)).buffer;
      else{
        const local=window.speechSynthesis?.getVoices().find(v=>v.localService&&/^en[-_]/i.test(v.lang));
        if(local){
          synth=new SpeechSynthesisUtterance(text);startTimer=setTimeout(failed,4000);
          synth.voice=local;synth.onstart=started;synth.onend=done;synth.onerror=failed;
          speechSynthesis.speak(synth);return;
        }
        if(mode||!loopback||(!params.has('tts')&&location.port!=='8791'))return failed();
        request=new AbortController();startTimer=setTimeout(()=>request?.abort(),6000);
        const r=await fetch('http://127.0.0.1:'+helper+'/say',{method:'POST',body:text,signal:request.signal});
        if(!r.ok)throw Error();
        wav=await r.arrayBuffer();
        if(current!==epoch)return;
        clearTimeout(startTimer);
      }
      const buffer=await context.decodeAudioData(wav);
      if(current!==epoch)return;
      player=context.createBufferSource();player.buffer=buffer;
      player.connect(context.destination);player.onended=done;
      if(worklet)player.connect(worklet,0,1);
      player.start();started();
    }catch{failed()}
  }
  const reasons={timeout:'timed out',model_missing:'model missing',unreachable:'engine unreachable',
    no_key:'no key configured',quota:'quota reached',auth:'authentication failed',error:'engine error'};
  function renderEngine(){
    const h=info?.engines?.hosted;
    const active=confirmed?.engine===selected?confirmed:null;
    const name=engineNames[selected];
    $('#engine-name').textContent=active&&!active.ready?'Rules fallback':name;
    $('#engine-ollama').hidden=selected!=='ollama';
    $('#engine-hosted').hidden=selected!=='hosted';
    $('#hosted-key').textContent=h?(h.configured?'Configured on the server.':'No server key configured.'):'Check the service settings.';
    let note='Rules run on the voice server. No external language provider.';
    if(selected!=='rules'){
      note=name+(active?(active.ready?' · ready. ':' · unavailable. Replies will use Rules. '):' · waiting for confirmation. ');
      note+=selected==='hosted'?'Requests and meeting context may go to '+(h?.provider||'the provider')+'.':
        'Requests and meeting context go to the configured Ollama host, which may be on the network.';
    }
    $('#engine-status').textContent=note;
    const captureInfo=capturing?(review?'The mic sends room speech to the review server before the wake phrase.':
      'Room speech can enter meeting notes before the wake phrase.'):
      'New speech stays out of recaps. The server still transcribes it and this tab shows it.';
    $('#privacy-line').textContent=captureInfo+(selected==='rules'?'':' '+note);
  }
  function engineSend(){
    if(!ready)return;
    const model=$('#ollama-model').value.trim().slice(0,80);
    send('brain',{engine:selected,...(selected==='ollama'&&model?{model}:{})});
  }
  async function loadBrain(){
    if(!mode||review)return;
    const run=++infoRun;
    try{
      const r=await fetch('/brain',{cache:'no-store'});
      if(!r.ok)throw Error();
      const value=await r.json();
      if(run===infoRun){info=value;renderEngine()}
    }catch{if(run===infoRun){info=null;renderEngine()}}
  }
  function tag(brain){
    if(!brain)return '';
    if(!brain.fallback_reason)return engineNames[brain.used]||'';
    $('#engine-fallback').hidden=false;
    $('#engine-fallback-text').textContent='This reply used Rules ('+(reasons[brain.fallback_reason]||'engine unavailable')+').';
    $('#voice-settings').open=true;
    return 'Rules fallback';
  }
  if(review){
    $('#review-banner').hidden=false;$('#engine').hidden=true;
    $('#engine-name').textContent='Rules';
  }
  document.querySelectorAll('input[name=engine]').forEach(r=>r.onchange=()=>{
    if(review)return;
    if(r.value==='hosted'&&!confirm('Send new requests and recent meeting context to the configured hosted provider? Audio stays on the voice server.')){
      document.querySelector('input[name=engine][value="'+selected+'"]').checked=true;return;
    }
    selected=r.value;confirmed=null;renderEngine();engineSend();
    if(selected!=='rules')loadBrain();
  });
  $('#engine-check').onclick=async()=>{
    $('#engine-status').textContent='Checking Ollama…';
    try{if(ready)engineSend();else await connect()}
    catch{$('#engine-status').textContent='Voice server unavailable. Retry the connection.'}
  };
  $('#ollama-model').onchange=()=>{confirmed=null;renderEngine();engineSend()};
  $('#hosted-link').onclick=()=>{$('#engine-setup').open=true};
  $('#engine-retry').onclick=()=>{if(previousRequest)submit(previousRequest)};

  function receive(e){
    switch(e.type){
      case 'capture':
        showCapture(e.enabled);
        status(capturing?'New meeting speech will appear in recaps.':'Notes paused. The conversation still works.');break;
      case 'listening_done':
        if(source!=='clip'){
          speaking=false;quiet=count=0;lead=[];$('#end-turn').disabled=true;
          newTurn('mic',e.t_ms??lastVoice);send('discard_audio');
        }
        phase('transcribing');status('Checking the recording…');break;
      case 'transcript':
        inspection?.heard(e);
        if(e.text){remember(e.text);previousRequest=e.text;phase('thinking');status('Checking what was said…')}
        break;
      case 'ignored':
        if(e.reason==='device is speaking'){
          silent('The previous reply is still playing.','Busy');break;
        }
        if(capturing&&previousRequest===examples[0].dataset.words)guide(1);
        silent(capturing?'No wake phrase. The words remain in the meeting context.':'Notes paused. This was left out of the recap.');
        status(!capturing?'Notes paused. Call “Red Water” to ask a question.':
          previousRequest===examples[0].dataset.words?'Decision heard. Choose “Ask for a recap” to hear it back.':'Stayed quiet. Say “Red Water” before your request or choose Wake manually.');
        ui.state('idle','Room speech. Waiting for “Red Water”.');phase(stream?'idle':'off');break;
      case 'no_speech':
        inspection?.heard(e);
        silent('No speech detected.','No speech');phase(stream?'idle':'off');
        status('No clear speech. Try a quieter place, lower the mic threshold or type below.');
        ui.state('idle','Waiting for “Red Water”.');break;
      case 'wake':
        if(e.reason==='button')newTurn();
        else inspection?.wake();
        if(e.awaiting_request)silent('Wake matched. Waiting for a request.','Matched');
        status(stream?'Awake. Say your request now.':'Awake. Type a request or turn on the mic.');
        ui.state('listening','Ready for a request.');phase('listening');idleSoon();break;
      case 'sleep':
        if(e.reason!=='voice')break;
        stopAudio();silent('Voice command · no reply requested.','Quiet');
        phase(stream?'idle':'off');ui.state('idle','Waiting for “Red Water”.');
        status('Quiet until called again.'+(pending?' Your proposed task is still waiting.':''));
        break;
      case 'thinking':
        answering=!!noteRequest&&noteRequest===e.text;
        clearTimeout(idleTimer);status('Preparing the reply…');
        ui.state('thinking',e.text);phase('thinking');break;
      case 'brain':
        if(e.engine===selected){confirmed=e;renderEngine()}
        break;
      case 'turn_timing':timing(e);break;
      case 'speak':
        if(previousRequest===examples[1].dataset.words&&turns.includes(examples[0].dataset.words))guide(2);
        say(e.text,e.audio,tag(e.brain),e.text_only);break;
      case 'stop':
        stopAudio();send('stop_ack');
        if(stream){speaking=true;quiet=count=0;lastVoice=performance.now();$('#end-turn').disabled=false}
        status('Reply stopped. Keep speaking.');ui.state('interrupted','Listening for your next request.');
        phase('interrupted');break;
      case 'tool_proposal':
        if(previousRequest===examples[2].dataset.words)guide(3);
        pending=e.action;actions();phase('approval');
        status('Check the name and task before approving.');ui.log('Approval required · '+pending.summary);break;
      case 'tool_result':
        if(e.actions){
          pending=e.actions.proposed;executed=e.actions.executed;
        }else{
          if(pending?.id===e.action.id)pending=null;
          if(e.action.state==='executed')executed=e.action;
          if(e.action.state==='undone')executed=null;
        }
        actions();ui.state('idle','Mock action · '+e.action.state);
        status(e.action.state==='executed'?'Mock task added. Undo is available.':
          e.action.state==='undone'?'Task undone.':'Original proposal cancelled.');break;
      case 'recap':renderNotes(new Map(Object.entries(e.groups)),e.drafts);break;
      case 'clip_done':endUpload();break;
      case 'error':
        if(noteRequest)answer('Unable to answer. Try again.');
        if(busy)endUpload();
        actions();newTurn();phase(stream?'idle':'off');status('The service could not finish that request. Try again or type below.');break;
    }
  }
  function connect(){
    if(connecting)return connecting;
    if(!url){
      phase('disconnected');status('Open the combined preview to use live voice, or try Guided simulation.');
      return Promise.reject(Error('No voice service'));
    }
    const ws=socket=new WebSocket(url);
    connection('connecting');
    connecting=new Promise((resolve,reject)=>{
      let reason='';
      const timer=setTimeout(()=>ws.close(),12000);
      if(captureButton)captureButton.disabled=true;
      ws.onopen=()=>{
        if(socket===ws)send('hello',{mode:'after',persona:'secretary',client_id:cid,engine:'rules',text_only:muted,capture_notes:capturing});
      };
      ws.onmessage=msg=>{
        if(socket!==ws)return;
        const e=JSON.parse(msg.data);
        if(e.type==='ready'){
          clearTimeout(timer);
          if(captureButton){
            const supported=typeof e.capture_notes==='boolean';
            if(!capturing&&e.capture_notes!==false){
              reason='This service cannot pause notes. Use the current local preview.';ws.close();return;
            }
            captureButton.hidden=!supported;
            if(supported)showCapture(e.capture_notes);
          }
          if(e.stt!=='local'||!['browser','piper','espeak'].includes(e.tts)||(review&&!e.review)){
            reason='This preview needs server-local transcription and speech output.';ws.close();return;
          }
          const expired=!e.resumed_session&&!!($('#chat-log').childElementCount||pending||executed);
          if(expired)forgetMeeting();
          serverNotes=!!e.meeting_notes;ready=true;adaptive=e.endpoint==='server';clips=e.clip_upload===true;speechOK=!e.stt_note;
          if(e.stt_note)status('Speech recognition is unavailable. You can still type.');
          pending=e.actions?.proposed;executed=e.actions?.executed;actions();
          connection('online');engineSend();loadBrain();resolve(expired);return;
        }
        receive(e);
      };
      ws.onclose=event=>{
        clearTimeout(timer);reject(Error('Voice service disconnected'));
        if(socket!==ws)return;
        if(captureButton)captureButton.disabled=false;
        if(noteRequest)answer('The connection closed. Reconnect and try again.');
        connecting=socket=null;ready=false;confirmed=null;
        stopMic();stopAudio();cancelUpload();actions();renderEngine();connection('offline');phase('disconnected');
        status(reason||(review?'Session ended. Retry or reload to sign in again.':
          mode?'Voice service disconnected. Retry to resume.':'Cannot reach the voice service on port '+svc+'. Retry or use Guided simulation.'));
      };
    });
    connecting.catch(()=>{});
    return connecting;
  }
  function finishSpeech(){
    if(!speaking)return;
    speaking=false;quiet=count=0;lead=[];
    $('#end-turn').disabled=true;
    newTurn('mic',lastVoice||performance.now());status('Transcribing your request…');phase('transcribing');
    send('speech_end',{speech_t:lastEnd});
  }
  function stopMic(){
    generation++;
    if(stream||speaking)send('discard_audio');
    if(player&&worklet)player.disconnect(worklet);
    micSource?.disconnect();worklet?.disconnect();micSource=worklet=null;
    meterLevel(null);
    stream?.getTracks().forEach(track=>track.stop());stream=null;
    speaking=false;quiet=count=lastVoice=0;lead=[];
    $('#end-turn').disabled=true;ui.sample(0);
    $('#listen').textContent='Start microphone';$('#listen').setAttribute('aria-pressed','false');
    $('#mic-start').disabled=false;$('#mic-indicator').hidden=true;
  }
  function audio(data,active,clip=false,ref){
    const encode=x=>btoa(String.fromCharCode(...new Uint8Array(x.buffer,x.byteOffset,x.byteLength)));
    send('audio',{pcm:encode(data),playing:active,clip,...(ref?{ref:encode(ref),browser_aec:true}:{})});
  }
  function frame(samples,ref){
    const rms=Math.sqrt(samples.reduce((sum,x)=>sum+x*x,0)/samples.length)/32768;
    ui.sample(rms);meterLevel(rms);
    if(playing){audio(samples,true,false,player?ref:null);return}
    const voiced=rms>Number($('#mic-sensitivity').value)/1000;
    if(!speaking&&!voiced){lead.push(samples);if(lead.length>8)lead.shift();return}
    if(voiced)lastVoice=performance.now();
    if(!speaking){
      clearTimeout(idleTimer);source='mic';
      for(const block of lead)audio(block,false);
      speaking=true;$('#end-turn').disabled=false;phase('listening');
      status('Listening. Pause naturally or press Done speaking.');
    }
    lead=[];audio(samples,false);count++;quiet=voiced?0:quiet+1;
    // With server VAD, the longer client window only catches missed endpoints.
    if(quiet>=(adaptive?52:16)||count>=940)finishSpeech();
  }
  $('#mic-sensitivity').oninput=e=>$('#sensitivity-value').textContent=(Number(e.target.value)/10).toFixed(1)+'%';
  $('#end-turn').onclick=finishSpeech;
  $('#listen').onclick=async()=>{
    if(stream||$('#listen').getAttribute('aria-pressed')==='true'){
      stopMic();phase('off');status('Microphone off. You can still type.');return;
    }
    $('#mic-stop').click();$('#mic-start').disabled=true;
    const run=++generation;
    $('#listen').setAttribute('aria-pressed','true');$('#listen').textContent='Stop microphone';
    status('Connecting to speech recognition…');phase('connecting');
    try{
      await Promise.all([unlock(),connect()]);
      if(run!==generation)return;
      if(!speechOK||!context.audioWorklet||!navigator.mediaDevices)throw Error();
      await context.audioWorklet.addModule('js/mic-worklet.js');
      if(run!==generation)return;
      status('Allow microphone access to start.');phase('permission');
      const mic=await navigator.mediaDevices.getUserMedia({audio:{channelCount:1,echoCancellation:true,
        noiseSuppression:true,autoGainControl:true}});
      if(run!==generation){mic.getTracks().forEach(t=>t.stop());return}
      stream=mic;$('#mic-indicator').hidden=false;
      worklet=new AudioWorkletNode(context,'voice-frames',{numberOfInputs:2});
      if(player)player.connect(worklet,0,1);
      worklet.port.onmessage=e=>{if(run===generation)frame(e.data.mic,e.data.ref)};
      micSource=context.createMediaStreamSource(mic);micSource.connect(worklet).connect(context.destination);
      mic.getAudioTracks()[0].onended=()=>{if(run===generation){stopMic();phase('off');status('Microphone disconnected.')}};
      status('Mic on. Say “Red Water” followed by a request.');phase('idle');ui.state('idle','Waiting for “Red Water”.');
    }catch(err){
      if(run!==generation)return;
      stopMic();
      if($('#retry-conn').hidden){
        phase('off');status(err?.name==='NotAllowedError'?'Microphone blocked. Allow it in site settings or type below.':
          err?.name==='NotFoundError'?'No microphone found. Try a recording or type below.':
          'Microphone unavailable. Check permission and speech recognition, or use text.');
      }
    }
  };
  new IntersectionObserver(([entry])=>{
    $('#mic-indicator').classList.toggle('inline-visible',entry.isIntersecting);
  },{rootMargin:'-78px 0px 0px'}).observe($('#listen'));
  $('#mic-indicator').onclick=()=>$('#listen').click();
  function setBusy(value){
    busy=value;
    document.querySelectorAll('#careful,#audio-file,#samples button,#listen,#wake-manual,#say-form button,.examples button,#engine input').forEach(e=>e.disabled=value);
    $('#file-progress').hidden=!value;$('#cancel-file').disabled=false;actions();
  }
  function endUpload(){
    clearTimeout(clipTimer);waitingClip=false;setBusy(false);
    $('#samples .active')?.classList.remove('active');ui.sample(0);
  }
  function cancelUpload(){
    upload++;
    if(busy&&!waitingClip)send('discard_audio');
    endUpload();
  }
  function uploadError(message){
    $('#upload-msg').textContent=message;
    if($('#retry-conn').hidden){status(message);phase(stream?'idle':'off')}
    endUpload();
  }
  async function playFile(file,button){
    if(busy)return;
    const run=++upload;
    if(file){
      if(!file.size)return uploadError('This file is empty.');
      if(file.size>10e6)return uploadError('Choose an audio file smaller than 10 MB.');
      if(!/\.(wav|mp3|m4a|ogg|oga|flac)$/i.test(file.name)&&!file.type.startsWith('audio/'))
        return uploadError('Choose a WAV, MP3, M4A, OGG or FLAC file.');
    }
    if(stream||$('#listen').getAttribute('aria-pressed')==='true')stopMic();
    if(!$('#silence').disabled)done();
    clearTimeout(idleTimer);
    $('#upload-msg').textContent='';$('#clip-progress').value=0;
    button?.classList.add('active');setBusy(true);
    status('Preparing the recording…');phase('connecting');
    try{
      await unlock();
      if(!file){
        const r=await fetch(button.dataset.src);
        if(!r.ok)throw Error();
        file=await r.blob();
      }
      if(run!==upload)return;
      const src=await context.decodeAudioData(await file.arrayBuffer());
      if(run!==upload)return;
      if(src.duration>60)return uploadError('Choose a clip up to 60 seconds long.');
      const off=new OfflineAudioContext(1,Math.ceil(src.duration*16000),16000),node=off.createBufferSource();
      node.buffer=src;node.connect(off.destination);node.start();
      const pcm=(await off.startRendering()).getChannelData(0);
      if(run!==upload)return;
      await connect();
      if(run!==upload)return;
      if(!speechOK)return uploadError('Speech recognition unavailable. Try typing a message.');
      send('discard_audio');send('idle');
      newTurn('clip');status('Sending the recording to the voice service…');
      ui.state('listening','Reading the recording.');phase('listening');
      const size=clips?4096:512,clock=performance.now();
      const total=Math.ceil(pcm.length/size)+(clips?0:50);
      for(let i=0;i<total;i++){
        if(run!==upload)return;
        const part=pcm.subarray(i*size,(i+1)*size);
        const f=new Int16Array(clips?part.length:512);
        for(let j=0;j<part.length;j++)f[j]=Math.max(-1,Math.min(1,part[j]))*32767;
        ui.sample(Math.sqrt(f.reduce((a,x)=>a+x*x,0)/f.length)/32768);
        audio(f,false,clips);
        $('#clip-progress').value=Math.round((i+1)/total*100);
        // Preserve pacing for older services which expect a live 32 ms stream.
        const wait=clips?0:Math.max(0,clock+(i+1)*8-performance.now());
        if(!clips||i%4===0)await new Promise(resolve=>setTimeout(resolve,wait));
        while(run===upload&&socket?.bufferedAmount>262144)await new Promise(resolve=>setTimeout(resolve,20));
      }
      if(run!==upload)return;
      if(!clips&&source!=='clip'){endUpload();return}
      lastEnd=performance.now();ui.sample(0);
      status('Transcribing the recording…');phase('transcribing');
      waitingClip=true;$('#cancel-file').disabled=true;
      if(matchMedia('(max-width:900px)').matches&&$('.voice-session').getBoundingClientRect().top<0){
        $('.voice-session').scrollIntoView({block:'start'});
      }
      send('speech_end',{clip:clips,careful:$('#careful').checked});
      if(!clips){endUpload();return}
      clipTimer=setTimeout(()=>{
        if(run===upload&&waitingClip){socket?.close();uploadError('The recording timed out. Retry with a shorter file.')}
      },90000);
    }catch{if(run===upload)uploadError('Could not read the recording. Try a WAV file or another sample.')}
  }
  $('#cancel-file').onclick=()=>{
    if(waitingClip)return;
    cancelUpload();newTurn();phase('off');status('Recording cancelled.');ui.state('idle','Waiting for “Red Water”.');
  };
  $('#audio-file').onchange=e=>{const f=e.target.files[0];e.target.value='';if(f)playFile(f)};
  document.querySelectorAll('#samples button').forEach(b=>b.onclick=()=>playFile(null,b));

  $('#wake-manual').onclick=async()=>{
    if(!$('#silence').disabled)done();
    clearTimeout(idleTimer);
    const session=cid;
    try{
      await Promise.all([unlock(),connect()]);
      if(session===cid)send('button');
    }catch{if(ready)status('Try typing a request below.')}
  };
  async function submit(text,question=''){
    if(!text||busy)return;
    const session=cid;
    try{
      await Promise.all([unlock().catch(()=>{}),connect()]);
      if(!ready||session!==cid||!$('#simulation').hidden)return;
      if(!$('#silence').disabled)done();
      clearTimeout(idleTimer);editPending=false;
      remember(text,!!question);previousRequest=text;
      newTurn('text',performance.now());send('text',{text});if(!question)$('#words').value='';
      status('Checking your request…');phase('thinking');
    }catch{
      if(question)answer('Could not reach the service. Reconnect and try again.');
      if(ready)status('Could not send your words. Retry the connection.');
    }
  }
  $('#say-form').onsubmit=e=>{e.preventDefault();submit($('#words').value.trim())};
  document.querySelectorAll('.examples button').forEach(b=>b.onclick=()=>submit(b.dataset.words));
  $('#reply-mode').onclick=()=>{
    muted=!muted;
    $('#reply-mode').setAttribute('aria-pressed',muted);
    $('#reply-mode span').textContent=muted?'Text only':'Voice on';
    if(muted&&!$('#silence').disabled)done();
    if(ready)send('output',{text_only:muted});
    status(muted?'Replies appear as text. You can still use the microphone.':'Spoken replies are on.');
  };
  $('#silence').onclick=()=>{
    done();ui.state('interrupted','Reply stopped.');phase('interrupted');status('Reply stopped. Ask another question when ready.');
  };
  $('#retry-conn').onclick=async()=>{
    phase('retrying');status('Reconnecting…');
    try{
      const expired=await connect();phase(pending?'approval':'off');
      if(expired){
        newTurn();status('The previous meeting expired. Start a new one by typing or turning on the mic.');
        return;
      }
      status(pending?'Previous proposal restored. Review it before approving.':'Connected. You can type, try a recording or start the microphone.');
    }catch{}
  };
  for(const [id,action] of [['accept-action','approve'],['reject-action','reject'],['reverse-action','undo'],['edit-action','reject']]){
    $('#'+id).onclick=()=>{
      const item=action==='undo'?executed:pending;
      if(!item||!ready)return;
      if(!$('#silence').disabled)done();
      editPending=id==='edit-action';
      if(editPending){
        const {owner,title}=item.args;
        $('#words').value='Red Water, follow up '+(owner?'for '+owner+' ':'')+'to '+title+'.';
        $('#words').focus();
        if(owner){const pos=$('#words').value.indexOf(owner);$('#words').setSelectionRange(pos,pos+owner.length)}
      }
      $('#voice-actions').querySelectorAll('button').forEach(b=>b.disabled=true);
      newTurn();
      send(action,{id:item.id});
    };
  }
  $('#make-recap').onclick=()=>{
    if(serverNotes){
      if(!send('recap'))status('Reconnect to build a recap of this meeting.');
      return;
    }
    const groups=new Map();
    for(const line of turns){
      const meeting=line.split(/\b(?:(?:hey|hello|ok|hi)[, ]+)?(?:red|read|redd)\s*(?:waters?|wader|watter)\b/i)[0];
      for(const phrase of meeting.split(/(?<=[.?!])\s+/).map(p=>p.trim())){
        if(!phrase||/^(?:approve[d]?|reject|cancel|undo(?: that)?|agreed|summari[sz]e(?: the meeting)?|recap)[.?!]*$/i.test(phrase))continue;
        const kind=/\?$|^(who|when|what|how|why|can we|should we)\b/i.test(phrase)?'Open questions':
          /\b(risk|blocked|delay|waiting on|concern|issue)\b/i.test(phrase)?'Risks & blockers':
          /\b(decided|decision|agreed|settled on)\b/i.test(phrase)&&!/\b(not|never|haven't|didn't)\s+(agreed|decided)\b/i.test(phrase)?'Decisions':
          /\b(owns?|assigned to|will|must|needs? to|todo|action|follow up|should)\b/i.test(phrase)?'Follow-ups':'Other notes';
        if(!groups.has(kind))groups.set(kind,new Set());
        groups.get(kind).add(phrase);
      }
    }
    renderNotes(new Map([...groups].map(([title,items])=>[title,[...items]])));
  };
  function renderNotes(groups,drafts=[]){
    resetNotes();
    if(!groups.size){
      $('#insights').textContent=capturing?'Choose Share a decision first, then build a recap.':
        'Notes are paused. Turn them on before sharing a decision.';
      return;
    }
    noteGroups=groups;
    (groups.get('Follow-ups')||[]).forEach((line,i)=>{
      if(drafts[i])noteDrafts.set(line,drafts[i]);
    });
    $('#note-browser').hidden=$('#ask-notes').hidden=false;
    for(const title of ['',...groups.keys()]){
      const button=document.createElement('button');
      const count=title?groups.get(title).length:[...groups.values()].flat().length;
      button.textContent=(title||'All')+' · '+count;
      button.dataset.group=title;
      button.onclick=()=>{noteFilter=title;filterNotes()};
      $('#note-filters').append(button);
    }
    filterNotes();
  }
  function draftTask(request){
    const input=$('#words');
    if(busy||pending||input.value.trim()){
      $('#copy-status').textContent=busy?'Wait for the recording to finish.':
        pending?'Review the pending task before starting another.':'Finish your current draft first.';
      return;
    }
    input.value=request;
    input.focus({preventScroll:true});
    $('#say-form').scrollIntoView({block:'center'});
    status('Edit the draft, then send it for review. Approval is a separate step.');
  }
  function filterNotes(){
    const area=$('#insights'),query=$('#note-search').value.trim().toLowerCase();
    area.replaceChildren();$('#copy-status').textContent='';
    for(const button of $('#note-filters').children)button.setAttribute('aria-pressed',button.dataset.group===noteFilter);
    const blocks=[],plain=[];
    for(const [title,lines] of noteGroups){
      if(noteFilter&&title!==noteFilter)continue;
      const matches=lines.filter(line=>line.toLowerCase().includes(query));
      if(!matches.length)continue;
      const item=document.createElement('article'),heading=document.createElement('strong');
      heading.textContent=title;item.append(heading);
      for(const line of matches){
        const p=document.createElement('p');p.textContent=line;item.append(p);
        if(title==='Follow-ups'&&noteDrafts.has(line)){
          const draft=document.createElement('button');
          draft.className='draft-note';draft.textContent='Draft task ↗';
          draft.setAttribute('aria-label','Draft task from '+line);
          draft.onclick=()=>draftTask(noteDrafts.get(line));p.append(draft);
        }
      }
      area.append(item);
      plain.push([title,...matches].join('\n'));
      blocks.push('## '+title+'\n\n'+matches.map(line=>'- '+line.replace(/[\\`*_{}\[\]<>]/g,'\\$&')).join('\n'));
    }
    noteText=blocks.join('\n\n');
    notePlain=plain.join('\n\n');
    $('#copy-notes').hidden=$('#save-notes').hidden=!noteText;
    if(!noteText)area.textContent='No matches. Try another phrase or select All.';
  }
  $('#note-search').oninput=filterNotes;
  $('#save-notes').onclick=()=>{
    if(!noteText)return;
    const link=document.createElement('a');
    link.href=URL.createObjectURL(new Blob(['# Meeting notes\n\n'+noteText+'\n'],{type:'text/markdown'}));
    link.download='red-water-notes.md';link.click();
    setTimeout(()=>URL.revokeObjectURL(link.href),3000);
  };
  for(const button of questions){
    button.onclick=()=>{
      if(busy||noteRequest)return;
      if(answerBox){
        noteRequest=button.dataset.question;
        answerBox.hidden=false;
        for(const other of questions)other.setAttribute('aria-pressed',other===button);
        answerBox.querySelector('strong').textContent=noteRequest;
        answerBox.querySelector('p').textContent='Checking the meeting…';
        $('#answer-stop').hidden=true;
        answerBox.scrollIntoView({block:'nearest'});
      }
      submit('Red Water, '+button.dataset.question,button.dataset.question);
    };
  }
  if(answerBox){
    $('#answer-stop').onclick=()=>$('#silence').click();
    $('#answer-dismiss').onclick=()=>{
      const previous=$('#ask-notes [aria-pressed=true]');
      dismissAnswer();previous?.focus({preventScroll:true});
    };
  }
  $('#copy-notes').onclick=async()=>{
    const notes=notePlain;
    if(!notes)return;
    try{
      await navigator.clipboard.writeText(notes);
      if(notePlain===notes)$('#copy-status').textContent='Notes copied.';
    }catch{
      if(notePlain!==notes)return;
      $('#copy-status').textContent='Notes selected. Use Copy on your device.';
      const text=document.createElement('textarea');
      text.value=notes;text.readOnly=true;text.setAttribute('aria-label','Notes to copy');
      $('#copy-status').append(text);text.focus();text.select();
    }
  };
  $('#jump-notes').onclick=()=>$('#make-recap').click();
  function forgetMeeting(){
    inspection?.clear();
    pending=executed=null;actions();turns=[];previousRequest='';editPending=false;
    resetNotes();guide(0);$('#chat-log').replaceChildren();ui.reset();
  }
  function clear(){
    stopMic();stopAudio();cancelUpload();send('clear');socket?.close();
    socket=connecting=null;ready=false;infoRun++;info=confirmed=null;
    if(captureButton)captureButton.disabled=false;
    selected='rules';$('input[name=engine][value=rules]').checked=true;
    forgetMeeting();$('#words').value='';$('#upload-msg').textContent='';
    newTurn();renderEngine();cid=crypto.randomUUID();phase('off');connection('idle');
    ui.state('idle','Start the mic or type a message.');
    status('Say “Red Water” with the mic on, or try the three steps below.');
  }
  $('#clear-live').onclick=clear;
  $('#sign-out').onclick=clear;
  function toggle(live){
    $('#actual').setAttribute('aria-pressed',live);
    $('#guided').setAttribute('aria-pressed',!live);
    $('#voice-input').hidden=$('#conversation').hidden=!live;
    $('#simulation').hidden=live;
    if(inspection)$('#pr-svg').parentElement.hidden=live;
    $('#event-log-title').textContent=live?'Live session · event log':'Illustrative event log';
  }
  $('#guided').onclick=()=>{
    if(!$('#simulation').hidden)return;
    if($('#chat-log').childElementCount&&!confirm('Switch to simulation and clear this live conversation?'))return;
    clear();toggle(false);ui.run('ask');
  };
  $('#actual').onclick=()=>{if(!$('#simulation').hidden){toggle(true);clear()}};
  document.addEventListener('visibilitychange',()=>{
    if(document.hidden&&$('#listen').getAttribute('aria-pressed')==='true')$('#listen').click();
  });
  window.addEventListener('pagehide',clear);
  $('#preview-tour').onclick=event=>{
    if(!$('#simulation').hidden)ui.run('ask');
    else $('#guided').click();
    if($('#simulation').hidden)event.preventDefault();
  };
  $('.actions .btn').onclick=()=>$('#actual').click();
  const experiments=document.querySelectorAll('.bench-select button');
  for(const button of experiments)button.onclick=()=>{
    for(const option of experiments){
      option.setAttribute('aria-pressed',button===option);
      document.getElementById(option.getAttribute('aria-controls')).hidden=button!==option;
    }
  };
  $('#try-detailed').onclick=()=>{
    $('#actual').click();$('#voice-settings').open=true;
    $('#careful').focus({preventScroll:true});
  };
  const rooms={
    isolated:{falseStops:[0,0],hits:[48,48],quick:[45,43],cost:[.154,.166],
      note:'The mic receives background noise and any interruption, with no speaker echo.'},
    drift:{falseStops:[26,0],hits:[48,48],quick:[45,43],cost:[.456,.475],
      note:'The mic clock runs faster or slower than playback by 50–220 parts per million.'},
    change:{falseStops:[47,3],hits:[47,47],quick:[46,44],cost:[.635,.630],
      note:'Delay changes mid-reply and the playback clips. One stop came too early.'}
  };
  const paths=document.querySelectorAll('.echo-options button');
  function compareEcho(path){
    for(const button of paths)button.setAttribute('aria-pressed',button.dataset.path===path);
    const room=rooms[path],soft=Number($('#echo-soft').checked);
    document.querySelectorAll('#echo-comparison i').forEach((bar,i)=>{
      bar.style.setProperty('--size',room.falseStops[i]/48*100+'%');
      bar.nextElementSibling.textContent=room.falseStops[i]+' / 48';
    });
    const [total,quick]=document.querySelectorAll('#echo-hits b');
    total.textContent=room.hits[soft]+' / 48';quick.textContent=room.quick[soft]+' / 48';
    $('#echo-context').textContent=room.note+' The updated filter took '+room.cost[soft].toFixed(3)+' ms per 32 ms frame at p95.';
  }
  for(const button of paths)button.onclick=()=>compareEcho(button.dataset.path);
  if(paths.length){
    $('#echo-soft').onchange=()=>compareEcho($('.echo-options [aria-pressed=true]').dataset.path);
    $('#see-echo').onclick=()=>$('.bench-select [aria-controls=drift-test]').click();
  }
  toggle(true);clear();
})();
