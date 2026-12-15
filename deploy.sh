#!/bin/bash
# Скрипт автоматического деплоя Ozon PVZ HR Bot
# Запуск: bash deploy.sh

set -e

echo "🚀 Начинаем деплой Ozon PVZ HR Bot..."

# Обновляем систему
echo "📦 Обновляем систему..."
apt update && apt upgrade -y

# Устанавливаем Python и зависимости
echo "🐍 Устанавливаем Python..."
apt install -y python3 python3-pip python3-venv git

# Клонируем репозиторий
echo "📥 Клонируем репозиторий..."
cd /opt
git clone https://github.com/nskroom-droid/ozon-pvz-hr-bot.git
cd ozon-pvz-hr-bot

# Создаём виртуальное окружение
echo "🔧 Создаём виртуальное окружение..."
python3 -m venv venv
source venv/bin/activate

# Устанавливаем зависимости
echo "📚 Устанавливаем зависимости..."
pip install --upgrade pip
pip install -r requirements.txt

# Создаём папку data
mkdir -p data

# Создаём systemd сервис для автозапуска
echo "⚙️ Настраиваем автозапуск..."
cat > /etc/systemd/system/ozon-bot.service << 'EOF'
[Unit]
Description=Ozon PVZ HR Bot
After=network.target

[Service]
Type=simple
User=root
WorkingDirectory=/opt/ozon-pvz-hr-bot
Environment="PATH=/opt/ozon-pvz-hr-bot/venv/bin"
ExecStart=/opt/ozon-pvz-hr-bot/venv/bin/python bot.py
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
EOF

# Активируем сервис
systemctl daemon-reload
systemctl enable ozon-bot
systemctl start ozon-bot

echo ""
echo "✅ Деплой завершён!"
echo ""
echo "📊 Статус бота: systemctl status ozon-bot"
echo "📋 Логи: journalctl -u ozon-bot -f"
echo "🔄 Перезапуск: systemctl restart ozon-bot"
echo "⏹️ Остановка: systemctl stop ozon-bot"
echo ""
echo "🤖 Бот работает в фоне 24/7!"
