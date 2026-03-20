# DevForces

A competitive coding platform where developers build backend systems and battle-test them against hidden test suites — all inside isolated Docker containers.

Built for large-scale online cohorts, DevForces lets admins create contests, and participants submit code that gets executed and evaluated in real-time with live-streamed logs and Codeforces-style leaderboards.

## Tech Stack

| Layer | Tech |
|-------|------|
| Frontend | Next.js, React, Tailwind CSS, Jotai |
| Backend | **FastAPI**, **SQLAlchemy (async)**, PostgreSQL, Redis |
| Worker | **Python asyncio**, Docker Compose, Vitest (test runner) |
| Infra | Docker Compose, AWS S3, SSE |

## Features

- **Contest System** — Create and manage timed coding contests with multiple challenges
- **Isolated Execution** — Every submission spins up fresh Docker containers, keeping test cases hidden
- **Real-time Logs** — Live-streamed test execution output via Server-Sent Events
- **Codeforces-style Scoring** — Ranking based on tests passed, retry penalties, and submission time
- **Live Leaderboard** — Real-time standings updated as submissions are evaluated
- **Notion Integration** — Problem statements rendered directly from Notion pages
- **Drag & Drop Submissions** — Upload project files from the browser, auto-zipped and sent to S3
- **Auto API Docs** — FastAPI generates interactive Swagger UI at `/docs`

## Architecture

```
Browser → Next.js Frontend
              ↓
         FastAPI Backend → PostgreSQL (SQLAlchemy async) + Redis (queue & pub/sub)
              ↓
         Python Worker → Downloads from S3 → Builds & runs in Docker → Streams results back via Redis
```

## Project Structure

```
apps/
  web/        → Next.js frontend
  backend/    → FastAPI server (Python)
                  main.py          — app entrypoint, CORS, lifespan
                  auth.py          — JWT Bearer dependency
                  database.py      — SQLAlchemy async engine & session
                  models.py        — ORM models
                  schemas.py       — Pydantic v2 request/response models
                  email_service.py — Resend email integration
                  redis_client.py  — async Redis clients
                  routers/         — auth, contests, submissions, SSE, leaderboard
  worker/     → Submission processor (Python asyncio)
                  worker.py        — Redis BRPOP loop
                  utils.py         — S3 download, zip extraction
                  logs_manager.py  — Redis pub/sub log streamer
packages/
  db/         → Prisma schema (reference only — tables managed by SQLAlchemy)
  ui/         → Shared UI components
docker/       → Dockerfiles & docker-compose configs
```

## Getting Started

### Prerequisites

- Docker & Docker Compose
- Python 3.12+ (for local dev without Docker)

### With Docker (recommended)

```bash
# Copy and fill in environment variables
cp apps/backend/.env.example docker/.env

# Build and start all services
cd docker
docker compose up --build
```

The app will be available at:
- **Frontend**: http://localhost:3000
- **API**: http://localhost:3001
- **API Docs (Swagger)**: http://localhost:3001/docs

### Local Development (without Docker)

```bash
# Backend
cd apps/backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # fill in your values
uvicorn main:app --reload --port 3001

# Frontend (separate terminal)
cd apps/web
npm install
npm run dev
```

> Make sure PostgreSQL and Redis are running locally (or point `DATABASE_URL` / `REDIS_URL` to remote instances).

## Environment Variables

| Variable | Description |
|---|---|
| `DATABASE_URL` | PostgreSQL connection string (`postgresql+asyncpg://...`) |
| `REDIS_URL` | Redis connection string (`redis://...`) |
| `JWT_SECRET` | Secret key for signing JWT tokens |
| `RESEND_API_KEY` | Resend API key for transactional emails |
| `AWS_ACCESS_KEY_ID` | AWS key for S3 submission uploads |
| `AWS_SECRET_ACCESS_KEY` | AWS secret for S3 |
| `DOMAIN_NAME` | Public domain for contest links in emails |

## How It Works

1. Admin creates a contest with challenges (Notion doc + Vitest test file + GitHub template)
2. Participant opens the Arena, reads the problem, and builds their solution locally
3. Participant drags & drops their project files into the browser
4. Files are zipped, uploaded to S3, and queued for processing via Redis
5. Worker pulls the submission, builds it in Docker, runs the test suite
6. Logs stream back in real-time via SSE; results update the leaderboard instantly

## License

MIT

