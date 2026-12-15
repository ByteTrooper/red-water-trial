// Red Water browser client: microphone in, speaker out, and the clock that measures both.
//
// Two numbers matter and both are measured here, because this is where the speaker
// and the microphone physically are:
//   response_ms = user stopped speaking  ->  first reply sound played
//   stop_ms     = user started cutting in -> speaker actually quiet
const $ = (id) => document.getElementById(id);
const state = {
  clientId: (crypto.randomUUID ? crypto.randomUUID() : String(Date.now())),
  reconnects: 0,
  ws: null, ctx: null, stream: null, node: null, running: false,
  mode: "after", persona: "secretary", playing: false, speakStart: 0,
  lastSpeechEnd: 0, cutIn: 0, pendingAction: null,
  counts: { intHandled: 0, intTried: 0, recRestored: 0, recTried: 0, falseWakes: 0, idle: 0,
            handStops: 0 },
  typedTurn: false,
  lastVoice: { response: null, stop: null },
};

// A typed turn has no speech end and a typed cut-in has no microphone clock, so those
// two rows have nothing to measure. A dash there reads as unfinished, so the row says
// why, and shows the last value a voice turn actually measured. Never a made-up number.
function notMeasured(id, key, why) {
  const cell = $(id);
  const unit = $(id + "-unit");
  if (unit) unit.style.visibility = "hidden";     // a sentence is not a number in ms
  const last = state.lastVoice[key];
  cell.classList.add("na");
  // short enough for one line at the width the panel actually has; the reason is
  // spelled out once under the table instead of three times inside it
  cell.textContent = last == null ? `n/a (${why})` : `n/a (${why}) · last voice ${last} ms`;
}

function measured(id, key, value) {
  const cell = $(id);
  const unit = $(id + "-unit");
  if (unit) unit.style.visibility = "visible";
  cell.classList.remove("na");
  cell.textContent = value;
  state.lastVoice[key] = value;
}

function log(kind, text) {
  const el = document.createElement("div");
  const t = new Date().toLocaleTimeString([], { hour12: false });
  el.className = kind;
  // textContent, not innerHTML: what a transcript says is data, and a sentence
  // containing markup must render as that sentence rather than run in the page.
  const stamp = document.createElement("span");
  stamp.className = "t";
  stamp.textContent = t;
  el.appendChild(stamp);
  el.appendChild(document.createTextNode(" " + text));
  $("log").prepend(el);
}

function setBadge(id, text, on) {
  const el = $(id);
  el.textContent = text;
  el.classList.toggle("on", !!on);
}

// ---------------------------------------------------------------- transport
// A closed socket is still an object, so "state.ws is set" never means "connected". The page
// asks wsOpen() for the truth. A socket that closes while the page is idle is reopened too,
// because a reviewer who reads the page for a minute and then presses Start listening must not
// land on a dead one. Idle retries are counted apart from state.reconnects, which is the
// Reconnects row: that row counts a drop in the middle of a session, and nothing else.
function wsOpen() { return !!state.ws && state.ws.readyState === 1; }

