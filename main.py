"""
Bank Tech Stack Discovery Agent
================================
A FastAPI application that researches a bank's technology stack and
proposes a Matera distributed ledger + event-driven architecture fit.

Run locally:
    uvicorn main:app --reload --port 8000

Then open http://localhost:8000 in your browser.
"""

from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any, AsyncGenerator

from anthropic import AsyncAnthropic
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from rich.console import Console
from rich.panel import Panel

load_dotenv()

console = Console()

API_KEY = os.environ.get("ANTHROPIC_API_KEY")
if not API_KEY:
    console.print("[bold red]ERROR:[/bold red] ANTHROPIC_API_KEY not set in environment.")
    console.print("Copy .env.example to .env and add your key.")

MODEL = os.environ.get("CLAUDE_MODEL", "claude-sonnet-4-5")

client = AsyncAnthropic(api_key=API_KEY) if API_KEY else None

REPORTS_DIR = Path(__file__).parent / "reports"
REPORTS_DIR.mkdir(exist_ok=True)

app = FastAPI(title="Bank Tech Discovery Agent")
app.mount("/static", StaticFiles(directory="static"), name="static")


# ---------------------------------------------------------------------------
# Prompts
# ---------------------------------------------------------------------------

RESEARCH_PROMPT = """You are a fintech intelligence analyst with deep knowledge of banking technology stacks worldwide. Research the technology stack of the bank provided based on public information, press releases, vendor case studies, and industry reports.

Return ONLY valid JSON, no markdown, no backticks, no explanation. Use this exact structure:
{
  "bank_name": "full official name",
  "hq": "city, country",
  "tier": "Tier 1 / Tier 2 / Regional / Community",
  "assets_usd": "approximate AUM/assets in USD",
  "core_banking": ["system names e.g. FIS Profile, Fiserv DNA, Temenos, in-house mainframe"],
  "payment_rails": ["e.g. ACH, FedNow, SWIFT, Wire, Interac, Pix, RTP, Zelle"],
  "middleware_integration": ["ESBs, iPaaS platforms"],
  "data_streaming": ["Kafka, Confluent, Kinesis, Redpanda or 'none publicly known'"],
  "cloud": ["AWS, Azure, GCP or 'on-premise'"],
  "mainframe": true or false,
  "rewards_loyalty": ["platform names or 'none publicly known'"],
  "known_modernization": "brief description of any known tech modernization initiatives in last 3 years",
  "legacy_pain_points": ["3-5 likely pain points based on stack and tier"]
}

Be honest about uncertainty. If you genuinely don't know a field, say "unknown" or "not publicly disclosed". Do not fabricate vendor names."""

GAP_PROMPT = """You are a senior banking modernization consultant. Given this bank's tech stack, identify 3-5 specific architectural gaps where a distributed ledger + event-driven architecture (EDA) would add measurable value.

Focus on real pain: ledger fragmentation, batch processing windows, mainframe MIPS costs, real-time payment limits, multi-asset balance management, regulatory reporting latency.

Return ONLY valid JSON array, no markdown, no backticks:
[
  {
    "gap": "short gap name (4-6 words)",
    "description": "1-2 sentence description of the concrete problem",
    "severity": "High" | "Medium" | "Low",
    "estimated_impact": "brief estimate of business impact e.g. cost, time, risk"
  }
]"""

