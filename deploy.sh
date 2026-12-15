#!/usr/bin/env bash
# Автоматический деплой Ozon ПВЗ HR Bot на Ubuntu.
set -euo pipefail

APP_DIR="/opt/ozon-pvz-hr-bot"
REPO="https://github.com/nskroom-droid/ozon-pvz-hr-bot.git"
SERVICE="ozon-bot"

echo "=== 1. Системные пакеты ==="
apt-get update -qq
apt-get install -y -qq python3 python3-venv python3-pip git

echo "=== 2. Код ==="
if [ -d "$APP_DIR/.git" ]; then
    cd "$APP_DIR"
    git fetch --all -q
    git reset --hard origin/main -q
else
    rm -rf "$APP_DIR"
    git clone -q "$REPO" "$APP_DIR"
    cd "$APP_DIR"
fi

echo "=== 3. Виртуальное окружение ==="
python3 -m venv venv
./venv/bin/pip install --upgrade pip -q
./venv/bin/pip install -r requirements.txt -q

echo "=== 4. Проверка .env ==="
if [ ! -f .env ]; then
    echo "❌ Файл .env не найден в $APP_DIR"
    exit 1
fi

echo "=== 5. Служба systemd ==="
cat > /etc/systemd/system/${SERVICE}.service <<EOF
[Unit]
Description=Ozon PVZ HR Bot
After=network.target

[Service]
Type=simple
User=root
WorkingDirectory=${APP_DIR}
ExecStart=${APP_DIR}/venv/bin/python ${APP_DIR}/bot.py
Restart=always
RestartSec=10
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable ${SERVICE} -q
systemctl restart ${SERVICE}

sleep 3
echo "=== 6. Статус ==="
systemctl status ${SERVICE} --no-pager -l || true
echo
echo "✅ Готово. Логи: journalctl -u ${SERVICE} -f"
