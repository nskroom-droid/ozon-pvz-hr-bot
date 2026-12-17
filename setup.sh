#!/usr/bin/env bash
# setup.sh - deploy ozon-pvz-hr-bot on clean Ubuntu (Aeza VPS)
set -euo pipefail
APP_DIR=/opt/ozon-pvz-hr-bot
DOMAIN="${DOMAIN:-}"
DUCK_TOKEN="${DUCK_TOKEN:-}"
echo "=== 1/7 env check ==="
[ "$(id -u)" = "0" ] || { echo "run as root"; exit 1; }
command -v apt >/dev/null || { echo "Ubuntu/Debian required"; exit 1; }
if [ -z "$DOMAIN" ]; then read -rp "DuckDNS subdomain (e.g. pvz-hr): " SUB; DOMAIN="${SUB}.duckdns.org"; fi
if [ -z "$DUCK_TOKEN" ]; then read -rp "DuckDNS token: " DUCK_TOKEN; fi
SUB="${DOMAIN%%.duckdns.org}"
echo "=== 2/7 packages ==="
export DEBIAN_FRONTEND=noninteractive
apt update -qq
apt install -y -qq python3 python3-venv python3-pip curl unzip ufw gnupg
echo "=== 3/7 DuckDNS ==="
mkdir -p /root/duckdns
echo "=== 4/7 app files ==="
mkdir -p "$APP_DIR"
unzip -oq ./pvz_api.zip -d "$APP_DIR"
cd "$APP_DIR"
python3 -m venv venv
./venv/bin/pip install -q --upgrade pip
./venv/bin/pip install -q -r requirements.txt
echo "=== 5/7 .env ==="
if [ ! -f .env ]; then
  cp .env.example .env
  read -rp "BOT_TOKEN: " BT
  read -rp "HR_CHAT_ID (0 if none): " HC
  HR_SECRET=$(openssl rand -hex 24)
  sed -i "s|^BOT_TOKEN=.*|BOT_TOKEN=$BT|" .env
  sed -i "s|^HR_CHAT_ID=.*|HR_CHAT_ID=$HC|" .env
  sed -i "s|^HR_SECRET=.*|HR_SECRET=$HR_SECRET|" .env
  echo "WEBAPP_URL=https://$DOMAIN" >> .env
fi
echo "=== 6/7 systemd ==="
cp ozon-bot.service /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now ozon-bot
sleep 3
systemctl is-active --quiet ozon-bot || { journalctl -u ozon-bot -n 20 --no-pager; exit 1; }
echo "=== 7/7 Caddy ==="
if ! command -v caddy >/dev/null; then
  apt install -y -qq caddy
fi
cat > /etc/caddy/Caddyfile <<EOF
$DOMAIN {
  reverse_proxy 127.0.0.1:8080
}
EOF
systemctl restart caddy
ufw allow 22/tcp >/dev/null
ufw allow 80/tcp >/dev/null
ufw allow 443/tcp >/dev/null
ufw --force enable >/dev/null
echo "=== 8/9 duckdns cron ==="
CRON_LINE="*/5 * * * * curl -s \"https://www.duckdns.org/update?domains=$SUB&token=$DUCK_TOKEN&ip=\" >/dev/null"
( crontab -l 2>/dev/null | grep -v duckdns; echo "$CRON_LINE" ) | crontab -
echo "=== 9/9 check ==="
echo "setup done"