PROPOSAL_PROMPT = """You are an enterprise architect at Matera, a Brazilian fintech. Matera operates:
- A distributed multi-asset, multi-currency, multi-decimal off-chain ledger
- Event-driven by design, every transaction is a Kafka event
- No batch processing, no end-of-day cycles
- Bi-directional shadow-ledger replication with legacy systems for zero-rupture migration
- Three parallel DB instances (Oracle / MySQL / Postgres) for resilience
- Powers ~90M Brazilian bank accounts and ~7B Pix transactions/year
- Tested at 145M accounts, 12K+ TPS on a $2K/month Azure environment
- ANSI-standard payment QR code certified (FedNow ecosystem)
- Distribution model: license-only, parceiros like Kyndryl handle implementation

Given this bank's stack and identified gaps, generate a targeted architecture proposal. Return ONLY valid JSON, no markdown:
{
  "fit_score": <0-100 integer>,
  "fit_rationale": "2-3 sentences why Matera is a strong/moderate/weak fit for THIS specific bank",
  "entry_point": "Which Matera capability to lead with for this bank specifically",
  "layers": [
    {
      "layer": "layer name e.g. 'Ledger Modernization', 'Real-time Rewards', 'Mainframe Offload'",
      "proposal": "1-2 sentence proposal specific to this bank, referencing their actual stack",
      "replaces": "what it replaces or complements in their current architecture"
    }
  ],
  "quick_wins": ["3 immediate value propositions in their first 6 months"],
  "risks": ["2 integration risks to acknowledge upfront"],
  "talking_points": ["3 exec-level talking points tailored to this bank's strategy and pain"],
  "suggested_partner": "best implementation partner given the bank's geography and existing relationships (Kyndryl, CGI, Accenture, Deloitte, etc)"
}"""


# ---------------------------------------------------------------------------
# Pydantic models
# ---------------------------------------------------------------------------

class AnalyzeRequest(BaseModel):
    bank_name: str
    save_report: bool = True


# ---------------------------------------------------------------------------
# Core agent steps
# ---------------------------------------------------------------------------

async def call_claude(system: str, user_msg: str, max_tokens: int = 1500) -> str:
    if not client:
        raise HTTPException(500, "ANTHROPIC_API_KEY not configured")
    resp = await client.messages.create(
        model=MODEL,
        max_tokens=max_tokens,
        system=system,
        messages=[{"role": "user", "content": user_msg}],
    )
    # Concatenate all text blocks
    return "".join(b.text for b in resp.content if b.type == "text")


def safe_json(raw: str, fallback: Any) -> Any:
    """Strip markdown fences and parse JSON, returning fallback on error."""
    cleaned = raw.replace("```json", "").replace("```", "").strip()
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError as e:
        # Try to extract first JSON object/array
        for opener, closer in [("{", "}"), ("[", "]")]:
            start = cleaned.find(opener)
            end = cleaned.rfind(closer)
            if start != -1 and end != -1:
                try:
                    return json.loads(cleaned[start : end + 1])
                except json.JSONDecodeError:
                    continue
        console.print(f"[red]JSON parse failed:[/red] {e}")
        console.print(f"[dim]Raw output (first 500 chars):[/dim] {cleaned[:500]}")
        return fallback


async def research_bank(bank_name: str) -> dict:
    console.print(f"[cyan]›[/cyan] Researching [bold]{bank_name}[/bold] technology landscape...")
    raw = await call_claude(RESEARCH_PROMPT, f"Bank: {bank_name}")
    return safe_json(raw, {"bank_name": bank_name, "error": "Could not parse research"})


async def analyze_gaps(stack: dict) -> list[dict]:
    console.print("[cyan]›[/cyan] Running gap analysis against Matera capabilities...")
    raw = await call_claude(GAP_PROMPT, json.dumps(stack))
    return safe_json(raw, [])


async def generate_proposal(stack: dict, gaps: list[dict]) -> dict:
    console.print("[cyan]›[/cyan] Generating Matera architecture proposal...")
    raw = await call_claude(PROPOSAL_PROMPT, json.dumps({"stack": stack, "gaps": gaps}),max_tokens=3000)
    return safe_json(raw, {})


# ---------------------------------------------------------------------------
# Streaming endpoint (Server-Sent Events) for live progress
# ---------------------------------------------------------------------------

