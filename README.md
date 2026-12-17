# TiketiHub API (backend)

The API for TiketiHub, an event booking and ticketing platform for Nairobi. It handles events, bookings and user accounts, and stores everything in Firebase Firestore.

The website that uses this API lives in [ticketing-app-frontend](https://github.com/solomonmaguta492-dev/ticketing-app-frontend).

## Live links

- API: https://ticketihub-backend.onrender.com
- Interactive API docs: https://ticketihub-backend.onrender.com/docs
- Website: https://ticketing-app-frontend-roan.vercel.app

The API runs on Render's free plan, so the first request after a quiet spell can take about a minute while it wakes up.

## Tech stack

- FastAPI and Uvicorn
- Firebase Firestore (users, events and bookings)
- Firebase Admin SDK to check Google sign-ins
- JWT tokens (PyJWT) and bcrypt password hashing
- Pydantic v2
- pytest with an in-memory fake Firestore
- GitHub Actions for tests, Render for hosting

## Run it on your computer

You need Python 3.12.

```bash
git clone https://github.com/solomonmaguta492-dev/ticketing-backend.git
cd ticketing-backend
python -m venv venv
source venv/bin/activate        # Windows Git Bash: source venv/Scripts/activate
pip install -r requirements.txt
cp .env.example .env
```

Put the Firebase service account key in the project folder as `serviceAccountKey.json`. Ask the team lead for it privately. It is in `.gitignore` and must never be committed.

Create the admin account, then start the server:

```bash
python -m app.seed_admin
uvicorn app.main:app --reload
```

Then open http://127.0.0.1:8000/docs.

### Environment variables

| Name | What it does |
| --- | --- |
| `SECRET_KEY` | Signs login tokens. Use a long random string: `python -c "import secrets; print(secrets.token_hex(32))"` |
| `MOCK_MODE` | `true` returns sample events without touching Firestore |
| `FIREBASE_PROJECT_ID` | The Firebase project, `tiketihub-7922d` |
| `FIREBASE_CREDENTIALS_PATH` | Path to the key file, `serviceAccountKey.json` locally |
| `ADMIN_EMAIL`, `ADMIN_PASSWORD` | The admin account that `seed_admin` creates |

Never commit your `.env` file or the key file.

## Endpoints

Full details, with a "Try it out" button for each one, are on the [live docs page](https://ticketihub-backend.onrender.com/docs).

| Method | Path | Who | What it does |
| --- | --- | --- | --- |
| GET | `/health` | Anyone | Checks the API is up |
| POST | `/auth/register` | Anyone | Creates an account |
| POST | `/auth/login` | Anyone | Logs in and returns a token |
| POST | `/auth/google` | Anyone | Logs in with a Google sign-in token |
| GET | `/auth/me` | Logged in | Returns the logged-in user |
| GET | `/events` | Anyone | Lists events, soonest first. Filters: `category`, `search` |
| GET | `/events/{id}` | Anyone | Gets one event |
| POST | `/events` | Admin | Creates an event |
| PUT | `/events/{id}` | Admin | Updates an event |
| DELETE | `/events/{id}` | Admin | Deletes an event with no bookings |
| POST | `/bookings` | Logged in | Books 1 to 10 tickets |
| GET | `/bookings/me` | Logged in | Lists my bookings, newest first |
| GET | `/bookings` | Admin | Lists all bookings, with an optional `event_id` filter |
| GET | `/bookings/{id}` | Owner or admin | Gets one booking |
| POST | `/bookings/{id}/cancel` | Owner | Cancels a booking and returns its tickets |

Send the token as a header on protected routes: `Authorization: Bearer <token>`.

### Booking rules

- 1 to 10 tickets per booking
- No booking for events that have already started
- Tickets are checked and taken in one Firestore transaction, so two people can never buy the same last ticket
- Cancelling gives the tickets back, and a booking can only be cancelled once

## Data model

The ERD is in `docs/erd.dbml` and on dbdiagram.io:https://dbdiagram.io/d/6b219a08772b8213812a92e5

- **users**: name, email, password hash (empty for Google users), auth provider, role (`user` or `admin`)
- **events**: title, description, venue, category, date, price, total tickets, tickets left, created by
- **bookings**: user, event, quantity, total price, status (`confirmed` or `cancelled`), created at

All IDs are Firestore text IDs.

## Tests

```bash
pytest
```

There are 50 tests. They use a fake in-memory Firestore, so they need no key file and no internet. GitHub Actions runs them on every pull request.

## Deployment

Render deploys the API from GitHub:

- Build command: `pip install -r requirements.txt`
- Start command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
- The key file is a Render Secret File at `/etc/secrets/serviceAccountKey.json`
- CORS allows `localhost:5173` and the Vercel site

## Team

| Name | Role |
| --- | --- |
| Solomon Maguta | Team lead, GitHub setup, FastAPI setup, events and bookings, ERD, CI and deployment |
| Bhakita | Authentication, Firebase and Google sign-in, API docs |
| Peter Mboya | Frontend core and live API check |
| Korir | Frontend booking and admin pages, READMEs and slides |