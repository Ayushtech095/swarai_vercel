# swarai

**A browser-based riyaz companion for singers and instrumentalists, coached by Agnes AI.** Sing or play a
melody and get per-note feedback on pitch (in cents) and timing (in ms), then coaching and a practice plan
from **Agnes AI** that you can question in a chat. Also: tanpura drone, sargam notation, streaks, personal
bests, and an analysis of which notes keep going wrong across your sessions.

```
frontend/  Single-file web app: real-time pitch detection (YIN), scoring, visuals, Agnes AI coaching + chat
backend/   FastAPI + PostgreSQL: accounts, saved takes, streaks, weak-note analytics, Agnes AI gateway
```

## Quick start

```bash
cp .env.example .env        # then set SWARAI_AGNES_API_KEY (free key: https://platform.agnes-ai.com)
make up                     # or: docker compose up --build
```

Open **http://localhost:8000** for the app and **http://localhost:8000/docs** for the interactive API docs.

No Docker? Run it with SQLite instead:

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
alembic upgrade head
SWARAI_FRONTEND_DIR=../frontend uvicorn app.main:app --reload
```

The frontend also works on its own: open `frontend/index.html` directly and it keeps history on the device;
to get coaching that way, paste an Agnes API key into the **Agnes AI** settings (stored in that browser only).
When it is served by the API, it shows **Sign in**, syncs takes to the account, and gets Agnes coaching
through the server, so no key ever reaches the browser.

## How it works

```mermaid
flowchart LR
    Mic[Microphone] --> WA[Web Audio<br/>AnalyserNode]
    WA --> YIN[YIN pitch detection<br/>every 30 ms]
    YIN --> Score[Scoring in the browser<br/>pitch ± cents · onset timing]
    Score --> UI[Chart · score ring]
    Score -- "POST /api/takes" --> API[FastAPI]
    API --> PG[(PostgreSQL)]
    API -- "streak · PB · weak notes" --> UI
    Score -- "note-by-note results" --> GW["/api/agnes/v1 gateway<br/>auth · rate limit · server-held key"]
    GW --> AG[Agnes AI<br/>agnes-2.5-flash]
    AG -- "coaching report · chat (streamed)" --> UI
