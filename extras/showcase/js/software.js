(()=>{
  const traces={
    ask:[
      '“Red Water, what did we decide?”',
      ['speech_end','Decode','The browser reports a pause. The server sends the buffered audio to local speech recognition.'],
      ['IDLE → LISTENING','Match','The transcript contains “Red Water”. The session removes the name and keeps the question.'],
      ['THINKING','Choose','The rules look for a request about decisions and use the meeting context to prepare a reply.'],
      ['SPEAKING','Play','The browser plays the answer and reports when playback starts and ends.'],
      'After speech_done, the session can take a follow-up without another wake phrase.'
    ],
    interrupt:[
      '“Wait, just give me the action items.”',
      ['SPEAKING','Monitor','The mic stays open during playback. Each frame carries a flag saying the speaker is active.'],
      ['on_frame','Detect','A sustained rise above the room baseline triggers a cut-in before the new words are decoded.'],
      ['INTERRUPTED','Stop','The server sends a stop event. The browser cancels speech or pauses audio and acknowledges the stop.'],
      ['LISTENING','Redirect','The next transcript replaces the pending reply. Saying “go on” can resume the remaining sentences instead.'],
      'The stop path skips transcription. Understanding the new request still requires it.'
    ],
    action:[
      '“Red Water, schedule a follow-up.”',
      ['PROPOSE','Prepare','The rules turn the request into a mock action with an ID. Nothing has changed yet.'],
      ['PENDING','Ask','The interface shows the proposed action. Rejecting it ends the request here.'],
      ['APPROVE','Apply','Approval identifies the pending action and changes the mock state. No calendar invitation is sent.'],
      ['UNDO','Restore','The last action ID lets the user reverse the mock change.'],
      'The local demo uses a mock follow-up. The timer in the showcase is a separate browser feature.'
    ],
    quiet:[
      '“We should move the review to Friday.”',
      ['speech_end','Decode','The client sends an utterance boundary and the server transcribes the audio.'],
      ['final transcript','Observe','The session passes the words to the meeting context, even while idle.'],
      ['wake.check','Check','The transcript contains neither the adjacent wake words nor the joined form.'],
      ['IDLE','Stay silent','The session returns an ignored event. It never requests a spoken reply.'],
      'Silence describes the speaker output. The current software can still process room speech for the meeting summary.'
    ]
  };
  function show(key){
    const [quote,...steps]=traces[key];
    $('#quote').textContent=quote;
    $('#outcome').textContent=steps.pop();
    $('#route').replaceChildren(...steps.map(([event,name,description])=>{
      const li=document.createElement('li');
      for(const [tag,text] of [['code',event],['strong',name],['p',description]]){
        const item=document.createElement(tag);item.textContent=text;li.append(item);
      }
      return li;
    }));
    document.querySelectorAll('#paths button').forEach(b=>b.setAttribute('aria-pressed',b.dataset.path===key));
  }
  document.querySelectorAll('#paths button').forEach(b=>b.onclick=()=>show(b.dataset.path));
  show('ask');
})();