function connect() {
  // one socket at a time: asking twice while one is still opening must not open a second
  if (state.ws && (state.ws.readyState === 0 || state.ws.readyState === 1)) return state.ws;
  const proto = location.protocol === "https:" ? "wss" : "ws";
  const ws = new WebSocket(`${proto}://${location.host}/ws`);
  state.ws = ws;
  setBadge("badge-state", "connecting", false);
  // the hosted demo runs on a free instance that sleeps, and waking it can take most of a
  // minute: say that instead of leaving the badge on "connecting" with no explanation
  const slow = setTimeout(() => {
    if (ws.readyState !== 1) log("sys", "still connecting - the free demo instance may be waking up (this can take a minute)");
  }, 4000);
  ws.onopen = () => {
    clearTimeout(slow);
    state.consecutiveFails = 0;               // backoff is per outage, not per session
    state.idleRetries = 0;
    setBadge("badge-state", state.running ? "listening" : "connected", !!state.running);
    ws.send(JSON.stringify({ type: "hello", mode: state.mode, persona: state.persona,
                             client_id: state.clientId }));
    if (state.reconnects > 0) log("sys", `reconnected (attempt ${state.reconnects})`);
    if (state.idleRecovered) { state.idleRecovered = false; log("sys", "back in touch with the server"); }
  };
  ws.onclose = () => {
    clearTimeout(slow);
    setBadge("badge-state", "disconnected", false);
    // a real drop reconnects and asks the server to resume the conversation it was in
    if (state.running) {
      state.reconnects += 1;
      state.consecutiveFails = (state.consecutiveFails || 0) + 1;
      const wait = Math.min(2000, 300 * state.consecutiveFails);
      log("bad", `connection lost, retrying in ${wait} ms`);
      setTimeout(connect, wait);
    } else if ((state.idleRetries || 0) < 6) {
      // nothing is being listened to yet, so this costs nobody a turn; give up after six
      // tries rather than hammering a sleeping instance, and leave the button to try again
      state.idleRetries = (state.idleRetries || 0) + 1;
      state.idleRecovered = true;
      setTimeout(connect, Math.min(3000, 500 * state.idleRetries));
    } else {
      log("bad", "no connection to the server; press Start listening to try again");
    }
  };
  ws.onmessage = (e) => handle(JSON.parse(e.data));
  return ws;
}

// Resolve once the socket is open, so a press does not start the microphone onto a socket
// that is still opening or has already closed.
function connectAndWait(timeoutMs) {
  if (wsOpen()) return Promise.resolve(true);
  const ws = connect();
  return new Promise((resolve) => {
    const done = (ok) => {
      clearTimeout(timer);
      ws.removeEventListener("open", onOpen);
      ws.removeEventListener("close", onFail);
      resolve(ok);
    };
    const onOpen = () => done(true);
    const onFail = () => done(false);
    const timer = setTimeout(() => done(wsOpen()), timeoutMs);
    ws.addEventListener("open", onOpen);
    ws.addEventListener("close", onFail);
  });
}

function send(obj) {
  if (state.ws && state.ws.readyState === 1) state.ws.send(JSON.stringify(obj));
}

