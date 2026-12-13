# Running the demo on a free VM instead of the free Render instance

Render's free plan is 0.1 CPU. The page is fine there, but the recogniser is not: a
nine-second clip took 0.36 s on a laptop, so on 0.1 CPU a turn costs seconds. A VM with
two real cores fixes that, and two of the free routes are real.

Everything on this page is prepared but not yet run against a live VM: there is no
account yet (checked the vault and the mailbox on 13 Dec 2026, neither Oracle Cloud nor
Google Cloud appears in either).

## What is already built

| File | What it does |
| --- | --- |
| `deploy/vm/provision.sh` | One command on a fresh Ubuntu 22.04/24.04 or Debian 12 box, ARM64 or x86_64: installs Python and Caddy, creates the `redwater` account, clones the branch, builds the venv with `.[server,stt]`, downloads `tiny.en`, writes `/etc/redwater/demo.env` (mode 0600, password from a file, never printed), installs and starts the systemd unit, puts Caddy in front on 443 with an automatic certificate, opens 22/80/443, then checks `/health` and `/`. |
| `deploy/vm/redwater-demo.service` | The unit it installs. Runs `python -m redwater.demo --site showcase --port 8080` as `redwater`, restarts forever, writes only to `logs/` and `/var/cache/redwater`. |

TLS without buying a domain: pass `DOMAIN=redwater.<public-ip>.sslip.io`. sslip.io
resolves that name to the address in it, so Let's Encrypt will issue a real certificate
for the box's own IP. The microphone needs a secure context, so plain HTTP is not an
option.

```bash
sudo DOMAIN=redwater.203.0.113.10.sslip.io \
     DEMO_USER=harshith-demo \
     DEMO_PASSWORD_FILE=/root/demo-password \
     REPO_TOKEN_FILE=/root/gh-token \
     ./deploy/vm/provision.sh
```

`/root/demo-password` holds the password from the vault entry "Red Water demo login";
`/root/gh-token` holds a read-only GitHub token for the private repo. Neither is ever
part of the repo, and the script prints neither.

## Route A: Oracle Cloud Always Free (ARM, the roomiest)

Ampere A1, up to 4 OCPU and 24 GB across always-free instances, 200 GB block storage,
about 10 TB egress a month, no expiry. Ubuntu 22.04 or 24.04 aarch64.

Two warnings that are real:

* **Out of host capacity.** ARM instances are frequently refused with "Out of host
  capacity" for hours or days in a region. Trying a different availability domain, or a
  different home region at signup, is the usual fix. This is the main reason not to
  depend on Oracle for a demo that has a date on it.
* **Idle reclamation.** Oracle's terms allow reclaiming an always-free instance that sits
  under roughly 20% CPU, network and memory for seven days. A demo box that mostly
  answers a health check is exactly that shape. Accept it as a demo box, keep nothing on
  it that is not in the repo, and expect it may disappear.

Also: Oracle's Ubuntu images block ports below 1024 in `iptables` as well as in the
security list. The script opens both; the cloud-side security list still has to be opened
by hand in the console (ingress TCP 80 and 443 from 0.0.0.0/0).

## Route B: Google Cloud trial credit (the one that will just work)

$300 of credit for 90 days, and an `e2-medium` (2 vCPU, 4 GB) in `asia-south1` (Mumbai)
runs 24/7 well inside it. No capacity lottery, and the latency from Bengaluru is a few
milliseconds instead of a round trip to Singapore.

* Machine type `e2-medium`, region `asia-south1`, image Ubuntu 24.04 LTS, 20 GB standard
  disk, allow HTTP and HTTPS in the firewall.
* Order of magnitude, not a quote: an e2-medium in asia-south1 is roughly $0.03-0.05 an
  hour, so about $25-35 a month with the disk, which leaves the credit good for the whole
  pilot and months after it. Check the current numbers on
  <https://cloud.google.com/compute/vm-instance-pricing> before relying on them.
* **Do not upgrade the billing account to paid.** The trial stays free until it is
  upgraded or the credit runs out; upgrading turns on real charges. The box can also be
  stopped between demos, which stops the clock.

The always-free `e2-micro` is not the answer: 1 GB of egress a month, a billed IPv4
address (about $3.65 a month), and only us-west1, us-central1 or us-east1, so every
request from India crosses an ocean.

## What only he can do

1. Create the account. Both routes want a card and a phone number for identity, and I
   will not attempt a signup that needs card details. Nothing is charged on the GCP
   trial until it is upgraded; Oracle Always Free does not charge for the free shapes.
2. Create the instance (Oracle: Ampere A1, Ubuntu 24.04 aarch64; GCP: the settings
   above), and open 80 and 443 in the cloud firewall.
3. Give me one of: an SSH key on the box, or the box's IP with a password. Then the
   command above is the whole deployment, and I verify it the same way the Render one was
   verified (401 without the login, 200 with it, the page rendering, the socket
   answering).

## When the demo moves

The Cloudflare Worker in `deploy/cloudflare-keepalive/` exists only because a free Render
instance sleeps. On a VM it is not needed; if the demo moves to a VM and Render is kept as
a fallback, point `TARGET` in `worker.js` at the host that is live, and keep the cron at
`*/5 * * * *`.
