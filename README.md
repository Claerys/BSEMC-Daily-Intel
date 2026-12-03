# BSEMC Daily Intel

**An evidence-first research engine for an emerging-markets portfolio.** It reads filings, central bank releases and the news from free sources, groups coverage into events, checks every claim against its source, traces each development to the holdings it actually reaches, and writes a short daily briefing that a club member approves before it is emailed.

Built for the Flagship ONE portfolio of the Bocconi Students Emerging Markets Club (BSEMC). Runs on one computer with a local AI model: no paid data, no API bills.

![The About page of the admin site](docs/images/01-about.png)

---

## In plain English

A student portfolio holds a handful of emerging-market stocks and ETFs. Every morning someone has to answer: *what happened overnight that matters for what we own, and can we trust it?*

A news aggregator answers the first half badly. It shows the same wire story ten times, mixes share-price chatter with real news, and misses the central bank decision that moves a whole country. This engine answers both halves:

- **What happened:** a thousand or more articles and filings a day become a few hundred events, and fifteen or fewer make the briefing.
- **Does it matter to us:** each event is linked to a holding through a real exposure (a central bank → its country → a country ETF; the copper price → a copper miner), not because a name appears in a headline.
- **Can we trust it:** every claim is a quote found word for word in a stored document. A fact counts as well-sourced only when independent publishers agree; copies of one wire report count once. The AI can propose, but code decides what gets in.

## What it covers

The scope comes from the club's planning repo.

| Club scope | Where it lives |
|---|---|
| 1.1 EM news ranked by portfolio priority | Collect, group, verify and score; the daily briefing |
| 1.2 Event tracking for holdings and watchlist | Every event links to the holdings it reaches; each company has a timeline page with its price and briefed events |
| 1.3 Global macro affecting EM | Fed, RBI, RBA and Bank of Korea feeds; 11 more EM central banks from their official sites; macro themes |
| 2.1 Daily or weekly email | Daily, weekly and monthly subscriptions; human approval or full auto; Resend, SMTP or an outbox folder |
| 2.2 Daily performance | Portfolio and holdings against EEM: day, 7 days, month and year to date, from free prices |
| 2.3 Portfolio write-up | A checked "For the portfolio" note on every briefing, plus "why it may matter" on every item |
| 3.1 Monthly report for the BSEMC channel | `bsemc monthly` or a monthly subscription; a ready-to-paste channel post for any briefing |
| 3.2 EM universe and screener | About 2,750 stocks (S&P Emerging BMI plus Korea) with momentum, volatility and valuations; "Track" adds one to the watchlist |
| `config/tickers.csv` | Imported and exported both ways |

Not covered: FactSet (paid) and the Apps Script dashboard (2.4), which the admin site and the CSV export replace. Details in [club alignment](docs/club-alignment.md).

## Results so far

A first evaluation on four real briefing windows, against a baseline that does what a plain news aggregator does (the 10 latest headlines naming a holding, deduplicated by URL). Labels are provisional until club members re-label them; full write-up in [evaluation results](docs/evaluation-results.md).

| | Engine (held out) | Aggregator baseline |
|---|---|---|
| Useful items in the top 5 | 0.67 | about 0.30 (top 10) |
| Gold events caught (high and medium materiality) | 7 of 10 (8 after fixes) | 4 of 10 |
| Links that resolve to a stored document | 100% | n/a |
| Numbers in AI write-ups not found in the facts | 0 | n/a |

- **The quote check does real work:** the local 8B model proposed 91 claims and code rejected 20 (22%) whose quote was not in the source text.
- **The main weakness is fragmentation:** one story can split into several events, which shows up as duplicates. Story threads fixed the worst cases; precision is still about 0.5.

## Screenshots

| What runs where, with live numbers | Failing safely |
|---|---|
| ![System map](docs/images/02-about-system.png) | ![Failing safely](docs/images/03-about-tech.png) |

## How it works

```mermaid
flowchart LR
  S["Free sources<br/>Google News RSS · SEC EDGAR<br/>central banks · SearXNG"] --> C[Collect]
  C --> R["Resolve<br/>names → companies"]
  R --> E["Group<br/>articles → events"]
  E --> V["Verify<br/>quotes → facts"]
  V --> X["Exposure<br/>event → holdings"]
  X --> SC["Score<br/>8 questions, gates"]
  SC --> D["Briefing<br/>human approves"]
  D --> M[Email]
```

1. **Collect.** Google News RSS per holding and macro theme, SEC EDGAR filings, central bank feeds and sites. Every document keeps its publisher and its published, first-seen and retrieved times, so any past day can be replayed as it looked then.
2. **Resolve.** An alias matcher (longest match wins, context rules for ambiguous tickers) maps text to companies. A bare ticker shared by two listings is resolved from its context, and a different company whose name contains a holding's name is not matched to it.
3. **Group.** MinHash catches syndicated copies, bge-m3 embeddings link reports of the same story. Confirmation counts independent publishers, never articles.
4. **Verify.** Headlines become quoted claims; the local model extracts more from primary documents. A claim whose quote is not in the stored text is dropped. Facts are confirmed (a primary source), well-sourced (2+ independent publishers), unverified or disputed.
5. **Exposure.** A graph of links with strengths (a country, a commodity, a supplier, a sector) carries each event to the holdings it reaches. Path strength is the product of the links, faded by 0.6 for each extra step, at most 3 steps.
6. **Score.** Eight separate questions (materiality, relevance, evidence quality, novelty, source credibility, urgency, confirmation, momentum), minimum bars and absolute thresholds, in a versioned profile. Quiet days give short briefings instead of padding.
7. **Brief.** Same-theme events become one story thread. Links come only from stored documents and paywalled sources are never linked. A member approves, then it is sent exactly once per recipient.

