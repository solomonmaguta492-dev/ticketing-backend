# TiketiHub Backend

FastAPI backend for TiketiHub, an event booking and ticketing app.

## Tech stack

- FastAPI
- SQLAlchemy 2.0 (SQLite by default)
- Pydantic v2 and pydantic-settings
- pytest

## Project structure

```
app/
  main.py        FastAPI app, CORS, /health, creates tables on startup
  config.py      Settings loaded from .env
  database.py    Engine, SessionLocal, Base, get_db dependency
  models/        User, Event, Booking
  schemas/       Pydantic Create and Read schemas
  routers/       API routers (none yet)
tests/
  test_health.py
```

## Setup

1. Create and activate a virtual environment (Python 3.11+):

   ```bash
   python -m venv venv
   # Windows
   venv\Scripts\activate
   # macOS / Linux
   source venv/bin/activate
   ```

2. Install dependencies:

   ```bash
   pip install -r requirements.txt
   ```

3. Create your `.env` file from the example and set a real `SECRET_KEY`:

   ```bash
   cp .env.example .env
   ```

   | Variable       | Default                      | Description                     |
   | -------------- | ---------------------------- | ------------------------------- |
   | `DATABASE_URL` | `sqlite:///./tiketihub.db`   | SQLAlchemy database URL         |
   | `SECRET_KEY`   | `change-me`                  | Secret used for signing tokens  |
   | `MOCK_MODE`    | `false`                      | Enable mock behaviour           |

4. Run the dev server:

   ```bash
   uvicorn app.main:app --reload
   ```

   The API runs at http://localhost:8000, with interactive docs at http://localhost:8000/docs.
   Tables are created automatically on startup.

5. Check it works:

   ```bash
   curl http://localhost:8000/health
   # {"status": "ok"}
   ```

## Running tests

```bash
pytest
```

## CORS

The frontend dev server at `http://localhost:5173` is allowed by default.
