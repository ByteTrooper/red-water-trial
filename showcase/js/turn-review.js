(()=>{
  const byId=id=>document.getElementById(id);
  const picker=byId('turn-picker'),trace=byId('turn-trace'),parts=byId('turn-parts');
  const sources={mic:'Microphone',clip:'Recording',text:'Typed'};
  const engines={rules:'Rules',ollama:'Ollama',hosted:'Hosted'};
  const ms=n=>Number.isFinite(n)?(n<1?'<1 ms':Math.round(n)+' ms'):'—';
  const safe=n=>Number.isFinite(n)&&n>=0?Math.round(n*10)/10:null;
  const labels=['Quiet pause','Transcribe','Wake check','Respond','Voice'];
  const entries=[];
  let sequence=0,active=null,chosen=2;

  const buttons=labels.map((label,i)=>{
    const button=document.createElement('button'),title=document.createElement('span');
    title.textContent=label;
    button.type='button';button.setAttribute('aria-controls','turn-detail');
    button.append(title,document.createElement('b'),document.createElement('i'));
    button.onclick=()=>{chosen=i;render()};
    parts.append(button);
    return button;
  });
  function render(){
    const row=entries.find(item=>String(item.id)===picker.value);
    if(!row)return;
    const durations=[row.pause,row.decode,null,row.brain,row.voice];
    const text=row.input==='text',speaks=row.output==='Audio';
    const values=[
      row.input==='mic'?ms(row.pause):'Skipped',
      text?'Skipped':ms(row.decode),
      row.gate,
      row.brain===null?'Skipped':ms(row.brain),
      row.output==='Text only'?'Off':row.voice===null?'Skipped':ms(row.voice)
    ];
    const longest=Math.max(1,...durations);
    buttons.forEach((button,i)=>{
      button.setAttribute('aria-pressed',i===chosen);
      button.querySelector('b').textContent=values[i];
      button.querySelector('i').style.setProperty('--frac',100*durations[i]/longest+'%');
    });
    const notes=[
      row.input==='mic'?'The server counts quiet frames while a tentative transcript may already be running.':
        text?'Typed input goes straight to the session.':'The entire recording is one turn. Pauses inside it stay intact.',
      text?'There was no audio to decode.':'The server converts the speech to text locally before checking the wake phrase.',
      {'No match':'No wake phrase was detected. The speaker stayed quiet.',
        'No speech':'There were no clear words to check.',
        'Matched':'The session recognized “Red Water” and opened for a request.',
        'Quiet':'A stop command returned the session to sleep.',
        'Awake':'The session was already listening, so a follow-up could go through.',
        'Busy':'The device was still speaking. This turn was ignored.'}[row.gate],
      row.engine?row.engine+' handled the reply. This stage includes the session decision and any proposed action.':
        'No reply was generated for this turn.',
      speaks?'Voice time covers server preparation. The playback measurement ends at the browser callback.':
        row.output==='Text only'?'Spoken replies were disabled. The server skipped synthesis.':
          row.output==='No reply'?'No audio was requested.':'Playback did not start. The response remains in the transcript.'
    ];
    byId('turn-detail').textContent=notes[chosen];
    const summary=[];
    if(row.total!==null)summary.push('Server '+ms(row.total));
    if(row.play!==null)summary.push(({mic:'Speech end',text:'Send',clip:'Upload end'})[row.input]+' to playback '+ms(row.play));
    else summary.push(row.output);
    byId('trace-result').textContent=summary.join(' · ')+' · Bars compare stages. Timings can overlap.';
  }
  picker.onchange=render;

  function finish(event,reason){
    if(!active||active.id)return;
    const row=active;
    row.id=++sequence;
    row.gate=reason||row.gate;
    row.total=safe(event.total_ms);
    row.brain=safe(event.brain_ms);
    row.voice=event.text_only?null:safe(event.tts_ms);
    row.engine=row.brain===null?'':engines[event.brain?.used]||'Rules';
    if(event.text_only)row.output='Text only';
    if(reason)row.output='No reply';
    entries.unshift(row);
    const option=document.createElement('option');
    option.textContent='#'+row.id+' · '+sources[row.input]+' · '+row.gate;
    option.value=row.id;picker.prepend(option);picker.value=String(row.id);
    if(entries.length>12){entries.pop();picker.lastElementChild.remove()}
    trace.hidden=byId('trace-jump').hidden=false;
    chosen=reason?2:row.decode===null?3:1;
    render();
  }
  byId('save-timing').onclick=()=>{
    // Restrict exported strings to the fixed stage labels, even with a custom engine.
    const lines=['turn,input,gate,engine,output,pause_ms,decode_ms,reply_ms,voice_ms,server_ms,playback_ms'];
    for(const r of [...entries].reverse()){
      lines.push([r.id,r.input,r.gate,r.engine,r.output,r.pause,r.decode,r.brain,r.voice,r.total,r.play].join(','));
    }
    const link=document.createElement('a');
    link.href=URL.createObjectURL(new Blob([lines.join('\r\n')+'\r\n'],{type:'text/csv'}));
    link.download='red-water-timings.csv';link.click();
    setTimeout(()=>URL.revokeObjectURL(link.href),3000);
  };
  window.turnReview={
    begin(input){
      active=input?{input,gate:'Awake',output:'Audio',pause:null,decode:null,play:null}:null;
    },
    wake(){if(active&&!active.id)active.gate='Matched'},
    heard(event){
      if(!active||active.id)return;
      active.pause=safe(event.endpoint_ms);active.decode=safe(event.stt_ms);
    },
    playback(value){
      if(!active||active.play!==null)return;
      if(Number.isFinite(value))active.play=safe(value);
      else active.output='Audio unavailable';
      if(active.id)render();
    },
    finish,
    clear(){
      entries.length=sequence=0;active=null;picker.replaceChildren();
      trace.hidden=byId('trace-jump').hidden=true;
      byId('trace-result').textContent=byId('turn-detail').textContent='';
      for(const b of buttons)b.querySelector('b').textContent='';
    }
  };
})();
