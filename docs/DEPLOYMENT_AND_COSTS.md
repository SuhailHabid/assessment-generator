# Deployment and costs

## Deployment

The Dockerfile builds the React app and bundles it with the API into a single container on port 8000. One container, one port.

Steps to get it running if required in a production environment:

1. **Provision a VM.** Lightsail 2 GB or any small internal VM works fine. This is not a heavy workload.
2. **Start the app.** Run `docker compose up -d --build` with `ANTHROPIC_API_KEY` in the host environment. Never put the key in the repo.
3. **Add HTTPS.** Put Caddy in front — it handles certificates automatically. Two lines of config on an internal hostname and you're done.
4. **Lock it down.** The app has no login screen, so restrict access at the network level — VPN-only, or hook it into the institution's SSO (Entra ID) via Caddy forward-auth, or build authentication.
5. **Back up the database.** Run this nightly:
   ```bash
   sqlite3 /data/assessments.db ".backup /tmp/backup.db" && \
   aws s3 cp /tmp/backup.db s3://your-bucket/assessgen/$(date +%F).db
   ```
   Restore is just copying the file back. SQLite's single-file nature makes backups trivial.
6. **Set a spend alert** on the Anthropic console — something like $50/month — so you know immediately if something goes wrong.

To update: `git pull && docker compose up -d --build`. No database migrations needed yet; add Alembic when the schema changes after launch.

To scale later: point `DATABASE_URL` at a managed Postgres and run multiple uvicorn workers. No code changes required.

---

## Cost estimate

Pricing based on Claude Sonnet 4.6 (`claude-sonnet-4-6`) at 3 USD per million input tokens / 15 USD per million output tokens — verified June 2026 via [Anthropic model docs](https://docs.anthropic.com/en/docs/about-claude/models/overview).

**Token estimate per operation:**

| Operation | Input tokens | Output tokens | Cost each |
|---|---|---|---|
| 10-question paper | ~1,300 | ~8,000 | ≈ $0.12 |
| 20-question paper | ~1,500 | ~16,000 | ≈ $0.24 |
| Revise one question | ~1,800 | ~900 | ≈ $0.02 |

**Assumed monthly volume:** 150 papers (mix of 10 and 20 questions, avg ~12 questions) + 300 revisions.

| Line item | Monthly (USD) |
|---|---|
| Anthropic API | ~$24.00 |
| VM — Lightsail 2 GB | $12.00 |
| S3 backup storage | < $1.00 |
| Caddy / TLS | $0.00 |
| **Total** | **≈ $37 / month (~R680)** |

**Heavy month (3× volume):** LLM cost ~$72, total ~$85/month. Spend alert catches this early.

**Budget mode:** Set `GENERATION_MODEL=claude-haiku-4-5` — roughly 5× cheaper but rubric quality is noticeably weaker. Fine for rough drafts that academics will rework.

**No API key:** Mock provider runs at zero cost. Useful for demos and onboarding new users.

---

## Alternative model pricing

DeepSeek's API is significantly cheaper (verified June 2026):

| Model | Input / MTok | Output / MTok |
|---|---|---|
| DeepSeek-V4-Flash | $0.14 | $0.28 |
| DeepSeek-V4-Pro | $0.44 | $0.87 |
| Claude Sonnet 4.6 | $3.00 | $15.00 |

At those rates, the same monthly volume would cost around 3 USD in API fees versus 24 USD with Sonnet.

The cost difference is real but not meaningful at this scale — $21/month. Claude was chosen for its reliability on structured JSON generation and its instruction-following on complex rubric constraints, both of which were validated in testing. If cost becomes a concern at higher volumes, DeepSeek is a viable swap — the provider abstraction means it is one new class, nothing else changes.

---

