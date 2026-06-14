# Architecture

## Structure

The app has three layers. Routers handle HTTP — they take a request, call the service, and return a response, nothing more. The service layer owns the work: invoking the generation provider, running quality checks, and persisting to the database. The generation layer takes a spec and returns questions; it has no knowledge of HTTP or the database. The React frontend is purely presentational — no assessment logic lives there.

This separation means the LLM provider can be swapped without touching the service layer, and the test suite runs against a mock with no API key and no route changes.

## Architecture decisions and trade-offs

**FastAPI over Django or Flask.** FastAPI validates requests and responses against the same Pydantic models used throughout the data layer, eliminating a separate validation library. Django's ORM, admin, and auth system are out of scope. Flask would require bolting on validation separately.

**`QuestionContent` as the single source of truth.** Every path through the app — API input, LLM output parsing, manual edits, and database reads — validates questions through the same Pydantic model, so rules are enforced identically everywhere. Invalid questions (rubric marks that don't sum correctly, multiple correct MCQ keys) are rejected outright; silent auto-correction would allow papers with wrong mark totals to reach export.

**One LLM call for the whole paper.** A single call gives the model full visibility of every question it has written, reducing concept repetition. The cost is latency — a 20-question paper is noticeably slower than a 5-question one. Parallel calls would reduce latency but each would generate in isolation, making overlapping concepts significantly more likely.

**Synchronous request handling.** Generation runs inside the HTTP request rather than a background job queue, keeping the architecture simple — no worker process, no polling endpoint. The trade-off is that the connection stays open for the full duration of a large paper. At current scale this is acceptable; under higher load a task queue (Celery, ARQ) with a WebSocket progress stream is the right upgrade path.

**Structured JSON output with one retry.** The prompt instructs the model to return a raw JSON array. On a malformed response the error is fed back and the model is asked to correct it once; a second failure raises an explicit error to the user rather than saving bad data. Using Anthropic's tool-use API would eliminate this parsing brittleness at the cost of slightly more complex prompt construction.

**SQLite with JSON columns for question content.** Questions are semi-structured and always read or written whole — no query ever targets individual rubric rows, so a JSON column is appropriate. Assessment metadata that is actually queried (title, timestamps) gets proper columns. Everything goes through SQLAlchemy, so migrating to Postgres later is a connection-string change with no application-layer changes.

**Deterministic quality checks over an LLM-as-reviewer.** Rule-based checks are fast, free, and fully explainable, but limited to structural problems — Bloom mismatch, draft language, keyword alignment. An LLM reviewer could assess factual accuracy and content quality, but using the LLM to review its own initial output introduces self-bias: in practice, models rate their own questions highly regardless of actual quality. This bias is reduced on revisions, where the model reviews a question it did not originally write, making AI review a viable addition to the revision flow specifically. The current approach defers content review to a human moderator and keeps the initial generation path fast.

**No authentication.** Omitted to keep the pilot scope focused. Access control can be handled at the network layer (VPN or reverse-proxy basic auth). The trade-off is no per-user paper history and no role separation between setters and moderators — authentication is the highest-priority gap before any production deployment.

**Mock provider.** Running without an API key allows evaluation, testing, and demos at zero cost with a fully deterministic test suite. The trade-off is that mock output is templated and watermarked and cannot demonstrate real generation quality.

**Version counter on edits.** Both AI revision and manual edits increment a version number and re-run quality checks. Full revision history was cut for time and is listed in the known limitations.

**reportlab for PDF.** Pure Python with no system dependencies, keeping Docker simple and local setup to a single pip install. Exports two copies: a marker copy with the memorandum and a student copy without.

## How quality works

Three layers, with a human at the end.

**Prompting** is the first line. The generation prompt specifies the rules: questions must assess the stated learning outcome, the Bloom level must match the NQF qualification, MCQ distractors must be believable wrong answers with exactly one correct key, and rubric marks must sum to the question total. This shapes output but does not guarantee it.

**Schema validation** is the hard gate. Pydantic rejects structurally invalid questions — wrong option counts, multiple correct MCQ keys, rubrics that don't add up. A question that fails here cannot be saved, displayed, or exported. If the LLM produces invalid output, the error is fed back in a retry; a second failure raises an explicit error to the user rather than saving bad data.

**Quality checks** run after validation. These are deterministic rules covering clarity (question length, double negatives, banned patterns like "all of the above"), difficulty (Bloom level within the NQF band, marks proportionate to question type), outcome alignment (question text references the learning outcome's subject-matter words, not just the topic), and answer validity (model answer present, no draft reasoning in the output). Each question receives a 0–100 score and a list of flags displayed in the UI.

On alignment: instruction verbs ("explain", "evaluate") are stripped from the learning outcome before comparison — those words appear in every question and carry no signal. Only subject-matter words are compared. If no alignment is found the score is hard-capped at 40 regardless of other checks, because a structurally correct question that does not test the right thing is still unusable.

**What the score can and cannot tell you.** The 0–100 score is a structural safety signal, not a measure of whether a question is actually good. It reliably catches missing answers, rubric arithmetic errors, banned MCQ patterns, Bloom level outside the NQF band, and questions with no vocabulary overlap with the learning outcome. It cannot catch factually wrong answers, questions that are confusingly worded but syntactically valid, self-reported Bloom levels that don't reflect the question's actual cognitive demand, or topic drift after revision — where the model wraps an off-topic question in domain-adjacent language and the keyword check passes. A question can score 100 and still be poor. Treat the score as a triage signal that surfaces questions worth a closer look, not as a substitute for human review.

Adding an AI reviewer on the revision path is a viable future improvement — it could assess answer plausibility, wording clarity, and subject appropriateness in ways rule-based checks cannot. The cost is added latency and API spend on every revision, so it would be better suited as an opt-in action or triggered only when the rule-based score drops below a threshold.

**Known limitation — similarity detection.** Near-duplicate detection uses keyword overlap: stop words are stripped and remaining words are compared as sets. This catches obvious surface repetition but misses paraphrased duplicates — "list the advantages" and "enumerate the benefits" share no keywords yet test the same thing. Embedding-based cosine similarity would catch these cases.

**Known limitation — quality score does not detect topic drift after revision.** When a question is substantially rewritten — for example, a business studies question revised to require Python code — the checker can still return a high score because the model tends to retain domain vocabulary in the revision ("write a Python script to calculate profit margin"). The alignment check tests word presence only; it has no concept of whether the question type is appropriate for the subject. Heavily revised questions should always be reviewed manually.

## Model choice

**Claude Sonnet (`claude-sonnet-4-6`)** is the default, configurable via the `GENERATION_MODEL` environment variable.

Generating a good MCQ requires believable distractors, a single defensible correct answer, and a rubric that maps to what the question actually asks — a judgement task, not retrieval. Sonnet at 3 USD/15 USD per million input/output tokens is the right balance of capability and cost for it.

Haiku (1 USD/5 USD) produced noticeably weaker rubrics and distractors that were too obviously wrong — viable for cheap draft generation but not as the primary model. Opus costs roughly 1.7× Sonnet with no measurable quality improvement for this type of short structured generation.

Because all providers sit behind a two-method interface (`generate` and `revise`), switching vendor or model is one new class — nothing else changes.

Cost per paper is a few US cents — see [DEPLOYMENT_AND_COSTS.md](DEPLOYMENT_AND_COSTS.md) for the full breakdown.