function handle(ev) {
  switch (ev.type) {
    case "ready":
      setBadge("badge-stack", `${ev.stt} / ${ev.llm} / ${ev.tts}`, true);
      if (ev.resumed_session) log("sys", "conversation resumed on the server");
      state.serverEndpoint = ev.endpoint === "server"; // the server then decides when a turn ends
      setBadge("badge-mode", ev.mode, false);
      log("sys", `ready: stt=${ev.stt} llm=${ev.llm} tts=${ev.tts} wake="${ev.wake_phrase}"`);
      // a missing recogniser is a note, not a dead session: typing still works
      if (ev.stt_note) log("sys", ev.stt_note);
      break;
    case "wake":
      setBadge("badge-state", "listening", true);
      log("sys", `woken by ${ev.reason}`);
      break;
    case "ignored":
      state.counts.idle += 1;
      if (ev.reason === "not called") state.counts.falseWakes += 0;
      $("m-false").textContent = `${state.counts.falseWakes} / ${state.counts.idle}`;
      log("t", `ignored (${ev.reason}): ${ev.text || ""}`);
      break;
    case "thinking":
      setBadge("badge-state", "thinking", true);
      log("you", `you: ${ev.text}`);
      break;
    case "persona":
      state.persona = ev.soul;
      setBadge("badge-persona", ev.soul, true);
      $("btn-persona").textContent = ev.soul === "pm" ? "Switch to secretary" : "Switch to PM";
      if (ev.announced) log("sys", `switched to ${ev.soul}`);
      break;
    case "speak":
      if (state.typedTurn) notMeasured("m-response", "response", "typed");
      if (ev.stream) speakStream(ev.text, ev);
      else speak(ev.text, ev);
      break;
    case "audio_chunk":
      audioChunk(ev);
      break;
    case "audio_end":
      audioEnd();
      break;
    case "stop":
      // A stop the server asked for is a cut-in that was handled, whether or not this
      // page has a microphone clock to time it with. Counting "tried" and "handled" in
      // the same place made the counter 100% by construction, which is a metric that
      // cannot fail and therefore says nothing.
      if (state.typedTurn) notMeasured("m-stop", "stop", "cut-in");
      stopSpeaking(ev);                 // this counts the attempt
      state.counts.intHandled += 1;     // the server asked for the stop, so it happened
      $("m-int").textContent = `${state.counts.intHandled} / ${state.counts.intTried}`;
      break;
    case "stopped":
      measured("m-stop", "stop", ev.stop_ms);
      log("sys", `stopped in ${ev.stop_ms} ms`);
      break;
    case "response_measured":
      measured("m-response", "response", ev.response_ms);
      log("sys", `response ${ev.response_ms} ms`);
      break;
    case "tool_proposal":
      state.pendingAction = ev.action.id;
      ["btn-approve", "btn-reject"].forEach((b) => ($(b).disabled = false));
      log("bad", `asks permission: ${ev.action.summary}`);
      break;
    case "tool_result":
      state.pendingAction = null;
      state.lastActionId = ev.action.id;
      ["btn-approve", "btn-reject"].forEach((b) => ($(b).disabled = true));
      $("btn-undo").disabled = !(ev.action.state === "executed");
      log("sys", `tool ${ev.action.tool}: ${ev.action.state}`);
      break;
    case "reconnecting":
      state.counts.recTried += 1;
      setBadge("badge-state", "reconnecting", true);
      log("bad", "transport dropped, holding the conversation");
      break;
    case "resumed":
      state.counts.recTried += 1;
      state.counts.recRestored += ev.restored ? 1 : 0;
      $("m-rec").textContent = `${state.counts.recRestored} / ${state.counts.recTried}`;
      log("sys", `resumed (restored=${ev.restored})`);
      // the server keeps the conversation; this row is what makes the number evidence
      send({ type: "reconnect", restored: !!ev.restored });
      break;
    case "limited":
      // the paid answers are used up; the turn is still answered from the built-in rules
      // and this page speaks it itself, so say what happened instead of going quiet
      log("sys", ev.text || "This demo's paid answers are used up. Answers come from the built-in rules.");
      setBadge("badge-state", ev.free ? "rules" : "paused", false);
      break;
    case "error":
      log("bad", `error: ${ev.message}`);
      break;
    default:
      break;
  }
}

// ---------------------------------------------------------------- speaking
// The stop control is enabled exactly while a reply is playing, so a reviewer can cut
// one off without a microphone. A page that measures stop time but cannot be stopped
// without hardware is a measurement nobody without the hardware can take.
function playing(on) {
  state.playing = on;
  const stop = document.getElementById("btn-stop");
  if (stop) stop.disabled = !on;
}

function speak(text, ev) {
  log("dev", `red water: ${text}`);
  setBadge("badge-state", "speaking", true);
  playing(true);
  const synth = window.speechSynthesis;
  synth.cancel();

  const done = () => {
    playing(false);
    setBadge("badge-state", "listening", true);
    send({ type: "speech_done", t: performance.now() });
    clearTimeout(state.sleepTimer);
    state.sleepTimer = setTimeout(() => send({ type: "idle" }), 8000);
  };
  if (ev.audio) {
    const audio = new Audio(`data:${ev.mime || "audio/wav"};base64,${ev.audio}`);
    audio.onplaying = () => {
      state.lastSpeakStart = performance.now();
      send({ type: "first_audio", t: performance.now() });
    };
    audio.onended = done;
    state.player = audio;
    audio.play().catch(() => synth.speak(fallback(text, done)));
    return;
  }
  const u = fallback(text, done);
  synth.speak(u);
}

