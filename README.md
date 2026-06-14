# AI Client Report Generator

Автоматическое формирование PDF-отчётов с помощью ИИ (OpenAI / Claude через [ProxyAPI](https://proxyapi.ru)).  
**Основной интерфейс — Telegram-бот.**

## Возможности

- **Telegram-бот** — пошаговое создание отчётов, отправка PDF в чат
- Три типа отчётов: **standard**, **design**, **product**
- Генерация изображений через OpenAI Images (ProxyAPI)
- PDF из HTML-шаблонов (Jinja2 + WeasyPrint)
- CLI и REST API (опционально)

## Структура проекта

```
├── main.py                 # Точка входа (бот по умолчанию)
├── bot/
│   ├── handlers.py         # Обработчики команд и диалогов
│   ├── keyboards.py        # Inline-клавиатуры
│   ├── runner.py           # Запуск бота
│   └── states.py           # Состояния ConversationHandler
├── app.py                  # Flask API
├── templates/              # HTML-шаблоны PDF
├── reports/                # PDF и images/
└── utils/                  # ИИ, PDF, изображения
```

## Установка

```powershell
pip install -r requirements.txt
copy .env.example .env
```

Заполните `.env`:
- `PROXYAPI_KEY` — ключ [ProxyAPI](https://proxyapi.ru)
- `TELEGRAM_BOT_TOKEN` — токен от [@BotFather](https://t.me/BotFather)

### Переменные окружения

| Переменная | Описание | По умолчанию |
|---|---|---|
| `TELEGRAM_BOT_TOKEN` | Токен Telegram-бота | — |
| `PROXYAPI_KEY` | Ключ ProxyAPI | — |
| `AI_PROVIDER` | Провайдер: `openai` / `claude` | `openai` |
| `OPENAI_MODEL` | Модель GPT | `gpt-4o-mini` |
| `OPENAI_IMAGE_MODEL` | Модель для design-mockup | `gpt-image-1.5` |
| `OPENAI_PRODUCT_IMAGE_MODEL` | Модель для карточки товара | `gpt-image-1` |

## Telegram-бот (основной режим)

```powershell
python main.py
```

### Команды бота

| Команда | Действие |
|---|---|
| `/start` | Выбор типа отчёта |
| `/help` | Справка |
| `/cancel` | Отмена текущего действия |

### Сценарии

**1. Отчёт по диалогу (standard)**
1. `/start` → «Отчёт по диалогу с клиентом»
2. Выбор провайдера: OpenAI или Claude
3. Отправьте транскрибацию текстом или `.txt` файлом
4. Получите PDF в чат

**2. Заказ дизайна (design)**
1. `/start` → «Отчёт по заказу дизайна сайта»
2. Отправьте транскрибацию
3. Получите PDF с AI mockup (1–2 мин)

**3. Карточка товара (product)**
1. `/start` → «Карточка товара для маркетплейса»
2. Введите название товара
3. Введите цену (например: `1 290 ₽`)
4. Получите PDF с AI-фоном

## CLI (опционально)

```powershell
python main.py --cli -f sample_dialog.txt
python main.py --cli -f sample_dialog_website.txt -t design
python main.py --cli -t product --product-name "Крем SPF 30" --price "1 290 ₽"
```

## Flask API (опционально)

```powershell
python main.py --api
```

**POST** `/generate-report`

```json
{
  "report_type": "standard",
  "dialog": "текст транскрибации...",
  "provider": "openai"
}
```

```json
{
  "report_type": "product",
  "product_name": "Увлажняющий крем GreenGlow SPF 30",
  "price": "1 290 ₽"
}
```

## Зависимости

- **python-telegram-bot** — Telegram-бот
- **openai** / **anthropic** — ИИ через ProxyAPI
- **jinja2** + **weasyprint** — PDF
- **flask** — REST API
- **python-dotenv** — конфигурация

## Примечания

- WeasyPrint на Windows работает без дополнительной настройки (v62+).
- Design и product отчёты используют только OpenAI.
- Документация ProxyAPI: [proxyapi.ru/docs](https://proxyapi.ru/docs)
