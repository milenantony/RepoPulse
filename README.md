# RepoPulse

## Local workspace

Start Django and the Celery worker using the commands below. Then run the Next.js frontend in another CMD window:

```cmd
cd frontend
npm ci
npm run dev
```

Open `http://127.0.0.1:3000/` for Home, How It Works, Workspace, and analysis results. Next.js serves those pages and forwards authentication and API requests to Django at `http://127.0.0.1:8000` by default. Set `REPOPULSE_BACKEND_URL` before starting Next.js to use a different backend origin. If the frontend origin changes, add it to `DJANGO_CSRF_TRUSTED_ORIGINS`. If this is a fresh local database, create an account with `uv run --locked python backend\manage.py createsuperuser`.

You can also create an account from the website or use **Analyze as a guest**. A guest run streams progress and results directly from Django and does not create a repository, analysis, report, or history record. Its report is available only in the current browser page. Saved runs continue to use Celery and PostgreSQL.

The **Analyze a repository** link opens the saved workspace for signed-in users and the guest analyzer for signed-out visitors. Visit **Scoring** for the analysis flow, sample limits, and the six scoring categories.

Use **New analysis** to submit a public GitHub repository. In **Your analyses**, search by owner, repository name, or GitHub URL and narrow the results by status and mode. Open **View run** to go to the dedicated results page. The run updates there while it is queued or running. Completed and partial runs expose report exports, contribution readiness, evidence lookup, and comparison against earlier runs for the same repository. Use **Retry analysis** when available to resume saved checkpoints.

Use **Copy analysis link** to bookmark the selected analysis, view, and opened evidence record. The link opens for the analysis owner after sign-in. **Checklist** saves contribution tasks for each analysis. **Trends** shows the latest 30 scored runs for the same repository, with score changes limited to comparable runs and coverage gaps marked.

Saved runs are grouped into repository cards. **Delete** on a card removes your saved runs and checklist progress for that repository after confirmation. Runs must finish before the repository card can be deleted.

## Backend setup

Use the existing PostgreSQL setup and add the variables from backend/.env.example to your local backend/.env. Supply a token for GitHub's hosted read-only MCP server and, for Standard analysis, a Gemini key and model identifier (the CrewAI model identifier includes the gemini/ provider prefix). Run a Redis or Valkey broker at CELERY_BROKER_URL. The worker uses the solo pool for local Windows development.

From the project root in CMD:

```cmd
uv sync --locked
uv run --locked python backend\manage.py migrate
uv run --locked python backend\manage.py runserver
```

In another CMD window:

```cmd
cd backend
uv run --locked python -X utf8 -m celery -A config worker --pool=solo --loglevel=INFO
```

Sign in at /api-auth/login/. POST a repository_url and quick or standard mode to /api/analyses/. The API returns 202. For the new analysis UUID, GET status/ for progress, GET results/ for snapshot, metrics and agent findings, or POST retry/ for a failed or partial run. Existing pending analyses can also be submitted with retry/. Quick mode collects evidence and calculates deterministic metrics. Standard mode also runs up to four specialists through CrewAI Flow and persists each validated result.

Scoring v1 uses inspected records, a 90-day inactivity threshold, and root-level documentation and testing indicators. Missing categories expose null scores and an assessed-points total. Branch-head activity is measured on up to five sampled branches. Up to ten recent Actions runs are collected when GitHub permits it. Maintainer response and PR review timing require additional evidence.


## Reports

For an owned completed or partial analysis, GET `/api/analyses/<uuid>/report/` for JSON. Add `?output=md` for Markdown, `?output=html` for HTML, or `?output=pdf` for a PDF download. In-progress and failed analyses return 409. Requests for another user's analysis return 404.

Quick and Standard runs persist a versioned report after deterministic scoring and any specialist stages. When configured, Gemini's Report Agent prioritizes recommendations using the metrics and validated findings. The application resolves citation IDs to GitHub links from the collected snapshot. Missing Gemini configuration uses deterministic recommendations. Provider failures and invalid citations use the same recommendations and set the source to `provider_fallback`. A Report Agent failure keeps the analysis status determined by collection and the specialist stages.

