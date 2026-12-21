# Bearcat Career AI

**An AI career advisor and internship-hunting agent for University of Cincinnati students, with a readiness dashboard for advisors.** It reads a student's materials, checks them the way an employer would, finds live internships, and writes tailored resumes that can't invent experience.

![Student dashboard with ranked internship matches, fit scores and reasons](docs/images/matches.png)

<sub>Screenshots use a fictional student. The job postings are real.</sub>

**Built with:** Python · FastAPI · SQLAlchemy · SQLite · Next.js 15 · React 19 · TypeScript · Tailwind · Playwright · Gemini / Groq / OpenAI / Anthropic

## Highlights

- **Live data, no mock jobs.** One run pulled about 8,750 postings from 27 sources (Google Jobs plus public Greenhouse, Lever and Ashby boards) and narrowed them to 296 internships and co-ops.
- **A resume guardrail in code, not just in the prompt.** Every AI-written bullet must cite its source. A rewrite that adds a number or skill the source doesn't support is thrown out and the original bullet is kept.
- **Works without any API key.** Each integration has a fallback, and an overloaded AI model triggers a switch to a lighter one, then retries.
- **Live progress.** The pipeline streams each step to the browser over Server-Sent Events.

| Live agent progress | Background report |
|---|---|
| ![Agent progress with a live event log](docs/images/progress.png) | ![Background report with severity levels and fixes](docs/images/audit.png) |
| **Advisor dashboard** | **Tailored one-page resume** |
| ![Advisor table with readiness scores and risk flags](docs/images/advisor.png) | ![Tailored resume PDF for the fictional student](docs/images/tailored-resume.png) |

## How it works

```mermaid
flowchart LR
  A[Resume, LinkedIn PDF,<br/>GitHub, portfolio] --> B[Ingestion]
  B --> C[StudentProfile]
  C --> D[Background audit]
  D --> E[Job discovery<br/>and scoring]
  E --> F[Networking]
  F --> G[Readiness score]
  E -. on demand .-> H[Resume tailoring] --> I{Guardrail} --> J[One-page PDF]
```

## Features

- **Student View** — upload a resume, LinkedIn PDF and Handshake text, link GitHub and a portfolio, then run the AI agent. It:
  1. builds one merged `StudentProfile` from every source,
  2. runs an **employer-style background check** (resume↔LinkedIn conflicts, unprofessional email, leaked API keys and profanity on GitHub, dead portfolio links, and on Pro a deep web-footprint search), with HIGH/MEDIUM/LOW severity and concrete fixes,
  3. finds **live internships and co-ops** (SerpApi Google Jobs + public Greenhouse/Lever/Ashby boards) and scores each one 0–100,
  4. finds **real people** to contact (UC alumni first, then recruiters, then hiring managers) and drafts LinkedIn notes under 300 characters,
  5. on demand, **tailors a one-page ATS-friendly PDF resume** per job, with a guardrail that blocks invented metrics or skills.
- **Advisor View** — every student's readiness score, HIGH-flag alerts, top matches and run status. Advisors can run the pipeline for a student, edit their materials, override fit scores, dismiss flags, and export CSV (Pro).
- **Free vs Pro** plans are enforced in the backend (HTTP 402/403 with an upgrade payload). Billing uses Stripe Checkout in test mode, and a **dev Free/Pro toggle** in the navbar lets you test Pro features without Stripe.

Every API key is optional. When a key is missing, that feature degrades and the UI says what is missing. **No mock jobs or fake people are ever shown.**

---

## Repository layout

```
backend/    FastAPI + SQLAlchemy (SQLite) — agent pipeline, parsers, plans, billing
  app/services/  ingestion · background_audit · job_search · resume_tailor · networking · pipeline · llm/
  app/data/ats_boards.yaml   public ATS boards to search (edit freely)
  tests/                     pytest suite (parsers, audit, guardrail, plan limits)
frontend/   Next.js 15 (App Router) + TypeScript + Tailwind v4 + shadcn/ui
```

## Prerequisites

- **Python 3.12+** (tested on 3.14)
- **Node.js 20+** (tested on 24)

## 1 · Backend setup

