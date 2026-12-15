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
  main.py          FastAPI app, CORS, /health, routers, creates tables on startup
  config.py        Settings loaded from .env
  database.py      Engine, SessionLocal, Base, get_db dependency
  auth.py          Password hashing, JWT tokens, get_current_user, require_admin
  seed_admin.py    Creates or promotes the admin from ADMIN_EMAIL / ADMIN_PASSWORD
  models/          User, Event, Booking
  schemas/         Pydantic request and response schemas
  routers/
    auth.py        /auth: register, login, me
    events.py      /events: list, get, create, update, delete
    bookings.py    /bookings: book, my bookings, get, cancel, admin list
  mocks/           Sample events and bookings served when MOCK_MODE is true
docs/
  erd.dbml         Database schema for dbdiagram.io
tests/
  test_health.py
  test_auth.py
  test_events.py
  test_bookings.py
```

## Database design (ERD)

Data is stored in three Firestore collections, described in [`docs/erd.dbml`](docs/erd.dbml), which you can paste into [dbdiagram.io](https://dbdiagram.io) to view. All IDs are Firestore document IDs (strings).

ERD: <https://dbdiagram.io/d/6b219a08772b8213812a92e5>

- **users**: people who use the app. Email is unique. `auth_provider` is `email` or `google`, and Google users have no `password_hash`. `role` is `user` or `admin`.
- **events**: events that can be booked, with venue, category, date, price and ticket counts. `tickets_left` goes down as tickets are booked. `created_by` points to the admin who created the event.
- **bookings**: a user's tickets for one event, with `quantity` and `total_price`. `status` is `confirmed` or `cancelled`, and cancelling returns the tickets to the event.

Relationships: a user creates many events, a user has many bookings, and an event has many bookings.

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

   | Variable         | Default                      | Description                                        |
   | ---------------- | ---------------------------- | -------------------------------------------------- |
   | `DATABASE_URL`   | `sqlite:///./tiketihub.db`   | SQLAlchemy database URL                            |
   | `SECRET_KEY`     | `change-me`                  | Secret used for signing tokens                     |
   | `MOCK_MODE`      | `false`                      | Serve sample events and bookings instead of the DB |
   | `ADMIN_EMAIL`    | empty                        | Email of the admin account created by `seed_admin` |
   | `ADMIN_PASSWORD` | empty                        | Password for that admin account                    |

4. Create the admin account. Set `ADMIN_EMAIL` and `ADMIN_PASSWORD` in `.env`, then run:

   ```bash
   python -m app.seed_admin
   ```

   This creates the tables if needed and adds the admin. If a user with that email already exists, it is promoted to admin instead. Only admins can create, update and delete events.

5. Run the dev server:

   ```bash
   uvicorn app.main:app --reload
   ```

   The API runs at http://localhost:8000, with interactive docs at http://localhost:8000/docs.
   Tables are created automatically on startup.

6. Check it works:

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
