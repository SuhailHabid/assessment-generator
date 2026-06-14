# Assessment Generator

A web application for a higher-education provider that generates structured, quality-checked assessment questions using Claude.

**What you can do:**
- Generate a full question paper from a topic, qualification level, learning outcome, and difficulty
- Review each question's quality score and flags before releasing the paper
- Revise any question using AI feedback or edit it manually
- Export a marker copy (with memorandum) and a student copy (questions only) as PDF

**Stack:** Python 3.12 · FastAPI · Pydantic v2 · SQLAlchemy/SQLite · React 18 · TypeScript · TanStack Query · Tailwind CSS v4 · Anthropic API (with a mock fallback for keyless use).

---

## Sample output

The PDF below is real output from the tool — a 10-question, 28-mark paper on "How to build a business" at NQF 7 (introductory difficulty), generated with Claude Sonnet in a single API call. It includes a student question paper and a full marking memorandum with expected answers, rubric criteria, Bloom levels, and outcome alignment statements.

[`assessment-1-marker.pdf`](docs/samples/assessment-1-marker.pdf)

Key things to notice in the output:
- Every question targets a different concept within the topic (registration, break-even, PAYE, value proposition, funding, risk, distribution channels, etc.)
- MCQ distractors are plausible — all four options in Q4 are real SARS/CIPC forms; a student who doesn't know the answer cannot guess by elimination
- The break-even calculation in Q3 is mathematically correct, and the wrong options correspond to the two most common student errors
- Bloom levels progress from *apply* (MCQs) through *analyse* (short answers) to *evaluate* (Q5, Q10)
- The marking rubric for each short-answer question gives specific, observable criteria that two markers would apply consistently

---

## How to run

### Option A — Docker (one command, serves API + UI on one port)

```bash
# From the repo root. ANTHROPIC_API_KEY is optional — without it the app
# runs on the deterministic mock provider.
ANTHROPIC_API_KEY=sk-ant-... docker compose up --build
```

Open **http://localhost:8000**. Data persists in a named Docker volume.

### Option B — Local development (hot reload)

Backend (Python 3.12+):

```bash
cd backend
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                                 # add ANTHROPIC_API_KEY for LLM generation
uvicorn app.main:app --reload --port 8000
```

Frontend (Node 20+):

```bash
cd frontend
npm install
npm run dev          # http://localhost:5173 — proxies /api to :8000
```

Interactive API docs are at http://localhost:8000/docs.

Configuration lives in environment variables (see `backend/.env.example`): `ANTHROPIC_API_KEY`, `GENERATION_MODEL`, and `MAX_QUESTIONS` (questions allowed per assessment, default 20 — the UI reads this limit from the API).

### Tests

```bash
cd backend
python -m pytest tests/ -v
```

The suite (13 tests) covers the quality-check rules and the full API lifecycle — generate → list → revise → manual edit → export → delete — using the mock provider, so it runs with no API key and no cost.

### LLM vs mock generation

| Mode | When | Behaviour |
|---|---|---|
| **Anthropic LLM** | `ANTHROPIC_API_KEY` set | Real question generation and feedback-driven revision via Claude (`GENERATION_MODEL`, default `claude-sonnet-4-6`) |
| **Mock** | No key | Deterministic template questions, exercising every structure (MCQ options, rubrics, Bloom levels). Used by tests and for keyless demos |

The active provider is always shown as a badge in the UI header and stored against each generated assessment.

---

## Requirements coverage

