# Adzuna API Notes

Official docs: https://developer.adzuna.com/ (interactive explorer: https://developer.adzuna.com/activedocs).
**Verify anything marked (verify) during the Phase 0 spike and update this file with what you observe.**

## Auth

Every request needs `app_id` and `app_key` as query params. Free key from https://developer.adzuna.com/signup.
Keys go in `.env` as `ADZUNA_APP_ID` / `ADZUNA_APP_KEY`.

## Quotas (verify on your dashboard)

Free tier is roughly **25 requests/minute, 250/day, 1,000/week, 2,500/month**. That is tight, so:
- client-side throttle (token bucket, ~20 req/min)
- on-disk response cache in dev (`ADZUNA_CACHE=1`, `.cache/adzuna/`, keyed by a hash of the params)
- a per-run request budget (`ADZUNA_MAX_REQUESTS_PER_RUN`, default 15). The fetch loop keeps one request back
  for the baseline call, and identical requests within a run are served from memory.

## Supported countries (path segment, lowercase)

`gb, us, at, au, be, br, ca, ch, de, es, fr, in, it, mx, nl, nz, pl, sg, za`

The country is part of the URL, so the agent **must resolve a country code from the location**
("Bangalore" -> `in`, "Texas" -> `us`). Unsupported country -> clarify or stop gracefully with a clear message.

Default currency per country (Adzuna returns salaries in local currency):
`gb GBP, us USD, in INR, au AUD, ca CAD, de/fr/es/it/nl/at/be EUR, ch CHF, br BRL, mx MXN, nz NZD, pl PLN, sg SGD, za ZAR`.

## Endpoints we use

### 1. Search: `GET /v1/api/jobs/{country}/search/{page}`

| Param | Notes |
|---|---|
| `what` | keywords (all must match) |
| `what_or` | any of these keywords, which is useful for title variants |
| `what_phrase` | exact phrase |
| `title_only` | keywords matched against the title only, giving better relevance |
| `what_exclude` | exclude keywords (e.g. `civil` when searching software engineer) |
| `where` | free-text location ("Bangalore", "Texas", "Austin, Texas") |
| `distance` | km around `where` |
| `max_days_old` | recency filter |
| `results_per_page` | max **50** |
| `sort_by` | `date`, `salary`, `relevance` |
| `salary_min`, `salary_max`, `full_time`, `part_time`, `contract`, `permanent` | optional filters |
| `category` | category tag (e.g. `it-jobs`), from the categories endpoint |
| `content-type` | `application/json` |

Response (key fields):

```json
{
  "count": 1234,            // total matching ads in Adzuna (market-size signal, not just this page)
  "mean": 65000.0,          // mean salary of matching ads (includes predicted salaries)
  "results": [{
    "id": "4567890123",
    "title": "Senior Data Analyst",
    "description": "Truncated snippet (~500 chars) ...",
    "created": "2026-12-01T09:12:33Z",
    "company": {"display_name": "Acme Corp"},
    "location": {"display_name": "Bangalore, Karnataka", "area": ["India", "Karnataka", "Bangalore"]},
    "salary_min": 600000, "salary_max": 900000,
    "salary_is_predicted": "0",          // "1" means Adzuna estimated it. NOT employer-disclosed
    "contract_time": "full_time", "contract_type": "permanent",
    "category": {"tag": "it-jobs", "label": "IT Jobs"},
    "redirect_url": "https://www.adzuna.co.in/..."
  }]
}
```

### 2. Baseline for hiring outlook

Same search endpoint with **no `what`** for the same `where`, `results_per_page=1`. That gives the total ads and
mean salary for the whole local market, so for one extra request we get:
- **demand share** = role `count` / all-jobs `count`
- **pay premium** = role disclosed median / all-jobs `mean`

### 3. Optional: `GET /v1/api/jobs/{country}/categories` (category tags), `/histogram` (salary distribution)

## Observed in the Phase 0 spike (2026-12-12, `max_days_old=30`, page 1 of 50)

Fixtures in `tests/fixtures/adzuna_*.json` (produced by `scripts/adzuna_spike.py`).

| Query | `count` | `mean` | Salary present | Predicted | Disclosed | Dup (title, company) |
|---|---|---|---|---|---|---|
| data analyst / Bangalore / in | 212 | 1,390,000 INR | 6/50 | 0 | 6 (12%) | 1 |
| software engineer / Texas / us | 4,055 | 138,460 USD | 50/50 | 42 | 8 (16%) | 21 |
| engineer / Texas / us | 27,334 | 119,228 USD | 50/50 | 26 | 24 (48%) | 16 |
| (all jobs) / Bangalore / in | 15,374 | 1,136,392 INR | | | | |
| (all jobs) / Texas / us | 222,932 | 76,996 USD | | | | |

What this means for the design:
- **India rarely discloses pay** (12%) and Adzuna does not predict it there, so Bangalore salary bands rest on very
  few postings. The agent should fetch all pages (212 fits in 5 requests) and tag salary insights Low/Medium.
- **The US is dominated by predicted salaries** (84% for software engineer). Excluding them (D8) is essential, or the
  disclosure share would read as 100%.
- **Disclosed values seen so far are annual** (lowest US midpoint 100k, lowest INR 600k). Keep the hourly/monthly
  heuristics but expect them to fire rarely.
- **Multi-city reposts**: the same requisition appears once per city with identical title, company and salary
  (e.g. IBM "Confluent - Staff Software Engineer" in Austin and Dallas). Unique `id`s, so dedupe needs a fuzzy key.
- **Irrelevant noise**: generic gig ads ("Mobile Software Engineer (part time work from home) - AI Trainer",
  DataAnnotation) match broad queries. Use per-posting LLM relevance plus a deterministic title filter.
- **"Engineer, Texas"** returns subsea, fire protection, nuclear and software roles mixed together, which confirms it must trigger clarification.
- **Baseline ratios** (role `count` / all-jobs `count`; role `mean` / all-jobs `mean`, both including predicted, so
  like for like): Data Analyst Bangalore 1.4% share, 1.22x pay; Software Engineer Texas 1.8% share, 1.80x pay.
- `description` is **always cut at exactly 500 chars**. `contract_time` is missing on more than 50% of ads.
  Extra fields `__CLASS__` and `adref` can be ignored.
- **`redirect_url` contains our `app_id`** (`utm_source=`). Redact it before saving fixtures, samples or logs.

## Quirks to handle

- `description` is a **truncated snippet**, so skill extraction sees partial text. Treat this as a known limitation and
  say so in the README and write-up. Do not scrape `redirect_url` pages.
- `salary_is_predicted == "1"`: exclude from "disclosed pay" share and from the disclosed salary band; may be
  reported separately as "Adzuna estimate (low confidence)".
- `salary_min == salary_max` is common: treat as a point value.
- Hourly / monthly values appear inside "annual" fields (e.g. US `salary_min: 18`, India monthly `45000`).
  Normalise with per-currency magnitude heuristics in `analysis/salary.py`.
- The same job is often reposted: dedupe by `id`, then by normalised `(title, company, city)`.
- `created` is ISO-8601 UTC. Recency is measured against run time.
- Errors: 401/403 bad keys (fail fast, clear message), 429 rate limit (backoff + retry), 5xx/timeouts (retry with
  exponential backoff, max 3), 400 bad params (record + skip that call).