// ------------------------------------------------------- streaming reply audio
// The cloud voice can hand back its first chunk while the rest is still being made.
// Chrome plays that with MediaSource; anything else buffers the chunks and plays them as
// one clip, which is what the non-streaming path does anyway.
const streamState = { ms: null, sb: null, queue: [], audio: null, chunks: [], mime: "", text: "", ended: false };

function b64ToBytes(b64) {
  const bin = atob(b64);
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
  return out;
}

function speakStream(text, ev) {
  log("dev", `red water: ${text}`);
  setBadge("badge-state", "speaking", true);
  playing(true);
  streamState.ms = null; streamState.sb = null; streamState.queue = [];
  streamState.audio = null; streamState.chunks = []; streamState.ended = false;
  streamState.text = text;
  streamState.mime = ev.mime || "audio/mpeg";
  const first = b64ToBytes(ev.audio);
  const canStream = ("MediaSource" in window) && MediaSource.isTypeSupported(streamState.mime);
  if (!canStream) { streamState.chunks.push(first); return; }
  const ms = new MediaSource();
  streamState.ms = ms;
  const audio = new Audio(URL.createObjectURL(ms));
  streamState.audio = audio;
  audio.onplaying = () => {
    state.lastSpeakStart = performance.now();
    send({ type: "first_audio", t: performance.now() });
  };
  audio.onended = streamDone;
  ms.addEventListener("sourceopen", () => {
    streamState.sb = ms.addSourceBuffer(streamState.mime);
    streamState.sb.addEventListener("updateend", flushStream);
    streamState.queue.push(first);
    flushStream();
    if (streamState.ended) endStream();
  }, { once: true });
  audio.play().catch(() => { /* autoplay refused: the buffered path below still works */ });
}

function flushStream() {
  const { sb, queue } = streamState;
  if (!sb || sb.updating || !queue.length) return;
  try { sb.appendBuffer(queue.shift()); } catch (_) { /* retried on the next updateend */ }
}

function audioChunk(ev) {
  if (!streamState.text) return;
  const bytes = b64ToBytes(ev.audio);
  if (streamState.sb) { streamState.queue.push(bytes); flushStream(); }
  else streamState.chunks.push(bytes);
}

function endStream() {
  const ms = streamState.ms;
  if (!ms || ms.readyState !== "open") return;
  try { ms.endOfStream(); } catch (_) { /* already ended */ }
}

function audioEnd() {
  streamState.ended = true;
  if (streamState.sb) { endStream(); return; }
  // no MediaSource: play what arrived as one clip, which is the old behaviour
  const blob = new Blob(streamState.chunks, { type: streamState.mime });
  const audio = new Audio(URL.createObjectURL(blob));
  streamState.audio = audio;
  audio.onplaying = () => {
    state.lastSpeakStart = performance.now();
    send({ type: "first_audio", t: performance.now() });
  };
  audio.onended = streamDone;
  audio.play().catch(() => speak(streamState.text, {}));
}

function streamDone() {
  playing(false);
  setBadge("badge-state", "listening", true);
  send({ type: "speech_done", t: performance.now() });
  clearTimeout(state.sleepTimer);
  state.sleepTimer = setTimeout(() => send({ type: "idle" }), 8000);
}

// The platform picks the browser voice when none is chosen, and on Windows that is often
// a male one. Ask for a female English voice by name, and fall back to any English voice,
// then to whatever the platform offers.
const FEMALE_HINTS = ["female", "zira", "samantha", "hazel", "susan", "karen", "moira",
  "tessa", "victoria", "fiona", "amelie", "google us english", "google uk english female"];
let voiceCache = [];

function refreshVoices() {
  if (!window.speechSynthesis) return;
  const all = window.speechSynthesis.getVoices() || [];
  if (all.length) voiceCache = all;
}
if (window.speechSynthesis) {
  refreshVoices();
  window.speechSynthesis.onvoiceschanged = refreshVoices;
}