## Engineering

| Failure | Guard |
|---|---|
| A task runs twice, or on two workers | Claimed once per natural key in one `INSERT … ON CONFLICT … WHERE`; leases let a dead worker's job be taken over (`core/jobs.py`) |
| Two scheduler ticks pick the same source | `SELECT … FOR UPDATE SKIP LOCKED` (`worker.py`) |
| One document fails mid-batch | Each item in its own savepoint; the rest commits (`documents/service.py`) |
| The model invents a quote | `anchor()` cannot find it in the stored text, so the claim is dropped (`evidence/service.py`) |
| The model invents a cause or gives advice | Checks for causal phrases and buy/sell words; falls back to a template note (`analysis/portfolio_note.py`) |
| The engine was off for the window | No collection, no briefing: the day shows as missed. Coverage under 50% is flagged (`pipeline.py`) |
| An email send is retried | Resend idempotency key, or a fixed outbox file name (`delivery/send.py`) |

Stack: Python 3.13, FastAPI, SQLAlchemy 2, Alembic, Celery + Redis, Postgres 17 + pgvector, Ollama (Qwen3 8B at temperature 0, bge-m3), SearXNG, Next.js 15 admin. A modular monolith with module layers enforced by import-linter; one Postgres is the only system of record.

## Run it

Needs Docker, [uv](https://docs.astral.sh/uv/), pnpm and [Ollama](https://ollama.com).

```bash
cp .env.example backend/.env      # set BSEMC_USER_AGENT to a club contact (SEC requires one)
make ollama-model                  # local Qwen3 8B with 8K context + bge-m3 embeddings
make up                            # Postgres+pgvector, Redis, SearXNG, API, worker, scheduler
cd backend
uv run bsemc admin-user <name>     # admin sign-in: asks for a password, writes the hash to .env
uv run bsemc sync-registry         # load data/registry and data/private/watchlists.yaml
uv run bsemc ingest                # fetch all sources
uv run bsemc digest --preview --out ../var/digest.html
cd ../web && pnpm install && pnpm dev   # admin site on http://localhost:3000
```

The live watchlist goes in `data/private/watchlists.yaml` (gitignored; start from `data/registry/watchlists.example.yaml`).

Other commands: `bsemc resolve <name or ticker>`, `bsemc approve <id> --by <name>`, `bsemc send <id>`, `bsemc monthly --month 2026-11`, `bsemc import-tickers` / `export-tickers`, `bsemc universe-refresh`, `bsemc backfill --start … --end …`, `bsemc eval <dataset> <digest ids> --baseline`.

**Email.** Set `BSEMC_RESEND_API_KEY` and `BSEMC_MAIL_FROM` (a sender on a domain verified in Resend) in `backend/.env`; SMTP (`BSEMC_SMTP_*`) also works. With neither, sent briefings are written to `var/outbox/` as .eml files. Human approval or full auto is switched on the Recipients page.

**Admin access.** One username and password. The API checks a signed HttpOnly session cookie on every `/api` route, and the admin site proxies `/api` so the cookie stays first-party. Five failed sign-ins lock an address out for 15 minutes; changing the password signs everyone out.

## Tests

`make test` runs 59 tests against a real Postgres (testcontainers); a test fails if a table definition drifts from its migration. `make lint` runs ruff, mypy --strict and import-linter.

## Repository layout

```
backend/src/bsemc/   sources, documents, events, evidence, knowledge, scoring, analysis, delivery, api, worker
backend/migrations/  Alembic migrations
data/registry/       curated sources, publishers, event types, exposure links, scoring profiles
data/eval/           evaluation gold set and labels
web/                 Next.js admin site
docs/                design notes, decisions (ADRs), evaluation, build journal in BUILD_LOG.md
```

## Documentation

- [Club alignment](docs/club-alignment.md): scope against the club repo, gaps, decisions needed
- [Research methodology](docs/research-methodology.md): attention allocation, quiet and busy days, editorial rules
- [Architecture](docs/02-architecture.md), [data model](docs/03-data-model.md), [scoring](docs/06-scoring.md), [evidence verification](docs/07-evidence-verification.md)
- [Decisions](docs/decisions/README.md) and the full [docs index](docs/README.md)

## Rules and limits

- Free sources only. Positions and weights are never committed. No secrets in the repo.
- A member approves every briefing before it goes out under the club's name.
- Returns are equal-weighted and in local currency until the club shares its weights, so they will not match FactSet.
- The engine runs on one machine: if it sleeps, that day's briefing is missed and shown as missed.
- A learning club's research tool, not investment advice.
