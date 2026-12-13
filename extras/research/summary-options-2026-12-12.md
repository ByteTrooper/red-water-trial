# Meeting recap: model-based options (checked 2026-12-12)

Baseline: the rule-based recap (branch recap-rules) stays the default. Every item cites a transcript line. A model option is an add-on, never a replacement.

## A. Local model (nothing leaves the machine)

| Option | Size (Q4) | Licence | Pi 5 speed | Quality risk |
|---|---|---|---|---|
| Qwen2.5-1.5B-Instruct GGUF via llama.cpp or ollama | ~0.94-1.07 GB | Apache-2.0 (the 3B variant is NOT; check the card) | ~10-12 tok/s decode, 30-72 tok/s prompt | Fair on short transcripts; paraphrases and can invent owners or dates |
| Qwen2.5-3B / Phi-3.5-mini (3.8B, MIT) | ~2-2.4 GB | check each card | roughly half the 1.5B speed (estimate, not measured here) | Better; still unreliable on long input |
| Llama 3.2 1B/3B | ~0.8-2 GB | Llama community licence (use restrictions) | not looked up | Similar to Qwen at the same size |

Verified numbers: Pi 5, Qwen2.5-1.5B, llama.cpp. Arm's study gives Q4_0 at 10.5 tok/s (1 thread) and 12.4 (2 threads). A separate test gives Q4_K_M at 9.97 and an ollama test gives 10.3. Sources: learn.arm.com roofline learning path, stratospherelinuxips.readthedocs.io, medium Pi 5 posts. These are blog-grade results with different quantisation and thread settings, not a controlled comparison.
Laptop CPU: I found no published figure for a specific laptop. Typical modern x86/Apple-silicon CPUs are several times a Pi 5, but treat that as an estimate and measure on the real machine.
Licences above are from memory except where stated; confirm on each model card before shipping.

Practical cost: a 20-minute meeting is ~3-4k transcript tokens. At 30-70 tok/s prompt processing on a Pi 5 that is 1-2 minutes of prefill, plus ~10 s per 100 output tokens. On a laptop it is tolerable. Do it after the meeting, not live.

Quality risk and mitigation: small models hallucinate. Require JSON output of {text, line}, and drop any item whose line number does not exist or whose key words are absent from that line. That keeps the "traceable to a said sentence" rule.

## B. External providers, user-supplied key only

Read from each provider's own docs on 2026-12-12. Terms change; re-check before shipping.

- **Google Gemini API** (aistudio.google.com/docs/pricing). A Free tier exists, listing "Free input & output tokens" on a subset of models. The pricing page shows "Used to improve our products: Yes" for free-tier models (verified). So free-tier transcripts may be used for product improvement. Numeric free limits are not on the pricing page (I did not check the separate rate-limits page). Verdict: free, but not private. Do not send meeting text on it unless the user accepts that.
- **Groq** (console.groq.com/docs/rate-limits). The rate-limit page lists base limits for the "Developer plan" and does not describe a free plan. Over quota gives HTTP 429 with a `retry-after` header. The data page links to a Zero Data Retention setting. The retention default and the training statement were inconsistent or unconfirmed from Groq's own pages (only secondary sources). Verdict: do NOT call it free; unverified.
- **OpenRouter** (openrouter.ai/docs/api-reference/limits). `:free` models: 20 requests/min; 50 requests/day if under 10 credits ever bought, 1000/day otherwise. Exceeding gives 429 (`rate_limit_exceeded`). A negative balance can give 402, even for free models. Data policy depends on the upstream model and provider, which I did not verify. Verdict: usable at low volume; privacy unverified.
- **OpenAI** (developers.openai.com/api/docs/guides/your-data). API data is not used for training unless opted in. Abuse-monitoring logs are kept up to 30 days by default. The page mentions no free tier or credits. Verdict: do not call it free; paid, reasonable privacy default.

Quota failure behaviour is the same everywhere: 429 (sometimes 402) with a retry hint. The design must treat both as a normal state.

## C. Proposed design (server-side only)

1. **Keys**: read from server environment only (e.g. RECAP_PROVIDER, RECAP_API_KEY). Never sent to the browser, never logged, never in the repo. The UI can only see a boolean "key configured".
2. **Default is local-only**: rule-based recap, no network. A local model is an opt-in flag. An external provider needs both a key and an explicit per-session toggle, off by default.
3. **Visible badge** on the recap panel from the server's `method` field: "Rule-based (local)", "Local model: qwen2.5-1.5b (local)", or "External: <provider> (leaves this machine)". The rule-based `method` field already exists.
4. **Exact moments data leaves**: only when the user presses "Improve recap" with an external provider active. Then the transcript text (numbered lines) is sent in one HTTPS request to that provider's API. Never sent: audio, any raw recording, other sessions, keys of other providers. Live capture, the rule-based recap and the live transcript never trigger a call. Show a confirm dialog naming the provider and line count the first time per session.
5. **Failure handling**: missing key means the button is disabled with "No key configured on the server"; the rule-based recap is still shown. 429/402/timeout/5xx means show the rule-based recap plus a notice "provider quota or error, showing local recap", honour `retry-after`, no automatic retries beyond one, never block the meeting.
6. **Verification**: model output must be JSON {text, line}. Reject items whose line is out of range or whose content words are not in that line. Items that pass are labelled with the badge; anything else falls back to the rule items.
7. **Privacy copy**: the UI states the provider's retention/training terms only as of a dated, linked doc. For Gemini free tier it must say content may be used to improve products.
