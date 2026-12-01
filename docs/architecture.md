# Архитектура

Синхронные HTTP-обработчики FastAPI выполняются в пуле веб-сервера. Расчёты Монте-Карло выполняет собственный пул из двух потоков. История сохраняется независимо от вкладки. Используйте один процесс Uvicorn, поскольку очередь, флаги отмены и восстановление статусов принадлежат процессу.

```mermaid
flowchart LR
  Browser["Браузер · Jinja2 / Fetch / Plotly"] --> API["FastAPI / Pydantic"]
  API --> Core["Математическое ядро"]
  API --> Store["Очередь и SQLAlchemy"]
  Store --> Core
  Store --> DB[(SQLite)]
  API --> Export["CSV / JSON / PDF"]
```

```mermaid
flowchart LR
  Matrices --> Codes
  Codes --> Messages
  Codes --> Experiments
  Decoders --> Messages
  Decoders --> Experiments
  Channels --> Messages
  Channels --> Experiments
```

```mermaid
erDiagram
  EXPERIMENTS {
    int id PK
    datetime created
    string status
    float progress
    json settings
    json parameters
    json results
    string error
  }
```

```mermaid
flowchart LR
  B["Браузер"] --> P["Порт из HADAMARD_PORT"]
  P --> U["Контейнер · Uvicorn · пользователь lab"]
  U --> V[("Именованный том · /app/data")]
  U --> H["Healthcheck · GET /api/health"]
```

Запуск сохраняет настройки до обработки. Последний завершённый пакет сбрасывается при отмене и штатном завершении процесса. После аварийного прерывания ранее сохранённые результаты остаются доступны. Повтор создаёт запись с новым ID и заново выполняет пакет расчётов.
