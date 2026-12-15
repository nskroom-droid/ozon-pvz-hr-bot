# Ozon ПВЗ HR Bot

Telegram-бот подбора персонала на пункты выдачи заказов Ozon (Свердловская область).

## Возможности

**Работодатель**
- Создание вакансий с контактным лицом (имя + телефон)
- Список вакансий и откликов, приём/отклонение кандидатов
- Просмотр анкет «Ищу работу в ПВЗ»
- Добавление новых ПВЗ
- Статистика по базе

**Соискатель**
- Поиск вакансий по городу и ПВЗ
- Отклик на вакансию с сопроводительным письмом
- Анкета «Ищу работу в ПВЗ»: имя, телефон, дата рождения, город, опыт, гражданство, смены, желаемая зарплата, официальное трудоустройство, срок (1 день / 2 дня / постоянно)
- Просмотр своих анкет и откликов со статусами

## Структура

```
bot.py          — точка входа, все обработчики
config.py       — конфигурация из .env
database.py     — слой данных (SQLite), схема и миграции
data_loader.py  — загрузка ПВЗ из JSON
keyboards.py    — все клавиатуры и тексты кнопок
texts.py        — форматирование сообщений
data/           — база и справочник ПВЗ
```

## Установка

```bash
git clone https://github.com/nskroom-droid/ozon-pvz-hr-bot.git
cd ozon-pvz-hr-bot
cp .env.example .env
nano .env          # BOT_TOKEN, ADMIN_IDS
python3 -m venv venv
./venv/bin/pip install -r requirements.txt
./venv/bin/python bot.py
```

## Деплой на сервер

```bash
curl -O https://raw.githubusercontent.com/nskroom-droid/ozon-pvz-hr-bot/main/deploy.sh
bash deploy.sh
```

## Обновление

```bash
cd /opt/ozon-pvz-hr-bot && git pull && systemctl restart ozon-bot
```

## Логи

```bash
journalctl -u ozon-bot -f
```

## Архитектура обработчиков

Порядок регистрации в `bot.py` критичен:

1. Команды (`/start`, `/help`, `/cancel`)
2. **Кнопки главного меню** — всегда раньше состояний, иначе текст кнопки уйдёт в обработчик FSM
3. Callback-кнопки меню
4. Обработчики состояний (FSM)

Тексты кнопок вынесены в константы `keyboards.BTN_*` — одна точка правки.
