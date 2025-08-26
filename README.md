# Telegram Entrepreneurship Content Bot

Овој бот автоматски објавува уникатни совети/идеи за претприемништво на твој Telegram канал и ти овозможува да управуваш со редица на идеи.

## Клучни можности
- `/addidea <текст>` – додај нова идеја/совет
- `/listideas` – види ги следните 10 идеи (необјавени)
- `/delidea <id>` – избриши идеја
- `/postnow` – веднаш објави ја следната идеја во редицата
- `/schedule_daily HH:MM` – дневно автоматско објавување (серверско време)
- `/unschedule` – стопирај распоред
- SQLite база (`data.db`) за чување идеи и статуси

## Брз почеток (локално)
1. Инсталирај Python 3.9+.
2. Креирај бот преку **@BotFather** → `/newbot` → земи **TELEGRAM_TOKEN`**.
3. Креирај Telegram **канал** (Public или Private) и додади го ботот како **Admin** со дозвола да `Post Messages`.
4. Пронајди го `CHANNEL_ID` (пример: `-1001234567890`). Најлесно е со додавање на ботот во каналот како админ и користење на сервис-бот како @userinfobot или со краток сопствен скрипт; важно е ID-то да е негативен број.
5. Превземи ги датотеките од оваа папка и инсталирај зависности:
   ```bash
   pip install -r requirements.txt
   ```
6. Постави варијабли на околина и стартувај:
   ```bash
   export TELEGRAM_TOKEN=XXX
   export CHANNEL_ID=-100XXXXXXXXXX
   # опционално
   export ADMIN_USERNAMES=myusername,coadmin
   python bot.py
   ```

## Seed содржина
Можеш да внесеш иницијален сет идеи преку `ideas_seed.csv` со колона `text`.
Пример:
```csv
text
Минимум валиден производ (MVP) тестирај го со 5 клиенти пред да инвестираш повеќе.
Разговарај со корисници секоја недела: прашај што ги фрустрира денес.
Постави ценовен експеримент: 3 пакети, следи кој најмногу конвертира.
```

Кога ќе стартува ботот, ќе ја внесе оваа датотека во базата и ќе ја избрише (за да не се дуплира).

## Деплој (пример: Docker)
Создади image и пушти container:
```dockerfile
FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY bot.py .
ENV DB_PATH=/app/data.db
CMD ["python", "bot.py"]
```
И потоа:
```bash
docker build -t tg-entre-bot .
docker run -e TELEGRAM_TOKEN=XXX -e CHANNEL_ID=-100XXXXXXXXXX -e ADMIN_USERNAMES=myuser -v $PWD/data:/app tg-entre-bot
```

## Белешки
- Ботот користи **polling** (едноставно за старт). За продукција можеш да поставиш **webhook** (вид PTB документација).
- Осигурај се ботот да е **Admin** во каналот, инаку ќе добиеш `403 Forbidden` при објавување.
- `ADMIN_USERNAMES` ти дава контролa кој може да манипулира со идеите/распоредот.
- Форматирањето на објавите е во `format_post()` – слободно среди хаштагови/стил.
- Ако планираш дистрибуирање на исти идеи на повеќе канали, предложливо е да имаш посебни бази или ознаки по канал.
