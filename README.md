# 🤖 Ozon ПВЗ HR Bot

Telegram-бот для подбора персонала на пункты выдачи заказов Ozon по Свердловской области.

## 📋 Возможности

### Для соискателей:
- 🔍 Поиск вакансий по городу и конкретному ПВЗ
- ✅ Отклик на вакансию с сопроводительным письмом
- 📄 Отслеживание статуса откликов
- 👤 Личный профиль

### Для работодателей (админов):
- ➕ Создание вакансий для конкретных ПВЗ
- 📍 Добавление новых пунктов выдачи
- 👥 Просмотр откликов на вакансии
- ✅/❌ Управление статусами откликов
- 📊 Общая статистика

## 🚀 Быстрый старт

### 1. Клонировать репозиторий
```bash
git clone https://github.com/nskroom-droid/ozon-pvz-hr-bot.git
cd ozon-pvz-hr-bot
```

### 2. Установить зависимости
```bash
pip install -r requirements.txt
```

### 3. Настроить окружение
```bash
cp .env.example .env
```

Отредактируйте `.env`:
- `BOT_TOKEN` — токен от [@BotFather](https://t.me/BotFather)
- `ADMIN_IDS` — ваш Telegram ID (узнать у [@userinfobot](https://t.me/userinfobot))
- `GROUP_CHAT_ID` — ID группы для уведомлений (необязательно)

### 4. Запустить бота
```bash
python bot.py
```

## 📁 Структура проекта

```
ozon-pvz-hr-bot/
├── bot.py              # Точка входа
├── config.py           # Конфигурация
├── database.py         # Работа с SQLite
├── data_loader.py      # Загрузка ПВЗ из JSON
├── keyboards.py        # Клавиатуры
├── handlers/
│   ├── common.py       # Общие команды (/start, /help)
│   ├── applicant.py    # Логика соискателя
│   └── admin.py        # Логика админа
├── data/
│   └── pvz_sverdlovsk.json  # База ПВЗ Свердловской области
├── requirements.txt
├── .env.example
└── README.md
```

## 🗺 ПВЗ в базе

Бот уже содержит 26 пунктов выдачи по Свердловской области:
- **Екатеринбург** — 12 ПВЗ
- **Нижний Тагил** — 3 ПВЗ
- **Каменск-Уральский** — 2 ПВЗ
- **Первоуральск** — 2 ПВЗ
- **Серов** — 2 ПВЗ
- **Верхняя Пышма** — 1 ПВЗ
- **Берёзовский** — 1 ПВЗ
- **Асбест** — 1 ПВЗ
- **Ревда** — 1 ПВЗ
- **Полевской** — 1 ПВЗ

Админ может добавлять новые ПВЗ прямо через бота.

## 🔧 Деплой

### На VPS (рекомендуется):
```bash
# Установить Python 3.11+
sudo apt update && sudo apt install python3.11 python3-pip

# Клонировать и настроить
git clone https://github.com/nskroom-droid/ozon-pvz-hr-bot.git
cd ozon-pvz-hr-bot
pip install -r requirements.txt
cp .env.example .env
nano .env  # заполнить токены

# Запустить через systemd или screen
screen -S bot python3 bot.py
```

### Через Docker (опционально):
```dockerfile
FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt
COPY . .
CMD ["python", "bot.py"]
```

## 📱 Telegram-группа

Для привязки группы:
1. Добавьте бота в группу
2. Дайте ему права администратора
3. Узнайте ID группы (через бота @getidsbot)
4. Укажите ID в `.env` как `GROUP_CHAT_ID`

## 📄 Лицензия

MIT
