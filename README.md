# Bank Tech Discovery Agent

An AI-assisted research workflow that analyzes public signals about a bank’s technology landscape and generates exploratory architecture proposals for distributed ledger and event-driven modernization.

Built with Anthropic Claude, FastAPI, and Server-Sent Events for live streaming progress.

![architecture](https://img.shields.io/badge/stack-FastAPI%20%2B%20Claude-0F6E56) ![python](https://img.shields.io/badge/python-3.10%2B-blue)

## What it does

Given a bank name, the agent runs four sequential AI steps and streams progress live:

1. **Research** — profiles the bank's known core banking system, payment rails, middleware, cloud, mainframe footprint, and rewards platforms based on public information.
2. **Stack mapping** — visualizes the technology layers in a clean grid.
3. **Gap analysis** — identifies 3–5 specific architectural pain points where a distributed ledger + EDA would add value, with severity and impact estimates.
4. **Matera proposal** — generates a fit score (0–100), entry-point recommendation, suggested implementation partner, layered architecture proposal, quick wins, integration risks, and exec talking points.

Each analysis auto-saves an HTML report to `reports/` for use as a leave-behind after meetings.

## Setup

### Prerequisites

- Python 3.10 or newer
- An [Anthropic API key](https://console.anthropic.com/settings/keys)

### Install

```bash
git clone https://github.com/<your-username>/bank-tech-agent.git
cd bank-tech-agent

python -m venv .venv
source .venv/bin/activate         # macOS / Linux
# .venv\Scripts\activate          # Windows

pip install -r requirements.txt
```

### Configure

```bash
cp .env.example .env
# Open .env and paste your ANTHROPIC_API_KEY
```

### Run

```bash
uvicorn main:app --reload --port 8000
```

Then open <http://localhost:8000> in your browser.

## How to use

1. Enter a bank name (e.g. `TD Bank`, `CIBC`, `Wells Fargo`, `Itaú`).
2. Click **Analyze** or hit Enter.
3. Watch the four steps stream in live.
4. When complete, click **Open full report** to view the standalone HTML brief, or **Print / Save as PDF** to share.

## Project structure

```
bank-tech-agent/
├── main.py               # FastAPI app + 4-step agent + HTML report generator
├── static/
│   └── index.html        # Web UI with live SSE progress
├── reports/              # Auto-saved analysis reports (HTML)
├── requirements.txt
├── .env.example
├── .gitignore
└── README.md
```

## Configuration

Environment variables (in `.env`):

| Variable | Default | Description |
|---|---|---|
| `ANTHROPIC_API_KEY` | required | Your Claude API key |
| `CLAUDE_MODEL` | `claude-sonnet-4-5` | Model to use; can swap to `claude-opus-4-5` for deeper analysis |

## Customizing the prompts

The three system prompts live in `main.py`:

- `RESEARCH_PROMPT` — controls the bank profiling output schema
- `GAP_PROMPT` — controls how gaps are identified
- `PROPOSAL_PROMPT` — encodes Matera's product context (90M accounts, 7B Pix/year, $2K Azure 12K TPS, ANSI QR code, Kyndryl partnership, etc.)

Edit these to refine the agent's voice, add new dimensions to track, or tune for a different vendor's architecture.

## Pushing to GitHub

```bash
git init
git add .
git commit -m "Initial commit: Bank Tech Discovery Agent"
git branch -M main
git remote add origin https://github.com/<your-username>/bank-tech-agent.git
git push -u origin main
```

## Notes

- Reports are based on public information and Claude's knowledge; **always verify stack claims directly with the bank** before pitching.
- The agent does not make live web calls — it relies on Claude's training data. If you want web search, add the `web_search_20250305` tool to the API calls in `main.py`.
- All reports stay local in `reports/` — nothing is sent anywhere except Anthropic's API.

## License

MIT