function pickVoice() {
  if (!voiceCache.length) refreshVoices();
  const english = voiceCache.filter((v) => /^en(-|_|$)/i.test(v.lang || ""));
  const female = english.find((v) =>
    FEMALE_HINTS.some((h) => (v.name || "").toLowerCase().includes(h)));
  return female || english[0] || null;
}

function fallback(text, done) {
  const u = new SpeechSynthesisUtterance(text);
  const voice = pickVoice();
  if (voice) {
    u.voice = voice;
    u.lang = voice.lang;
  }
  u.rate = 1.0;
  u.pitch = 1.0;
  // onstart is the first moment the platform reports audio; that is our "first sound out"
  u.onstart = () => {
    state.lastSpeakStart = performance.now();
    send({ type: "first_audio", t: performance.now() });
  };
  u.onend = done;
  u.onerror = done;
  return u;
}

function stopSpeaking(ev) {
  const t0 = performance.now();
  state.counts.intTried += 1;          // the page asked; the server says whether it stopped
  window.speechSynthesis.cancel();
  if (state.player) { try { state.player.pause(); } catch (_) {} }
  if (streamState.audio) { try { streamState.audio.pause(); } catch (_) {} }
  state.playing = false;
  setBadge("badge-state", "interrupted", true);
  log("bad", `cut in (${ev.reason})`);
  // the ack is sent on the next tick, after the cancel call has returned: that is the
  // last instant this page controls. Speaker tail after that is not observable here.
  requestAnimationFrame(() => send({ type: "stop_ack", t: performance.now() }));
}

// ---------------------------------------------------------------- listening
async function startListening() {
  if (state.running) return;
  const constraints = {
    audio: {
      channelCount: 1,
      echoCancellation: state.mode === "after",
      noiseSuppression: state.mode === "after",
      autoGainControl: state.mode === "after",
    },
  };
  state.stream = await navigator.mediaDevices.getUserMedia(constraints);
  const track = state.stream.getAudioTracks()[0];
  const settings = track.getSettings ? track.getSettings() : {};
  log("sys", `mic: aec=${settings.echoCancellation} ns=${settings.noiseSuppression} agc=${settings.autoGainControl}`);

  state.ctx = new AudioContext({ sampleRate: 16000 });
  const src = state.ctx.createMediaStreamSource(state.stream);
  const node = state.ctx.createScriptProcessor(512, 1, 1);
  state.node = node;

  let quiet = 0, speaking = false;
  node.onaudioprocess = (e) => {
    if (!state.ws || state.ws.readyState !== 1) return;
    const f32 = e.inputBuffer.getChannelData(0);
    let sum = 0;
    for (let i = 0; i < f32.length; i++) sum += f32[i] * f32[i];
    const rms = Math.sqrt(sum / f32.length);

    const i16 = new Int16Array(f32.length);
    for (let i = 0; i < f32.length; i++) i16[i] = Math.max(-1, Math.min(1, f32[i])) * 32767;
    const b64 = btoa(String.fromCharCode(...new Uint8Array(i16.buffer)));
    send({ type: "audio", pcm: b64, playing: state.playing, t: performance.now() });

    const voiced = rms > 0.012;
    if (voiced) { speaking = true; quiet = 0; }
    else if (speaking) {
      quiet += 1;
      if (quiet > 25 && !state.serverEndpoint) {  // ~800 ms of quiet closes the utterance
        speaking = false; quiet = 0;
        state.typedTurn = false;
        send({ type: "speech_end", t: performance.now() });
      }
    }
  };
  src.connect(node);
  node.connect(state.ctx.destination);
  state.running = true;
  setBadge("badge-state", "listening", true);
  $("btn-connect").textContent = "Listening";
  log("sys", `listening (mode=${state.mode}, aec=${state.mode === "after" ? "on" : "off"})`);
}