| Requirement | Where |
|---|---|
| Generate, view, revise questions | Generation form → paper view; per-question **Revise with feedback** (AI regeneration) and **Edit text** (manual, re-runs quality checks) |
| Structured output with expected answers / marking guidance | Every question carries a model answer, a marking rubric whose marks must sum to the question total, a Bloom level and an outcome-alignment statement (`QuestionContent` schema) |
| Assessment quality consideration | Three layers: prompt rules, Pydantic schema validation, and a deterministic quality gate — see [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md#how-quality-works) |
| Persistence / export | SQLite persistence; PDF export in two copies: **marker** (question paper + marking memorandum) and **student** (question paper only, no solutions) |
| Validation & error handling | Pydantic validation on every input and on LLM output (with one structured retry); HTTP errors surfaced in the UI; quality flags shown per question |
| Separation of concerns | `generation/` (providers) ↔ `services/` (application logic) ↔ `routers/` + React (interface) — see architecture doc |
| Model choice & why | Claude Sonnet default, Haiku as cheap drop-in — rationale in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md#model-choice) |
| Deployment plan & monthly cost | [docs/DEPLOYMENT_AND_COSTS.md](docs/DEPLOYMENT_AND_COSTS.md) |

---

## Known limitations

1. **No authentication or roles.** The app has no login. For an internal pilot this is handled at the network layer (VPN-only access or a reverse-proxy basic-auth gate), but it means there is no per-user paper history or role separation between setters and moderators.
2. **Quality checks are heuristic, not factual.** The rule-based checker catches structural problems — rubric sums, a single correct MCQ key, Bloom/NQF mismatch, off-topic questions — but it cannot verify whether the content itself is factually correct. A human academic must still moderate every paper before use.
3. **Question-level revision only.** You can revise any single question, but there is no operation to rebalance the whole paper to a mark target or Bloom distribution.
4. **PDF export only.** The export module produces A4 question papers and marking memoranda. There is no `.docx`, Moodle XML, or QTI output.
5. **SQLite and a single process.** Right-sized for a small internal team, but not suitable for concurrent heavy load or multi-department use without a database and process upgrade.
6. **English only, South African NQF framing.** Prompts and Bloom-band mappings are built around the SA NQF. Adapting to another qualification framework or language requires changing configuration, not architecture.
7. **No API rate limiting.** There is nothing stopping a script from hammering `POST /api/assessments` and running up the Anthropic bill. For an internal pilot behind a VPN this is low risk, but it should be addressed if ever used in production.
8. **Soft limit of 20 questions per paper.** `MAX_QUESTIONS` defaults to 20. Going higher is possible by changing the env var, but large papers increase the chance of hitting the 10-minute API timeout (`timeout=600` in `anthropic_provider.py`, adjustable if needed). 20 questions is a practical ceiling for a single synchronous call.
9. **Single LLM call means slower large papers.** All questions are generated in one request so the model can see its own output and avoid repeating concepts. The trade-off is latency — a 20-question paper takes noticeably longer than a 5-question one. Parallel calls would be faster but each call would generate questions independently, making duplicates or overlapping concepts much more likely.
10. **Edge case: fewer questions than requested.** If the LLM returns duplicate questions (unlikely in a single call since the model sees its own output), the duplicates are removed and the paper may have one fewer question than requested. In practice this has not been observed, but it is not corrected automatically.
11. **No resource material grounding.** Questions are generated from the topic and learning outcome alone — the model draws on its general knowledge rather than specific course material. This means factual accuracy depends entirely on the model, and questions could fall outside the scope of what students have actually been taught.
12. **Quality scores degrade on off-topic revisions.** When a question is revised in a direction unrelated to the original topic, the model attempts to fit the new content into the assessment context. This can produce questions that superficially reference the topic while testing something entirely different — and the rule-based quality checker cannot reliably detect this, since it works on keyword overlap rather than semantic meaning. Any revised question should be reviewed by an academic before use.

## What I would improve next

**Near-term (low effort, high value):**

1. **Authentication.** SSO login so each academic has their own papers and access is controlled without relying on a VPN. FastAPI has solid OAuth2 support and most institutions already have an identity provider (Entra ID) ready to integrate. This is the highest-priority gap before any production deployment.
2. **Rate limiting on `POST /api/assessments`.** One FastAPI middleware is all it takes — prevents a runaway script from burning through the API budget.
3. **Version history.** Revisions bump a version counter but discard the previous content. Storing the full history would let reviewers see how a question evolved and roll back if needed.
4. **Additional export formats.** `.docx` with institutional letterhead and LMS import formats (Moodle XML). The export module is already isolated so new formats are additive.

**Longer-term:**

5. **Approval workflow.** A draft → moderated → released paper lifecycle with a "Share for review" button that notifies a peer, who can approve or leave comments before the paper is released.
6. **LLM-as-reviewer second pass.** A cheap Haiku call after generation to critique each question for factual accuracy — extends the quality gate beyond structural checks into content.
7. **Paper-level rebalancing.** An operation that adjusts the whole paper to hit a target total mark and Bloom distribution in one step, rather than question by question.
8. **Question bank.** A searchable bank of previously moderated questions that academics can pull from and reuse across papers.
9. **Resource material upload.** Let academics upload a file (lecture notes, textbook chapter, study guide) and generate questions grounded in that specific content rather than the model's general knowledge. This directly addresses the factual accuracy limitation — questions and answers would be traceable back to the source material. The Anthropic API already supports document inputs, so the main work is the file upload endpoint and injecting the content into the generation prompt.

**Recommended developer tooling:**

- **Pre-commit / pre-push hooks** — run linting, type checking, and the test suite automatically before commits and pushes so broken code never leaves the developer's machine.
- **Test coverage** — add `pytest-cov` to identify untested code paths: `python -m pytest tests/ --cov=app --cov-report=term-missing`. Set a minimum coverage threshold to enforce it.
- **Dependency scanning** — `pip audit` and `npm audit` to flag known vulnerabilities in dependencies.

- **Poetry + mise** — replace `requirements.txt` and manual venv with [Poetry](https://python-poetry.org) and [mise](https://mise.jdx.dev). Poetry locks transitive dependencies so installs are fully reproducible across machines. mise pins the exact Python and Node versions in a `.mise.toml`, replacing the vague "Python 3.12+ / Node 20+" requirement with a single file every developer uses automatically. Together they eliminate the "works on my machine" class of problems.
