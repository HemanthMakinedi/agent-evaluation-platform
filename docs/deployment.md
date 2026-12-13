# Deployment & Operations Guide

## 1. Environment Configuration

Copy `.env.example` to `.env` before starting services in local or containerized environments:

| Variable | Default | Description |
| :--- | :--- | :--- |
| `APP_NAME` | `Agent Evaluation Platform` | FastAPI service display name |
| `APP_ENV` | `development` | Environment label (`development`, `test`, `production`) |
| `LOG_LEVEL` | `INFO` | Structured JSON log level |
| `CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | Allowed browser origins |
| `DATABASE_URL` | `sqlite+aiosqlite:///./agent_eval.db` | Async SQLAlchemy URL (`sqlite+aiosqlite` or `postgresql+psycopg`) |
| `EVALUATOR_MODE` | `mock` | `mock` for deterministic offline execution; `live` for LLM-as-a-judge |
| `EVAL_PASS_THRESHOLD` | `0.75` | Minimum score for `pass` / `Match` |
| `EVAL_PARTIAL_THRESHOLD` | `0.45` | Minimum score for `partial` / `Partial Match` |
| `EVAL_TIMEOUT_SECONDS` | `30.0` | Per-evaluator execution timeout |
| `EVAL_MAX_RETRIES` | `2` | Evaluator retry attempts on failure |
| `EVAL_LLM_BASE_URL` | `https://api.openai.com/v1` | OpenAI-compatible base URL when `EVALUATOR_MODE=live` |
| `EVAL_LLM_API_KEY` | `""` | Judge API key (never committed or logged) |
| `EVAL_LLM_MODEL` | `gpt-4o-mini` | Judge model name when `EVALUATOR_MODE=live` |
| `POSTGRES_USER` | `agenteval` | PostgreSQL user used by `docker-compose.yml` |
| `POSTGRES_PASSWORD` | `agenteval` | PostgreSQL password used by `docker-compose.yml` |
| `POSTGRES_DB` | `agenteval` | PostgreSQL database name |

---

## 2. Local Development Setup

### Backend (Python 3.11+ / FastAPI)
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\python.exe -m uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000 --reload
```

### Frontend (React + Vite)
```powershell
cd frontend
npm install
npm run dev
```

Access the application at `http://localhost:5173` and FastAPI Swagger docs at `http://localhost:8000/docs`.

---

## 3. Production Docker Compose Stack

The root [docker-compose.yml](../docker-compose.yml) provisions:

- **`postgres` (`postgres:16-alpine`)**: Persistent volume `agent_eval_pgdata` + `pg_isready` healthcheck
- **`backend` (`docker/backend.Dockerfile`)**: Runs `alembic upgrade head` automatically on boot and serves FastAPI on port `8000` with `/health` and `/ready` probes
- **`frontend` (`docker/frontend.Dockerfile`)**: Builds the Vite bundle and serves it via `nginx:1.27-alpine` on port `5173` (`docker/nginx.conf`), proxying `/api/`, `/health`, and `/ready` to `backend:8000`

### Start Services
```bash
cp .env.example .env
docker compose up --build -d
```

### Verify Health
```bash
curl -f http://localhost:8000/health
curl -f http://localhost:8000/ready
```