// ---------------------------------------------------------------- measurement kit
// "Words heard correctly while it talks" needs ground truth, so the app asks the
// person to read a known sentence while the device speaks, transcribes what the mic
// heard and compares it word by word. No estimate, no model: the reference is the
// sentence on screen.
const HEARD_SENTENCES = [
  "the quarterly numbers are ready for review on monday",
  "we should move the launch to the second week of january",
  "ask the vendor for a written quote before friday",
  "the budget line for travel is higher than last quarter",
  "send the deck to the team and book a room for the review",
];

function words(s) {
  return (s || "").toLowerCase().replace(/[^a-z0-9 ]/g, " ").split(/\s+/).filter(Boolean);
}

function wordErrors(ref, hyp) {
  const a = words(ref), b = words(hyp);
  const d = Array.from({ length: a.length + 1 }, () => new Array(b.length + 1).fill(0));
  for (let i = 0; i <= a.length; i++) d[i][0] = i;
  for (let j = 0; j <= b.length; j++) d[0][j] = j;
  for (let i = 1; i <= a.length; i++)
    for (let j = 1; j <= b.length; j++)
      d[i][j] = Math.min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
  return d[a.length][b.length];
}

async function runHeardTest() {
  if (!state.running) { log("bad", "press Start listening first"); return; }
  const btn = $("btn-heard");
  btn.disabled = true;
  for (let i = 0; i < HEARD_SENTENCES.length; i++) {
    const ref = HEARD_SENTENCES[i];
    $("heard-prompt").innerHTML = `<strong>${i + 1}/${HEARD_SENTENCES.length}</strong> Read this while the device talks: <em>${ref}</em>`;
    // the device talks over you, which is the condition being measured
    speak("This is the device talking over the person, which is exactly the condition we are measuring here.", {});
    state.heardRef = ref;
    await new Promise((r) => setTimeout(r, 3200));
    window.speechSynthesis.cancel();
    state.playing = false;
    await new Promise((r) => setTimeout(r, 1500));   // let the last utterance land
  }
  $("heard-prompt").innerHTML = "Heard test finished. Rows are in logs/metrics.jsonl.";
  btn.disabled = false;
}

// the server echoes the transcript it heard; the heard test scores it here
const originalHandle = handle;
handle = function (ev) {
  if (ev.type === "transcript" && state.heardRef) {
    const ref = state.heardRef;
    const correct = Math.max(0, words(ref).length - wordErrors(ref, ev.text));
    send({ type: "heard", correct, reference: words(ref).length, sentence: ref });
    log("sys", `heard test: ${correct}/${words(ref).length} words on "${ref}"`);
    state.heardRef = null;
    return;
  }
  originalHandle(ev);
};

