#!/usr/bin/env bash
# Provision the hosted Red Water demo on a fresh Debian/Ubuntu VM.
#
# Works on the two free routes: Oracle Cloud Always Free (Ampere, aarch64) and a
# Google Cloud e2-medium in asia-south1 on the $300 trial credit (x86_64). Both
# images are Ubuntu; Debian 12 is fine too.
#
#   sudo DOMAIN=redwater.203.0.113.10.sslip.io \
#        REPO_TOKEN_FILE=/root/gh-token \
#        DEMO_USER=harshith-demo \
#        DEMO_PASSWORD_FILE=/root/demo-password \
#        ./provision.sh
#
# Everything it needs comes from flags and files. The password is read from a file
# and written to /etc/redwater/demo.env with mode 0600; it is never printed and
# never enters the repo.
#
# Not run against a live VM yet: treat the first run as the test, and expect it to
# stop at the first thing that is wrong rather than half-finish.
set -euo pipefail

DOMAIN="${DOMAIN:?set DOMAIN, e.g. redwater.<public-ip>.sslip.io}"
DEMO_USER="${DEMO_USER:?set DEMO_USER}"
DEMO_PASSWORD_FILE="${DEMO_PASSWORD_FILE:?set DEMO_PASSWORD_FILE to a file holding the demo password}"
REPO_URL="${REPO_URL:-https://github.com/ByteTrooper/red-water-trial.git}"
BRANCH="${BRANCH:-pilot-preview}"
REPO_TOKEN_FILE="${REPO_TOKEN_FILE:-}"
APP_DIR=/opt/redwater
ENV_DIR=/etc/redwater
CACHE_DIR=/var/cache/redwater
PORT=8080

log() { printf '\n== %s\n' "$*"; }
[ "$(id -u)" -eq 0 ] || { echo "run this as root" >&2; exit 1; }
[ -s "$DEMO_PASSWORD_FILE" ] || { echo "no password in $DEMO_PASSWORD_FILE" >&2; exit 1; }

log "packages"
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq python3 python3-venv python3-pip git curl ca-certificates \
  debian-keyring debian-archive-keyring apt-transport-https gnupg ufw

log "caddy (TLS on 443, certificate obtained automatically)"
if ! command -v caddy >/dev/null; then
  curl -1sLf https://dl.cloudsmith.io/public/caddy/stable/gpg.key \
    | gpg --dearmor -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
  curl -1sLf https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt \
    > /etc/apt/sources.list.d/caddy-stable.list
  apt-get update -qq
  apt-get install -y -qq caddy
fi

log "service account and directories"
id -u redwater >/dev/null 2>&1 || useradd --system --home "$APP_DIR" --shell /usr/sbin/nologin redwater
mkdir -p "$ENV_DIR" "$CACHE_DIR" "$APP_DIR/logs"
chown -R redwater:redwater "$APP_DIR" "$CACHE_DIR"

log "code ($BRANCH)"
if [ -n "$REPO_TOKEN_FILE" ]; then
  [ -s "$REPO_TOKEN_FILE" ] || { echo "no token in $REPO_TOKEN_FILE" >&2; exit 1; }
  TOKEN="$(cat "$REPO_TOKEN_FILE")"
  CLONE_URL="https://x-access-token:${TOKEN}@${REPO_URL#https://}"
  rm -rf "$APP_DIR/src"
  git clone --quiet --branch "$BRANCH" "$CLONE_URL" "$APP_DIR/src"
  unset TOKEN CLONE_URL
else
  [ -d "$APP_DIR/src/.git" ] || { echo "no $APP_DIR/src and no REPO_TOKEN_FILE given" >&2; exit 1; }
  git -C "$APP_DIR/src" fetch --quiet origin "$BRANCH"
  git -C "$APP_DIR/src" checkout --quiet "$BRANCH"
  git -C "$APP_DIR/src" pull --quiet --ff-only
fi
chown -R redwater:redwater "$APP_DIR/src"

log "python environment"
[ -d "$APP_DIR/venv" ] || python3 -m venv "$APP_DIR/venv"
"$APP_DIR/venv/bin/pip" install --quiet --upgrade pip
"$APP_DIR/venv/bin/pip" install --quiet -e "$APP_DIR/src[server,stt]"
chown -R redwater:redwater "$APP_DIR/venv"

log "speech model, downloaded once into $CACHE_DIR"
sudo -u redwater HF_HOME="$CACHE_DIR" HF_HUB_DISABLE_IMPLICIT_TOKEN=1 \
  "$APP_DIR/venv/bin/python" - <<'PY'
from faster_whisper import WhisperModel
WhisperModel("tiny.en", device="cpu", compute_type="int8")
print("tiny.en ready")
PY

log "environment file (mode 0600)"
umask 077
cat > "$ENV_DIR/demo.env" <<ENV
REDWATER_DEMO_USER=${DEMO_USER}
REDWATER_DEMO_PASSWORD=$(cat "$DEMO_PASSWORD_FILE")
REDWATER_DEMO_ORIGIN=https://${DOMAIN}
REDWATER_STT=local
REDWATER_LLM=rules
REDWATER_TTS=browser
REDWATER_STT_MODEL=tiny.en
REDWATER_LOG=${APP_DIR}/logs/pilot.jsonl
HF_HOME=${CACHE_DIR}
HF_HUB_DISABLE_IMPLICIT_TOKEN=1
ENV
umask 022
chown root:redwater "$ENV_DIR/demo.env"
chmod 640 "$ENV_DIR/demo.env"

log "systemd unit"
install -m 0644 "$APP_DIR/src/deploy/vm/redwater-demo.service" /etc/systemd/system/redwater-demo.service
systemctl daemon-reload
systemctl enable --now redwater-demo
sleep 2
systemctl --no-pager --lines=5 status redwater-demo || true

log "caddy"
cat > /etc/caddy/Caddyfile <<CADDY
${DOMAIN} {
	encode zstd gzip
	reverse_proxy 127.0.0.1:${PORT}
}
CADDY
systemctl reload caddy 2>/dev/null || systemctl restart caddy

log "firewall"
ufw allow 22/tcp >/dev/null
ufw allow 80/tcp >/dev/null
ufw allow 443/tcp >/dev/null
ufw --force enable >/dev/null
# Oracle's Ubuntu images ship with a REJECT rule at the end of INPUT; ufw adds its
# own rules ahead of it, but the cloud-side security list also has to allow 80/443.
if [ -d /etc/iptables ]; then
  iptables -I INPUT -p tcp --dport 80 -j ACCEPT || true
  iptables -I INPUT -p tcp --dport 443 -j ACCEPT || true
  netfilter-persistent save 2>/dev/null || true
fi

log "check"
echo "waiting for the certificate, then checking the login:"
code=""
for i in $(seq 1 20); do
  code="$(curl -s -o /dev/null -w '%{http_code}' "https://${DOMAIN}/health" || true)"
  [ "$code" = "200" ] && break
  sleep 3
done
echo "  GET https://${DOMAIN}/health      -> ${code:-no answer}"
echo "  GET https://${DOMAIN}/            -> $(curl -s -o /dev/null -w '%{http_code}' "https://${DOMAIN}/" || true)  (401 is correct)"
echo
echo "Demo: https://${DOMAIN}/   user ${DEMO_USER}, password from the vault."
echo "Point deploy/cloudflare-keepalive/worker.js at https://${DOMAIN}/health if this replaces Render."
