# Architecture

## Components

**Frontend (`frontend/index.html`)**: one self-contained page with no build step.
- *Audio:* the Web Audio API produces the reference tones, the tanpura drone and the clicks. The mic is read
  through an `AnalyserNode` every 30 ms.
- *Pitch:* YIN pitch detection runs on the newest 1–2k samples. A loudness gate, calibrated from room noise
  before each take, rejects silence.
- *Scoring:*
  - Each note's pitch is the median of its settled frames.
  - Its timing is the first in-tune frame after removing the device's audio delay, which is measured by the
    Calibrate button.
  - A repeated note only counts if it is re-struck.
- *Offline-first:* without a server everything is kept in `localStorage`. With the API, takes sync to an account.

**Agnes AI coaching**: Agnes models (`agnes-2.5-flash` by default) take text and images, not live audio, so
they work from the measurements. After each take the browser builds a compact summary: settings, overall
numbers, earlier scores and one line per note (`5 · Ga · flat · −38¢ · +40 ms`). Agnes is asked for JSON
(`headline`, `tips`, `plan`). The reply is validated, retried once if it isn't JSON, and rendered with
`textContent` only, so model output can never inject markup. Follow-up questions keep that context plus the
last few turns, and replies stream over server-sent events. If Agnes is unavailable, the page shows the
measured issues, clearly labelled "from measurements", with a retry link.

**Backend (`backend/`)**: FastAPI, SQLAlchemy 2.0, Alembic and PostgreSQL.

```
app/
  core/       config (pydantic-settings), database session, password hashing + JWT
  models/     User, Melody, Take, TakeNote
  schemas/    request/response models with validation
  api/routes/ auth, melodies, takes, progress, health, agnes (gateway)
  services/   melody parsing, streak + weak-note analytics, seeding, rate limiter
  data/       built-in melodies (seeded on startup, upserted by slug)
```

## Data model

```mermaid
erDiagram
    USER ||--o{ TAKE : records
    MELODY ||--o{ TAKE : "performed in"
    TAKE ||--|{ TAKE_NOTE : contains
    USER { int id string email string display_name string password_hash datetime created_at }
    MELODY { int id string slug string title string category int bpm int sa_midi text spec }
    TAKE { int id int user_id int melody_id string mode string instrument string level float score float pitch_error_cents float timing_error_ms int notes_heard int notes_total datetime created_at }
    TAKE_NOTE { int id int take_id int note_index int target_midi string status float cents float ms }
```

Storing per-note results (not just the overall score) is what makes the **weak-notes** analysis possible. Notes
are grouped by scale degree relative to Sa, `(target_midi − sa_midi) mod 12`, so the same Ga sung in different
octaves counts together.

## Decisions

| Decision | Why |
|---|---|
| Score in the browser, store results on the server | Real-time audio stays local (latency, privacy, cost). The server re-derives counts from per-note data. |
| Personal bests compared only within the same melody, mode, instrument and phrase | A violin take and a vocal take aren't comparable. |
| Streaks computed in the user's time zone (`X-Timezone`) | A take at 1 am IST must not count as "yesterday" in UTC. |
| bcrypt over a SHA-256 pre-hash | bcrypt ignores bytes past 72 (and bcrypt ≥ 5 rejects them); the pre-hash keeps long passphrases fully significant. |
| Identical error for wrong password and unknown email | Prevents account enumeration. |
| Sync SQLAlchemy sessions | Simple, well understood; FastAPI runs sync endpoints in a thread pool. Revisit if load demands it. |
| API serves the frontend | One origin means no CORS setup, and one container to deploy. |
| Agnes AI behind a server gateway | Agnes advises against keys in front-end code. The gateway also stops the browser needing cross-origin access to Agnes. |
| Gateway mirrors the OpenAI-compatible path (`/api/agnes/v1/chat/completions`) | The page uses the same client code with a browser key or through the server. |
| Gateway: sign-in required, model allow-list, token cap, size limits, per-user rate limit | One account can't drain the shared Agnes quota or use the key for unrelated work. |
| Upstream key errors returned as 502 | The user's session is fine; the server's Agnes key is the problem, and its value is never echoed. |