async def analyze_stream(bank_name: str) -> AsyncGenerator[str, None]:
    """Stream analysis steps as Server-Sent Events for the web UI."""

    def sse(event: str, data: dict) -> str:
        return f"event: {event}\ndata: {json.dumps(data)}\n\n"

    try:
        yield sse("step", {"step": 1, "message": f"Researching {bank_name}..."})
        stack = await research_bank(bank_name)
        yield sse("stack", stack)

        yield sse("step", {"step": 2, "message": "Mapping technology layers..."})
        # Stack mapping is just visualizing the research; same data
        yield sse("step", {"step": 3, "message": "Running gap analysis..."})
        gaps = await analyze_gaps(stack)
        yield sse("gaps", {"gaps": gaps})

        yield sse("step", {"step": 4, "message": "Generating Matera proposal..."})
        proposal = await generate_proposal(stack, gaps)
        yield sse("proposal", proposal)

        # Save HTML report
        report_path = save_html_report(bank_name, stack, gaps, proposal)
        yield sse("done", {"report_path": str(report_path.name)})

        console.print(
            Panel.fit(
                f"[green]✓[/green] Analysis complete for [bold]{stack.get('bank_name', bank_name)}[/bold]\n"
                f"Fit score: [bold]{proposal.get('fit_score', 'n/a')}/100[/bold]\n"
                f"Report saved: reports/{report_path.name}",
                border_style="green",
            )
        )
    except Exception as e:  # noqa: BLE001
        console.print(f"[red]Error:[/red] {e}")
        yield sse("error", {"message": str(e)})


# ---------------------------------------------------------------------------
# HTML report generation (the leave-behind artifact)
# ---------------------------------------------------------------------------