```

**What Agnes AI does:** after every take it reads the measured results (each note's status, cents and ms,
plus the settings and your earlier scores) and writes a one-line verdict, the most important fixes, and a
10-minute practice plan. **Ask Agnes** lets you ask follow-up questions about that take; replies stream in.
Agnes models take text and images, not live audio, so listening and scoring stay in the browser.

**Why scoring happens in the browser:** pitch detection needs the raw audio at about 33 frames a second.
Streaming that to a server would add latency and cost, and would mean uploading people's voices. The browser
sends only the per-note results (target note, status, cents off, ms off). The server derives aggregate counts
from those per-note results rather than trusting the client's numbers. The same summary is what Agnes AI sees.

More detail is in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## API

| Method | Path | What it does |
|---|---|---|
| `POST` | `/api/auth/register` | Create an account, returns a JWT |
| `POST` | `/api/auth/login` | Sign in, returns a JWT |
| `GET` | `/api/auth/me` | Current user |
| `GET` | `/api/melodies` | Practice melodies with parsed notes |
| `GET` | `/api/melodies/{slug}` | One melody |
| `POST` | `/api/takes` | Save a scored take; returns personal-best flag and streak |
| `GET` | `/api/takes` | Your takes, newest first (`?melody=&limit=&offset=`) |
| `GET` | `/api/takes/{id}` | One take with per-note results |
| `DELETE` | `/api/takes/{id}` | Delete a take |
| `GET` | `/api/progress/summary` | Total takes, current and longest streak, PBs per melody |
| `GET` | `/api/progress/history` | Score trend for one melody / mode / instrument / phrase |
| `GET` | `/api/progress/weak-notes` | Which scale degrees go wrong most across recent takes |
| `GET` | `/api/agnes/status` | Whether Agnes AI coaching is configured on this server, and the model |
| `POST` | `/api/agnes/v1/chat/completions` | Agnes AI gateway (signed-in users): OpenAI-compatible, supports `stream` |
| `GET` | `/api/health` | Liveness and DB check |

Streaks roll over at the user's own midnight: the browser sends its time zone in an `X-Timezone` header.

## Development

```bash
make test      # pytest (SQLite in memory)
make lint      # ruff
make revision m="describe change"   # new Alembic migration from model changes
```

CI runs lint and the full test suite against both SQLite and PostgreSQL, checks that the migrations match the
models (`alembic check`), and builds the Docker image.

## Configuration

All settings are environment variables prefixed with `SWARAI_` (see `.env.example`):

| Variable | Default | Notes |
|---|---|---|
| `SWARAI_DATABASE_URL` | `sqlite:///./swarai.db` | e.g. `postgresql+psycopg://user:pass@host/db` |
| `SWARAI_JWT_SECRET` | dev value | **Required** in production (32+ chars); the app refuses to start without it |
| `SWARAI_ENVIRONMENT` | `development` | `production` enables the secret check |
| `SWARAI_ACCESS_TOKEN_MINUTES` | `10080` (7 days) | |
| `SWARAI_FRONTEND_DIR` | unset | When set, the API serves the web app at `/` |
| `SWARAI_CORS_ORIGINS` | localhost:8000 | JSON list; only needed for a separately hosted frontend |
| `SWARAI_AGNES_API_KEY` | unset | Agnes AI key. Unset = coaching disabled on the server |
| `SWARAI_AGNES_MODEL` | `agnes-2.5-flash` | Must be in `SWARAI_AGNES_ALLOWED_MODELS` |
| `SWARAI_AGNES_REQUESTS_PER_MINUTE` | `15` | Per signed-in user (Agnes free tier allows ~20/min per key) |
| `SWARAI_AGNES_BASE_URL` | `https://apihub.agnes-ai.com/v1` | |
| `SWARAI_AUTO_MIGRATE` | `false` | Apply Alembic migrations and seed melodies when the API starts (for hosts with no release step, like Vercel) |
| `SWARAI_DATABASE_URL_DIRECT` | unset | Direct (non-pooled) Postgres URL, used for migrations when the main URL goes through a pooler |

`SWARAI_DATABASE_URL` also falls back to `DATABASE_URL` / `POSTGRES_URL`, and the direct URL to
`DATABASE_URL_UNPOOLED`. These are the names Vercel's Neon integration injects. `postgres://` and
`postgresql://` URLs are rewritten to the `psycopg` driver automatically.

## Deploy on Vercel

`vercel.json` runs the web app (`frontend/`) and the API (`backend/`) as two [Vercel Services](https://vercel.com/docs/services)
in one project: `/api/*` goes to FastAPI, everything else to the static app.

1. Import the repo into Vercel and add a Postgres database from the Marketplace (Neon). It injects `DATABASE_URL` and friends.
2. Set these environment variables: `SWARAI_ENVIRONMENT=production`, `SWARAI_AUTO_MIGRATE=true`,
   `SWARAI_JWT_SECRET` (32+ random characters) and `SWARAI_AGNES_API_KEY`.
3. Deploy. The first API start creates the tables and seeds the melodies.

Do not set `SWARAI_FRONTEND_DIR` on Vercel: the frontend is its own service. The Agnes rate limiter is in memory, so
it is per instance there (see the roadmap).

## Roadmap

- Move the Agnes rate limiter and auth rate limiting to Redis so they hold across multiple API replicas
- Refresh tokens
- Save each Agnes coaching report with its take, so progress over weeks can be summarised by Agnes
- Teacher accounts: assign melodies to students and review their takes
- Custom melodies uploaded by users (the `spec` format and parser are already shared)
- Move pitch detection into an `AudioWorklet` for steadier timing on slow devices

## License

MIT