**Windows (PowerShell)**
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m playwright install chromium     # PDF engine (~150 MB, one time)
Copy-Item .env.example .env               # then edit .env and add any keys you have
uvicorn app.main:app --reload --port 8000
```

**macOS / Linux**
```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m playwright install chromium
cp .env.example .env
uvicorn app.main:app --reload --port 8000
```

The SQLite database is created on first start at `backend/data/bearcat.db`. Uploads and generated PDFs also live under `backend/data/`, which is gitignored. API docs: http://localhost:8000/docs

> If `Activate.ps1` is blocked, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once, or call `.\.venv\Scripts\python -m uvicorn app.main:app --reload` directly.
> If Chromium isn't installed, resumes fall back to `xhtml2pdf` (plainer layout, but still works).

## 2 · Frontend setup

**Windows (PowerShell)**
```powershell
cd frontend
npm install
Copy-Item .env.local.example .env.local
npm run dev
```

**macOS / Linux**
```bash
cd frontend
npm install
cp .env.local.example .env.local
npm run dev
```

Open http://localhost:3000. Create a **student** account, upload a resume and run the agent. Then create an **advisor** account; the navbar account menu switches between them.

## 3 · API keys (all free tiers, all optional)

Set these in `backend/.env`:

| Variable | What it unlocks | Without it |
|---|---|---|
| `LLM_PROVIDER` + `GEMINI_API_KEY` ([get one](https://aistudio.google.com/apikey)) or `GROQ_API_KEY` ([get one](https://console.groq.com/keys)) | LLM profile structuring, fit re-ranking, bullet rewriting, personalized outreach, footprint triage | Heuristic mode: rule-based parsing and scoring, bullets reordered but not rewritten, template messages |
| `OPENAI_API_KEY` / `ANTHROPIC_API_KEY` | Optional paid drop-ins (`LLM_PROVIDER=openai` or `anthropic`) | — |
| `SERPAPI_KEY` ([sign up](https://serpapi.com/users/sign_up), 250 searches/mo) | Google Jobs: Workday employers such as P&G, Kroger, GE Aerospace, Fifth Third | Only the public ATS boards in `app/data/ats_boards.yaml` |
| `TAVILY_API_KEY` ([sign up](https://app.tavily.com)) | Reliable web search for networking and the footprint audit | DuckDuckGo fallback (no key, but rate-limited) |
| `GITHUB_TOKEN` (fine-grained, public read-only) | 5,000 req/hr and pinned-repo detection | 60 req/hr; top repos are checked instead of pinned ones |
| `APOLLO_API_KEY` | Verified work emails for contacts (Pro only) | LinkedIn profile links only |
| `STRIPE_SECRET_KEY` (`sk_test_…`), `STRIPE_WEBHOOK_SECRET`, optional `STRIPE_PRICE_ID` | Real Stripe Checkout (test mode) on `/pricing` | Use the dev Free/Pro toggle |

If the main Gemini model is overloaded, the app switches to `GEMINI_FALLBACK_MODEL` automatically. Gemini's free tier may use submitted content to improve Google's products, so test with a sample resume.

Restart uvicorn after editing `.env`. Check `GET /api/health/integrations` to see what the backend detected.

### Stripe test mode (optional)
1. Put your `sk_test_…` key in `STRIPE_SECRET_KEY`. With no `STRIPE_PRICE_ID`, a $9/mo price is created inline.
2. To receive webhooks locally, install the [Stripe CLI](https://docs.stripe.com/stripe-cli), then run:
   ```
   stripe listen --forward-to localhost:8000/api/billing/webhook
   ```
   and copy the `whsec_…` value it prints into `STRIPE_WEBHOOK_SECRET`.
3. Pay with test card `4242 4242 4242 4242`. The success page also confirms the session with Stripe directly, so the upgrade works even if the webhook isn't running.

### Dev mode
`DEV_MODE=true` (backend) and `NEXT_PUBLIC_DEV_MODE=true` (frontend) show the **Dev: Free ⇄ Pro** switch in the navbar. Set `DEV_MODE=false` for anything shared.

## Plans

| | Free | Pro |
|---|---|---|
| Job matches per run | Top 5 | Unlimited |
| Tailored PDF resumes | 2 / month | Unlimited |
| Networking contacts per company | 3 | 5 (+ Apollo verified email if configured) |
| Background audit | Consistency + GitHub scan | + deep digital-footprint search |
| Advisor View | Up to 5 students | Unlimited + CSV export |

Limits live in `backend/app/services/plans.py`. When a Free user hits a cap, the API returns `402` (metered) or `403` (Pro-only feature) with:
```json
{"detail": {"error": "upgrade_required", "feature": "resumes_per_month", "limit": 2, "used": 2, "plan": "free", "message": "...", "upgrade_url": "/pricing"}}
```
The frontend opens an upgrade dialog whenever it gets one. A Pro advisor's seat unlocks Pro features for runs and resumes they trigger on a student's behalf.

## How the guardrails work

- **Resume tailoring**: every output bullet must cite a `source_ref` (item id + bullet index) from the master profile. A rewrite is rejected, and the original bullet kept, if it adds any number or metric not in the source bullet, or any skill or tool not evidenced by that same role or project. Rejections are listed in the API response and in a toast.
- **Job scoring**: "matched skills" are filtered to skills that are actually in your profile.
- **Networking**: only results with a real `linkedin.com/in/…` URL that mention the target company are kept. Messages are hard-limited to 300 characters.
- **Secrets**: any key found on GitHub is masked in the report (`AKIA…******…OP`) and never stored in full.

## Who did what

**Evan Pontrich: product and technical direction**
- Defined the product: the problem, the student and advisor roles, the five-step pipeline, and the Free and Pro plans.
- Chose the stack (FastAPI, SQLite, Next.js, TypeScript) and required a provider-agnostic AI layer that runs on free tiers.
- Set the rules that shape the system: never fabricate resume content, no mock jobs or people, no scraping behind UC single sign-on, and plan limits enforced in the backend.
- Reviewed and approved the architecture, database schema and API plan before any code was written.

**Claude Code (AI assistant): implementation**
- Wrote the backend, frontend, tests and documentation to that spec, and debugged them against live APIs.

## Notes and limits

- This is a local MVP and a student project, not affiliated with or endorsed by the University of Cincinnati.
- Contact results come from web search and can match the wrong person. Check each profile before reaching out.
- Stripe checkout and Apollo enrichment are implemented but have not been tested with real accounts.
- Handshake is never scraped (it sits behind UC SSO). Paste text or upload a PDF export instead.
- Sign-in is a local MVP (no password; the user id is sent as an `X-User-Id` header). Replace `get_current_user` in `backend/app/deps.py` with real auth before deploying.
- Interrupted runs (for example after a server restart) are marked failed on startup. Just run again.
- DuckDuckGo and X-ray search results vary. If a run finds no contacts, try again later or add `TAVILY_API_KEY`.

## Tests

```powershell
cd backend
.\.venv\Scripts\python -m pytest -q
```

```powershell
cd frontend
npx tsc --noEmit
npm run build
```