def save_html_report(bank: str, stack: dict, gaps: list, prop: dict) -> Path:
    timestamp = datetime.now().strftime("%Y%m%d_%H%M")
    safe_name = "".join(c if c.isalnum() else "_" for c in bank).strip("_")
    path = REPORTS_DIR / f"{safe_name}_{timestamp}.html"

    def join_list(items, sep=", ", default="Unknown"):
        if not items:
            return default
        if isinstance(items, list):
            return sep.join(str(i) for i in items) or default
        return str(items)

    sev_color = {"High": "#A32D2D", "Medium": "#854F0B", "Low": "#5F5E5A"}

    gaps_html = "".join(
        f"""<div class="gap"><div class="gap-head"><span class="gap-name">{g.get('gap','')}</span>
        <span class="sev" style="background:{sev_color.get(g.get('severity','Low'),'#5F5E5A')}">{g.get('severity','')}</span></div>
        <p>{g.get('description','')}</p>
        <p class="impact">Impact: {g.get('estimated_impact','')}</p></div>"""
        for g in gaps
    )

    layers_html = "".join(
        f"""<div class="layer"><h4>{l.get('layer','')}</h4>
        <p>{l.get('proposal','')}</p>
        <p class="replaces">Replaces / complements: {l.get('replaces','')}</p></div>"""
        for l in prop.get("layers", [])
    )

    quick_wins = "".join(f"<li>{w}</li>" for w in prop.get("quick_wins", []))
    risks = "".join(f"<li>{r}</li>" for r in prop.get("risks", []))
    talking_points = "".join(f"<li>{t}</li>" for t in prop.get("talking_points", []))

    fit_score = prop.get("fit_score", 0)

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>Matera architecture brief — {stack.get('bank_name', bank)}</title>
<style>
:root {{
  --ink: #1a1a1a; --muted: #666; --line: #e5e5e0; --bg: #fafaf7;
  --accent: #0F6E56; --accent-bg: #E1F5EE;
}}
* {{ box-sizing: border-box; margin: 0; padding: 0; }}
body {{ font-family: 'Iowan Old Style', Georgia, serif; color: var(--ink); background: var(--bg); line-height: 1.6; }}
.wrap {{ max-width: 820px; margin: 0 auto; padding: 60px 40px; }}
header {{ border-bottom: 2px solid var(--ink); padding-bottom: 24px; margin-bottom: 40px; }}
.eyebrow {{ font-family: 'Helvetica Neue', sans-serif; font-size: 11px; letter-spacing: 2px; text-transform: uppercase; color: var(--muted); margin-bottom: 8px; }}
h1 {{ font-size: 36px; font-weight: 500; line-height: 1.15; margin-bottom: 8px; }}
h2 {{ font-family: 'Helvetica Neue', sans-serif; font-size: 13px; letter-spacing: 1.5px; text-transform: uppercase; color: var(--muted); margin: 40px 0 16px; }}
h3 {{ font-size: 18px; font-weight: 500; margin-bottom: 8px; }}
h4 {{ font-family: 'Helvetica Neue', sans-serif; font-size: 14px; font-weight: 500; margin-bottom: 4px; color: var(--accent); }}
.meta {{ font-size: 13px; color: var(--muted); }}
.grid {{ display: grid; grid-template-columns: repeat(2, 1fr); gap: 12px; margin: 16px 0; }}
.cell {{ background: white; border: 1px solid var(--line); padding: 12px 14px; border-radius: 4px; }}
.cell-label {{ font-family: 'Helvetica Neue', sans-serif; font-size: 10px; letter-spacing: 1px; text-transform: uppercase; color: var(--muted); margin-bottom: 4px; }}
.cell-val {{ font-size: 14px; }}
.score-box {{ background: var(--accent-bg); border-left: 4px solid var(--accent); padding: 20px 24px; margin: 24px 0; border-radius: 0 4px 4px 0; }}
.score-num {{ font-size: 48px; font-weight: 500; color: var(--accent); line-height: 1; }}
.score-label {{ font-family: 'Helvetica Neue', sans-serif; font-size: 11px; letter-spacing: 1.5px; text-transform: uppercase; color: var(--muted); margin-bottom: 4px; }}
.entry {{ margin-top: 12px; font-size: 14px; }}
.gap {{ background: white; border: 1px solid var(--line); padding: 14px 16px; margin-bottom: 10px; border-radius: 4px; }}
.gap-head {{ display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px; }}
.gap-name {{ font-weight: 500; font-size: 15px; }}
.sev {{ font-family: 'Helvetica Neue', sans-serif; font-size: 10px; letter-spacing: 1px; text-transform: uppercase; color: white; padding: 2px 8px; border-radius: 3px; }}
.gap p {{ font-size: 14px; color: var(--ink); }}
.impact {{ font-style: italic; color: var(--muted); margin-top: 4px; font-size: 13px !important; }}
.layer {{ background: white; border: 1px solid var(--line); padding: 14px 16px; margin-bottom: 10px; border-radius: 4px; }}
.layer p {{ font-size: 14px; }}
.replaces {{ font-size: 12px; color: var(--muted); margin-top: 4px; font-style: italic; }}
ul {{ list-style: none; padding: 0; }}
ul li {{ padding: 8px 0 8px 24px; border-bottom: 1px solid var(--line); position: relative; font-size: 14px; }}
ul li:last-child {{ border-bottom: none; }}
ul li:before {{ content: "→"; position: absolute; left: 0; color: var(--accent); font-weight: 500; }}
footer {{ margin-top: 60px; padding-top: 24px; border-top: 1px solid var(--line); font-size: 12px; color: var(--muted); font-family: 'Helvetica Neue', sans-serif; }}
.print-tip {{ background: #fffbe6; border: 1px solid #ead08e; padding: 8px 12px; font-size: 12px; margin-bottom: 24px; border-radius: 4px; font-family: 'Helvetica Neue', sans-serif; }}
@media print {{ .print-tip {{ display: none; }} body {{ background: white; }} }}
</style>
</head>
<body>
<div class="wrap">
  <div class="print-tip">Tip: print to PDF (Cmd+P) for a polished leave-behind artifact.</div>
  <header>
    <div class="eyebrow">Matera architecture brief</div>
    <h1>{stack.get('bank_name', bank)}</h1>
    <p class="meta">{stack.get('hq', '')} · {stack.get('tier', '')} · Generated {datetime.now().strftime('%B %d, %Y')}</p>
  </header>

  <div class="score-box">
    <div class="score-label">Matera fit score</div>
    <div class="score-num">{fit_score}<span style="font-size:24px;color:var(--muted)">/100</span></div>
    <p style="margin-top:12px;font-size:14px">{prop.get('fit_rationale','')}</p>
    <p class="entry"><strong>Recommended entry point:</strong> {prop.get('entry_point','')}</p>
    <p class="entry"><strong>Suggested partner:</strong> {prop.get('suggested_partner','')}</p>
  </div>

  <h2>Technology stack</h2>
  <div class="grid">
    <div class="cell"><div class="cell-label">Core banking</div><div class="cell-val">{join_list(stack.get('core_banking'))}</div></div>
    <div class="cell"><div class="cell-label">Payment rails</div><div class="cell-val">{join_list(stack.get('payment_rails'))}</div></div>
    <div class="cell"><div class="cell-label">Middleware</div><div class="cell-val">{join_list(stack.get('middleware_integration'))}</div></div>
    <div class="cell"><div class="cell-label">Data streaming</div><div class="cell-val">{join_list(stack.get('data_streaming'))}</div></div>
    <div class="cell"><div class="cell-label">Cloud</div><div class="cell-val">{join_list(stack.get('cloud'))}</div></div>
    <div class="cell"><div class="cell-label">Mainframe</div><div class="cell-val">{'Yes' if stack.get('mainframe') else 'Not confirmed'}</div></div>
    <div class="cell"><div class="cell-label">Rewards / loyalty</div><div class="cell-val">{join_list(stack.get('rewards_loyalty'))}</div></div>
    <div class="cell"><div class="cell-label">Assets</div><div class="cell-val">{stack.get('assets_usd', 'Unknown')}</div></div>
  </div>

  <h2>Known modernization context</h2>
  <p style="font-size:14px">{stack.get('known_modernization', 'No public information found.')}</p>

  <h2>Architectural gaps</h2>
  {gaps_html or '<p style="font-size:14px;color:var(--muted)">No gaps identified.</p>'}

  <h2>Proposed architecture layers</h2>
  {layers_html or '<p style="font-size:14px;color:var(--muted)">No layers proposed.</p>'}

  <h2>Quick wins (first 6 months)</h2>
  <ul>{quick_wins}</ul>

  <h2>Integration risks to acknowledge</h2>
  <ul>{risks}</ul>

  <h2>Executive talking points</h2>
  <ul>{talking_points}</ul>

  <footer>
    Generated by the Bank Tech Discovery Agent · Matera distributed ledger context · This is a draft research artifact based on public information; verify all stack claims with the bank directly before pitching.
  </footer>
</div>
</body>
</html>"""

    path.write_text(html, encoding="utf-8")
    return path


# ---------------------------------------------------------------------------
# HTTP routes
# ---------------------------------------------------------------------------

@app.get("/", response_class=HTMLResponse)
async def index() -> HTMLResponse:
    return HTMLResponse(Path("static/index.html").read_text(encoding="utf-8"))


@app.get("/analyze")
async def analyze(bank: str) -> StreamingResponse:
    if not bank.strip():
        raise HTTPException(400, "bank query parameter required")
    return StreamingResponse(
        analyze_stream(bank.strip()),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.get("/reports/{filename}")
async def get_report(filename: str) -> HTMLResponse:
    path = REPORTS_DIR / filename
    if not path.exists() or not path.is_file():
        raise HTTPException(404, "Report not found")
    return HTMLResponse(path.read_text(encoding="utf-8"))


@app.get("/reports")
async def list_reports() -> dict:
    files = sorted(
        [p.name for p in REPORTS_DIR.glob("*.html")],
        key=lambda n: (REPORTS_DIR / n).stat().st_mtime,
        reverse=True,
    )
    return {"reports": files}


if __name__ == "__main__":
    import uvicorn

    console.print(
        Panel.fit(
            "[bold]Bank Tech Discovery Agent[/bold]\n"
            "Open http://localhost:8000 in your browser",
            border_style="cyan",
        )
    )
    uvicorn.run(app, host="0.0.0.0", port=8000)
