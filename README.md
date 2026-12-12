# RepoPulse

RepoPulse helps you understand a public GitHub repository before using or contributing to it. Paste a repository URL to get a health score, a contribution checklist, and recommendations linked to GitHub evidence. Sign in to save and compare runs, or try a one-time guest analysis.

## Run locally

You’ll need **Python 3.13**, **uv**, **Node.js and npm**, **PostgreSQL**, and **Redis or Valkey**. Start PostgreSQL and the message broker before running the commands below.

From the project root in Windows CMD, create your local config if it doesn’t already exist.

```cmd
if not exist backend\.env copy backend\.env.example backend\.env
```

Fill in the Django secret key, PostgreSQL settings, broker URL, and a token for the GitHub MCP service. To enable AI findings and recommendations, also supply your Gemini API key and model name with the `gemini/` prefix. Keep `backend/.env` on your machine.

Open three CMD windows, each starting at the project root.

### 1. Start the Django API

```cmd
uv sync --locked
uv run --locked python -X utf8 backend\manage.py migrate
uv run --locked python -X utf8 backend\manage.py runserver
```

### 2. Start the background worker

```cmd
cd backend
uv run --locked python -X utf8 -m celery -A config worker --pool=solo --loglevel=INFO
```

### 3. Start the Next.js frontend

```cmd
cd frontend
npm ci
npm run dev
```

Open [RepoPulse](http://127.0.0.1:3000/). Choose **Analyze a repository** for a guest run, or create an account to save your results. Choose **Quick** for a smaller evidence sample or **Standard** for a larger sample and AI specialist findings when Gemini is configured.

## Architecture

```mermaid
flowchart LR
    Browser["Browser"] --> Next["Next.js frontend"]
    Next --> Django["Django API"]
    Django --> Redis["Redis queue"]
    Redis --> Celery["Celery worker"]
    Celery --> Analysis["Analysis and reports"]
    Django -->|"Guest runs"| Analysis
    Analysis <-->|"Read public evidence"| GitHub["GitHub MCP"]
    Analysis <-->|"AI findings and recommendations"| AI["CrewAI + Gemini"]
    Analysis -->|"Signed-in runs"| DB[("PostgreSQL")]
    Django -->|"Read saved reports"| DB
```

- **Next.js** serves the website and sends API requests to Django, which handles accounts and access to saved runs.
- **Redis and Celery** queue and run signed-in analyses in the background while the website shows progress.
- **GitHub MCP** provides a sample of public repository activity. RepoPulse scores it using fixed rules. CrewAI and Gemini can add findings and recommendations.
- **PostgreSQL** stores signed-in runs, evidence, and reports. Guest results stream directly to the open page and disappear when it’s refreshed or closed.

## Run the tests

From the project root, run the Django test suite:

```cmd
uv run --locked python -X utf8 backend\manage.py test config.test_workspace analyses repositories --settings=config.day8_test_settings
```

To check the frontend build, run `npm run build` from `frontend`.