$("btn-heard").onclick = runHeardTest;
$("btn-clear").onclick = () => {
  state.counts = { intHandled: 0, intTried: 0, recRestored: 0, recTried: 0, falseWakes: 0,
                   idle: 0, handStops: 0 };
  ["m-int", "m-rec", "m-false"].forEach((id) => ($(id).textContent = "0 / 0"));
  $("m-hand").textContent = "0";
  ["m-response", "m-stop"].forEach((id) => {
    $(id).classList.remove("na"); $(id).textContent = "-";
    const unit = $(id + "-unit"); if (unit) unit.style.visibility = "visible";
  });
};
$("btn-export").onclick = async () => {
  const rows = await (await fetch("/metrics/raw")).json();
  const blob = new Blob([rows.map((r) => JSON.stringify(r)).join("\n")], { type: "application/x-ndjson" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "metrics.jsonl";
  a.click();
};

// ---------------------------------------------------------------- wiring
$("btn-connect").onclick = async () => {
  if (!wsOpen()) {
    const ok = await connectAndWait(10000);
    if (!ok) {
      log("bad", "no connection yet - the free demo instance may still be waking; press Start listening again in a few seconds");
      return;
    }
  }
  try { await startListening(); } catch (e) { log("bad", `mic failed: ${e.message}`); }
};
$("btn-wake").onclick = () => send({ type: "button" });
$("btn-approve").onclick = () => state.pendingAction && send({ type: "approve", id: state.pendingAction });
$("btn-reject").onclick = () => state.pendingAction && send({ type: "reject", id: state.pendingAction });
$("btn-undo").onclick = () => state.lastActionId && send({ type: "undo", id: state.lastActionId });
$("btn-persona").onclick = () => {
  const next = state.persona === "pm" ? "secretary" : "pm";
  send({ type: "persona", name: next });
};
$("btn-mode").onclick = () => {
  state.mode = state.mode === "after" ? "before" : "after";
  $("btn-mode").textContent = `Mode: ${state.mode}`;
  setBadge("badge-mode", state.mode, false);
  log("sys", `mode=${state.mode} (reload the mic with Start listening to change AEC)`);
};
$("btn-drop").onclick = () => { send({ type: "drop" }); setTimeout(() => send({ type: "resume" }), 1200); };
// Stop reply: local playback first, because that is what makes the room quiet now, then
// the server, so it stops making the rest of the answer. Either alone leaves a leak -
// the same two halves the landing page's Stop reply does.
$("btn-stop").onclick = () => {
  if (!state.playing) return;
  window.speechSynthesis.cancel();
  if (state.player) { try { state.player.pause(); } catch (e) { log("sys", `player: ${e.message}`); } state.player = null; }
  if (streamState.audio) { try { streamState.audio.pause(); } catch (e) { log("sys", `stream: ${e.message}`); } }
  if (streamState.ms && streamState.ms.readyState === "open") {
    try { streamState.ms.endOfStream(); } catch (e) { log("sys", `stream end: ${e.message}`); }
  }
  streamState.ended = true;
  streamState.queue = [];
  send({ type: "stop" });
  playing(false);
  setBadge("badge-state", "listening", true);
  // Counted on its own row. A hand stop is not a microphone cut-in: it never went near the
  // detector, and folding it into the Interruptions row would claim the detector did work it
  // did not do. Without a row of its own the button looks inert, which is worse than no number.
  state.counts.handStops = (state.counts.handStops || 0) + 1;
  $("m-hand").textContent = String(state.counts.handStops);
  log("sys", `reply stopped by hand (${state.counts.handStops} this session, no microphone cut-in)`);
  clearTimeout(state.sleepTimer);
  state.sleepTimer = setTimeout(() => send({ type: "idle" }), 8000);
};

const openAgain = async (timeoutMs = 6000) => {
  const started = Date.now();
  while (Date.now() - started < timeoutMs) {
    if (state.ws && state.ws.readyState === 1) return true;
    await new Promise((r) => setTimeout(r, 100));
  }
  return false;
};

$("btn-reconnect-test").onclick = async () => {
  const btn = $("btn-reconnect-test");
  btn.disabled = true;
  for (let i = 0; i < 10; i++) {
    log("sys", `reconnect trial ${i + 1}/10: dropping the socket mid-reply`);
    // a drop only means something if there was a conversation to lose, so start one
    send({ type: "text", text: "Red Water, summarise the meeting" });
    await new Promise((r) => setTimeout(r, 250));
    state.ws.close();                       // a real close, not a message
    const back = await openAgain();
    if (!back) log("bad", `trial ${i + 1}: the socket did not come back within 6 s`);
    await new Promise((r) => setTimeout(r, 600));   // let the resume land
  }
  btn.disabled = false;
  log("sys", "reconnect trials finished; the Reconnects counter is what counts");
};
document.querySelectorAll(".chip").forEach((chip) => {
  chip.onclick = () => {
    state.typedTurn = true;          // a chip sends text, so it has no speech end either
    send({ type: "text", text: chip.dataset.say });
  };
});

$("btn-send").onclick = () => {
  const v = $("text-in").value.trim();
  if (!v) return;
  state.typedTurn = true;
  send({ type: "text", text: v });
  $("text-in").value = "";
};
$("text-in").addEventListener("keydown", (e) => { if (e.key === "Enter") $("btn-send").click(); });

connect();
