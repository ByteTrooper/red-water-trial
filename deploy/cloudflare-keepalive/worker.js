/**
 * Keep the Red Water demo awake.
 *
 * A free Render web service stops after 15 minutes without traffic, and the next
 * request then waits for the instance to boot and load the recogniser. A ping every
 * five minutes stays well inside that window and costs nothing: 288 requests a day
 * against Cloudflare's 100,000, and one cron trigger against the five a free account
 * gets.
 *
 * The ping needs no credential on purpose. /health is the one path the demo answers
 * without the shared login, so no password is stored in this Worker. A 401 or a
 * redirect means the deployment changed shape, and is logged as a failure rather than
 * followed.
 *
 * The same check runs on a normal request, so opening the Worker's own URL reports
 * what the last ping saw.
 */
const TARGET = "https://redwater-demo.onrender.com/health";
const TIMEOUT_MS = 60000;

async function check(at) {
  const started = Date.now();
  const line = { at, target: TARGET };
  try {
    const response = await fetch(TARGET, {
      method: "GET",
      redirect: "manual",
      headers: { "user-agent": "redwater-keepalive/1" },
      signal: AbortSignal.timeout(TIMEOUT_MS),
    });
    line.status = response.status;
    line.ms = Date.now() - started;
    line.body = (await response.text()).slice(0, 80);
    if (response.status !== 200) line.problem = "not 200, so the demo is not answering as expected";
  } catch (error) {
    line.ms = Date.now() - started;
    line.problem = `${error && error.name ? error.name : "error"}: ${error && error.message ? error.message : error}`;
  }
  if (line.problem) console.error(JSON.stringify(line));
  else console.log(JSON.stringify(line));
  return line;
}

export default {
  async scheduled(event, env, ctx) {
    ctx.waitUntil(check(new Date(event.scheduledTime).toISOString()));
  },

  async fetch(request) {
    const result = await check(new Date().toISOString());
    return new Response(JSON.stringify(result, null, 2) + "\n", {
      status: result.status === 200 ? 200 : 502,
      headers: { "content-type": "application/json; charset=utf-8", "cache-control": "no-store" },
    });
  },
};