Completed or partial Day 8 analyses with saved metrics are rendered on demand from their saved checkpoints with source `legacy`. Reading a legacy report makes no provider calls and leaves the analysis row untouched. Retrying an eligible analysis still uses its existing collection and specialist checkpoints, and saves a new report for that attempt.

The score uses the Day 8 scoring version and the sample timestamp. Documentation awards 10 points for a root README, 5 for a root docs entry, and 5 for root contribution guidance. Testing and CI award 5 points each for recognized test and CI signals. Issues and pull requests each award up to 20 points based on the share of open items with known update dates that have been inactive for less than 90 days. A sample with no open items earns the full points for that category. Development activity awards 2 points per sampled commit from the last 90 days, up to 20 points, when assessable for an active repository. Branch management awards up to 10 points based on the share of assessed non-default branches whose heads are less than 90 days old. Unassessed categories earn no contribution to either the assessed or earned point totals. A score out of 100 is available only if all 100 points were assessable.

Coverage records which GitHub sections were available, their inspected counts where provided, and their collection limits. Counts and recommendations describe the collected samples.

## Contribution readiness and snapshots

These routes are relative to `/api/analyses/<uuid>/` and require the analysis owner.

| Route | Response |
|---|---|
| `readiness/` | Root README, contribution guide, code of conduct and license signals, open starter issues, and whether the repository is archived when recorded. |
| `evidence/` | Saved evidence and coverage by section. Use `?section=issues` to select one section or `?id=issues:42` to look up a citation by its exact ID. URL-encode query values when needed. |
| `history/` | The owner's runs for this repository, newest first. Use `limit` and `offset` to page through results. |
| `checklist/` | Contribution tasks and saved progress. Send `PUT` with an `item` ID and a Boolean `completed` value to update a task. |
| `trends/` | Chronological scores and readiness signals from the owner's latest 30 scored runs for this repository. |
| `diff/` | The current snapshot compared with its nearest earlier completed or partial snapshot. Use `?base=<uuid>` to select an earlier run for the same repository. |

Readiness reports each signal as `observed`, `not_observed`, or `unknown`. Root file signals use sampled root entries. Starter issues use sampled open issues labeled `good first issue` or `help wanted`. Readiness citations identify the saved evidence behind each observed signal. The report includes readiness for current and historical analyses with saved evidence.

Snapshot diffs compare sections available in both runs and identify entered and left sample IDs plus changed fields on shared IDs. Sampling limits differ by mode, so an item can enter or leave the sample while it still exists on GitHub. A diff returns 409 when a required snapshot is unavailable.

## Backend release checks

From the project root in CMD, use the bundled SQLite and in-memory broker test settings for the automated suite:

```cmd
uv run --locked python -X utf8 backend\manage.py test analyses repositories --settings=config.day8_test_settings
uv run --locked python -X utf8 backend\manage.py makemigrations --check --dry-run
uv run --locked python -X utf8 backend\manage.py migrate --check
```

For a live check, start the PostgreSQL-backed API and Redis-backed worker with the configured GitHub and Gemini credentials. Submit a Standard analysis and check its terminal status, report source, and all four report formats. Follow a readiness citation through the evidence endpoint, then use history and diff with a previous run for the same repository. Confirm that a second user receives 404 for the analysis endpoints.

For production, set `DJANGO_DEBUG=false`, set `DJANGO_ALLOWED_HOSTS` to the comma-separated deployment hostnames, and configure HTTPS. With debug disabled, Django redirects HTTP to HTTPS and uses secure session and CSRF cookies. Set `DJANGO_SECURE_HSTS_SECONDS` after confirming the site works over HTTPS. Set `DJANGO_SECURE_HSTS_INCLUDE_SUBDOMAINS=true` only when all subdomains are HTTPS-ready, and `DJANGO_SECURE_HSTS_PRELOAD=true` when you intend to support browser preloading. Configure SMTP using `DJANGO_EMAIL_HOST`, `DJANGO_EMAIL_PORT`, `DJANGO_EMAIL_USER`, `DJANGO_EMAIL_PASSWORD`, `DJANGO_EMAIL_USE_TLS`, and `DJANGO_DEFAULT_FROM_EMAIL`. Run `uv run --locked python backend\manage.py check --deploy --fail-level WARNING` against the production configuration.
