# NexScholar

**Research Beyond Limits.** A research workspace for doctoral scholars, supervisors and universities. It joins literature search, document analysis, statistics, thesis writing and an AI assistant around one research project.

> **Status: work in progress, not ready for real users.** See [docs/ACCEPTANCE.md](docs/ACCEPTANCE.md) for what has been tested, what fails and what is still missing.

## How it is built

| Folder | What it holds |
|---|---|
| `frontend/` | Next.js and TypeScript: public site, sign-in and the research workspace |
| `backend/` | FastAPI, PostgreSQL, Redis and Celery: the API under `/api/v1` |
| `engine/` | The [PhD Research Intelligence](https://github.com/rabbani590/phd-research-intelligence) engine with its 34 skills, eight discipline packs and MCP server. It is an unchanged copy, and CI fails if it is edited here |
| `infra/` | Container files, reverse proxy, AWS template and backup scripts |
| `tests/e2e/` | The release acceptance test |
| `docs/` | [Deployment](docs/DEPLOYMENT.md), [operations](docs/OPERATIONS.md), [acceptance results](docs/ACCEPTANCE.md), [how the V2 research features work](docs/V2.md) |

## Run it on your computer

You need Docker.

```bash
cp .env.example .env          # optional keys go here; it also runs without them
docker compose up --build
```

Open <http://localhost:8080>. Mail from the app, such as the verification link, appears at <http://localhost:8025>.

Create an administrator:

```bash
docker compose run --rm api python -m app.cli create-admin --super --email you@example.org --name "Your Name"
```

Without payment keys nobody can subscribe. An administrator can give an account time-limited Premium access through `POST /api/v1/admin/subscriptions/grant`. Without an Anthropic key the local stack shows clearly marked sample answers (`AI_DEMO_MODE`). Production refuses that setting, and there the assistant says that it is not configured. A super administrator can save the key in the admin area.

## Test it

```bash
# each area, against a real PostgreSQL (see .github/workflows/ci.yml for the variables)
cd backend && python -m pytest
cd frontend && npm test && npm run typecheck && npm run lint && npm run format:check

# the whole product, with stand-ins for Claude and Razorpay
docker compose -f docker-compose.yml -f tests/e2e/compose.e2e.yml up -d --build --wait \
  db redis fakes api web proxy mailpit
docker compose -f docker-compose.yml -f tests/e2e/compose.e2e.yml up -d worker scheduler
pip install httpx pyotp reportlab && python tests/e2e/acceptance.py --state state.json
(cd tests/e2e && npm ci && npx playwright install chromium)
node tests/e2e/pages.mjs state.json   # every page, with accessibility rules
```

## Licences

The engine is under the MIT licence in [engine/LICENSE](engine/LICENSE). No licence has been chosen for the rest yet.
