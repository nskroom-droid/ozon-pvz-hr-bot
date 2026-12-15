#!/bin/bash
# Скрипт автоматического деплоя Ozon ПВЗ HR Bot
# Использование: bash deploy.sh

set -e

echo "🚀 Установка Ozon ПВЗ HR Bot..."

# Обновление системы
echo "📦 Обновление системы..."
apt update && apt upgrade -y

# Установка Python 3.12 из deadsnakes PPA (Ubuntu 26.04 имеет 3.14, который не поддерживается pydantic)
echo "🐍 Установка Python 3.12..."
apt install -y software-properties-common
add-apt-repository -y ppa:deadsnakes/ppa
apt update
apt install -y python3.12 python3.12-venv python3.12-dev python3.12-distutils

# Установка git
echo "📥 Установка git..."
apt install -y git

# Клонирование репозитория
echo "📂 Клонирование репозитория..."
cd /opt
if [ -d "ozon-pvz-hr-bot" ]; then
    echo "Репозиторий уже существует, обновляем..."
    cd ozon-pvz-hr-bot
    git pull
else
    git clone https://github.com/nskroom-droid/ozon-pvz-hr-bot.git
    cd ozon-pvz-hr-bot
fi

# Создание виртуального окружения с Python 3.12
echo "🔧 Создание виртуального окружения..."
python3.12 -m venv venv
source venv/bin/activate

# Установка зависимостей
echo "📚 Установка зависимостей..."
pip install --upgrade pip
pip install -r requirements.txt

# Создание папки data
mkdir -p data

# Создание systemd службы
echo "⚙️ Настройка автозапуска..."
cat > /etc/systemd/system/ozon-bot.service << 'EOF'
[Unit]
Description=Ozon ПВЗ HR Bot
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

# Перезапуск службы
systemctl daemon-reload
systemctl enable ozon-bot
systemctl restart ozon-bot

echo ""
echo "✅ Ozon ПВЗ HR Bot установлен!"
echo ""
echo "📊 Статус: systemctl status ozon-bot"
echo "📋 Логи: journalctl -u ozon-bot -f"
echo "🔄 Перезапуск: systemctl restart ozon-bot"
echo "⏹ Остановка: systemctl stop ozon-bot"
echo ""
echo "💚 Бот работает 24/7!"