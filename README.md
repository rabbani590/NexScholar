<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="frontend/public/brand/logo-tagline-on-dark.svg">
    <img src="frontend/public/brand/logo-tagline-on-light.svg" alt="NexScholar. Research Beyond Limits." width="340">
  </picture>
</p>

<p align="center">
  A research workspace for doctoral scholars, supervisors and universities.<br>
  Literature, evidence, statistics, thesis writing and an AI assistant, around one research project.
</p>

<p align="center">
  <a href="https://github.com/rabbani590/NexScholar/actions/workflows/ci.yml"><img src="https://github.com/rabbani590/NexScholar/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI status"></a>
</p>

<p align="center">
  <a href="#what-you-can-do">Features</a> ·
  <a href="#run-it-on-your-computer">Run it</a> ·
  <a href="#status">Status</a> ·
  <a href="#how-it-is-built">How it is built</a> ·
  <a href="#documentation">Documentation</a>
</p>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/dashboard-dark.png">
  <img src="docs/images/dashboard-light.png" alt="The dashboard, with projects, conversations, alerts and the dates that come next">
</picture>

> [!IMPORTANT]
> **Not ready for real users yet.** Everything below is built and runs on your computer. It has not been tried with real Claude, payment or mail keys, and it is not online anywhere. See [Status](#status).

## What you can do

**Discover**

- **AI assistant.** Ask about your research. It uses 34 research skills in eight disciplines and can read the files you attach.
- **Literature search.** Search academic indexes, save papers, export references and check that a DOI is real.
- **Multi-Paper Analysis.** Compare the methods, samples and findings of many papers in one table.
- **Research Knowledge Graph.** See how papers, methods, findings and gaps connect.
- **Research Gap Discovery.** Find open questions and conflicting findings, each with the passages behind it.
- **AI Research Team.** Give a question to several AI agents that work on it one after another.
- **Research Alerts.** Hear about new papers, corrections and retractions.

**Write and publish**

- **Thesis Studio.** Write chapters with versions, citation checks and suggestions that you accept or reject. Export the thesis.
- **Proposal Builder.** Build a proposal section by section, with checks and a budget.
- **Journal Finder.** Compare journals and see warning signs. It never promises acceptance.
- **Viva Simulator.** Practise your defence with questions about your own thesis.

**Check your work**

- **Evidence Intelligence.** Link each claim to the words in a source, and see which claims are supported, contradicted or unverified.
- **Statistics.** Run tests on your data, with assumption checks, charts and the code to repeat the result.
- **Reproducibility Lab.** Record data, code, environments and results, and compare repeated runs.
- **Research Health.** Eight separate scores that show what still needs work.

**Plan and work together**

- **PhD Journey Planner.** Stages, tasks, meetings and dates.
- **Supervisor Collaboration.** Send work for review, and get comments and approval.
- **Research Collaboration.** Share a project with a team, with a role for each person.

| Research Knowledge Graph | Research Gap Discovery |
|---|---|
| <img src="docs/images/knowledge-graph.png" alt="A graph that joins papers, findings, methods and gaps"> | <img src="docs/images/research-gaps.png" alt="Observed gaps with the passages that support them"> |

<img src="docs/images/evidence.png" alt="A claim with the quotation that supports it and the person who confirmed it">

<sub>The pictures show invented sample data.</sub>

## What it will not do

- **Invent a source.** When Claude quotes a paper, a program looks for the words in the file. A quotation that is not there is thrown away.
- **Change your numbers.** A suggestion that changes a figure is flagged and waits for your approval.
- **Send your files without asking.** Uploaded documents are private, and their text goes to the AI only after you agree.
- **Run code you upload.** The Reproducibility Lab reads it and never runs it.

[How these rules work](docs/V2.md#rules-that-the-code-enforces)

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

Sign in with that account and set up two-step sign-in, which the admin area requires.

What works without keys:

- **AI.** The local stack shows sample answers that are clearly marked. For real answers, put `ANTHROPIC_API_KEY` in `.env`, or save the key in the admin area. A Claude Pro or Max plan cannot be used for this.
- **Premium.** Nobody can pay without payment keys. An administrator can give an account Premium for a limited time: Admin, Users, then open the person.
- **Everything else.** [.env.example](.env.example) lists every key. A feature whose key is empty stays off and says so.

## Status

| Area | State |
|---|---|
| Features above | Built, and covered by tests |
| Whole product on containers | The 16 release checks pass, with stand-ins for Claude and Razorpay |
| 65 pages in a browser | No script errors, and no failures of the automated accessibility rules, in light and dark, on computer and phone sizes |
| Real Claude answers: quality and cost | **Not tested** |
| Payments with Cashfree, Razorpay or Stripe | Built and tested against stand-ins only |
| Real payments, mail, Google sign-in and file storage | **Not tested** |
| Online deployment | **Never done.** The AWS template passed a syntax check only |
| Load, independent security review, screen reader, real researchers | **Not done** |
| Privacy policy and terms | Drafts. A lawyer has to check them |

[The full results and what is missing](docs/ACCEPTANCE.md)

## How it is built

| Folder | What it holds |
|---|---|
| `frontend/` | Next.js and TypeScript: public site, sign-in and the research workspace |
| `backend/` | FastAPI, PostgreSQL, Redis and Celery: the API under `/api/v1` |
| `engine/` | The [PhD Research Intelligence](https://github.com/rabbani590/phd-research-intelligence) engine with its 34 skills, eight discipline packs and MCP server. It is an unchanged copy, and CI fails if it is edited here |
| `infra/` | Container files, reverse proxy, AWS template and backup scripts |
| `tests/e2e/` | The release acceptance test |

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

## Documentation

- [How the research features work](docs/V2.md)
- [Acceptance results](docs/ACCEPTANCE.md)
- [Deployment](docs/DEPLOYMENT.md) and [operations](docs/OPERATIONS.md)
- [Brand and design system](frontend/BRAND.md)

## Licences

The engine is under the MIT licence in [engine/LICENSE](engine/LICENSE). No licence has been chosen for the rest yet.
