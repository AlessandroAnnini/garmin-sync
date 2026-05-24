# 🏃 Garmin Sync

Sync health and activity data from **Garmin Connect** into a local SQLite database. Generates daily reports and exposes an **MCP server** for conversational queries via AI agents.

Built to work with [Hermes Agent](https://github.com/NousResearch/hermes-agent), but works perfectly standalone.

## Features

- **Daily sync** — steps, sleep, HRV, stress, Body Battery, heart rate, training readiness, activities, weight
- **Activity enrichment** — SUP sessions include paddle metrics (strokes, cadence, respiration, training effect, external HR sensor)
- **SQLite storage** — local persistence with cache-aware re-sync
- **Telegram-friendly reports** — emoji, markdown, bilingual labels
- **MCP server** — 14 query tools for interactive analysis (trends, comparisons, weekly summaries)
- **Backfill** — bulk-download historical data by date range, year, or months
- **Cron-ready** — designed for daily scheduled execution

## Quick Start

### 1. Clone & install

```bash
git clone https://github.com/AlessandroAnnini/garmin-sync.git
cd garmin-sync
uv sync                    # install core dependencies
uv sync --extra mcp        # include MCP server support
```

### 2. Configure

```bash
cp .env.example .env
# Edit .env with your Garmin Connect credentials
```

### 3. First-time login (MFA required)

```bash
uv run garmin-sync setup <MFA_CODE>
```

A code will be sent to your email or Garmin Connect app. Tokens are cached locally — subsequent runs don't need MFA.

### 4. Sync

```bash
uv run garmin-sync                      # sync yesterday (default)
uv run garmin-sync 2025-07-20           # specific date
uv run garmin-sync --force              # re-sync, ignoring cache
uv run garmin-sync --today              # today (data may be incomplete)
```

### 5. Backfill historical data

```bash
uv run garmin-sync backfill 2025-01-01           # from date to yesterday
uv run garmin-sync backfill 2025-01-01 2025-06-30  # specific range
uv run garmin-sync backfill --year 2025          # entire year
uv run garmin-sync backfill --months 6           # last 6 months
```

## MCP Server

The MCP server exposes Garmin data as tools that AI agents can call conversationally. It reads from the same SQLite DB populated by the sync.

### Run standalone

```bash
uv run garmin-mcp
```

### Configure with Hermes Agent

Add to `~/.hermes/config.yaml`:

```yaml
mcp_servers:
  garmin:
    command: /path/to/garmin-sync/.venv/bin/garmin-mcp
```

### Available Tools (14)

| Tool | Description |
|------|-------------|
| `get_daily_stats` | Full health data for a specific date |
| `get_sleep` | Sleep duration, score, phases |
| `get_hrv` | HRV ms, status, feedback |
| `get_activities` | Activities list (SUP includes paddle metrics) |
| `get_body_battery` | Highest/lowest/charged/drained |
| `get_sleep_trend` | Sleep trend over N days with averages |
| `get_hrv_trend` | HRV trend with min/max/avg |
| `get_stress_trend` | Stress levels trend |
| `get_steps_trend` | Steps + goal completion trend |
| `get_body_battery_trend` | Body Battery trend |
| `get_activity_history` | Filter activities by type over N days |
| `get_weekly_summary` | Comprehensive weekly aggregate |
| `compare_days` | Side-by-side comparison of two days |
| `get_data_range` | Available date range in the DB |

### Example queries

With an AI agent connected, ask naturally:

- *"How did I sleep last week?"*
- *"Compare my last 5 SUP sessions"*
- *"Show me the HRV trend for the last month"*
- *"What's my average steps this week?"*

## Architecture

```
┌─────────────────────────────────────────────┐
│                Garmin Connect API            │
└──────────────────┬──────────────────────────┘
                   │
    garmin-sync    │  (cron / manual)
                   ▼
┌─────────────────────────────────────────────┐
│              SQLite Database                 │
│              (data/garmin.db)                │
└──────┬──────────────────────┬───────────────┘
       │                      │
       ▼                      ▼
   report.py             mcp_server.py
   (Telegram report)     (14 query tools)
```

Two access modes, one data source.

## Project Structure

```
garmin-sync/
├── pyproject.toml              # Package definition & dependencies
├── .env.example                # Environment variables template
├── README.md
├── hermes/
│   └── skill/
│       └── SKILL.md            # Hermes Agent skill
└── src/
    └── garmin_sync/
        ├── __init__.py
        ├── cli.py              # CLI entry point (garmin-sync command)
        ├── client.py           # Garmin API wrapper with token persistence
        ├── config.py           # Configuration from .env / environment
        ├── mcp_server.py       # MCP server (garmin-mcp command)
        ├── report.py           # Telegram-friendly report generator
        └── storage.py          # SQLite read/write
```

## Configuration

All configuration via environment variables (`.env` file):

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `GARMIN_EMAIL` | ✅ | — | Garmin Connect email |
| `GARMIN_PASSWORD` | ✅ | — | Garmin Connect password |
| `GARMIN_TOKEN_DIR` | — | `~/.hermes/garmin_tokens/` | OAuth token cache directory |
| `GARMIN_DB_PATH` | — | `./data/garmin.db` | SQLite database path |

## Data Schema

Each daily sync stores a JSON blob with:

- **Body Battery** — charged, drained, highest, lowest
- **Heart Rate** — resting, min, max
- **Stress** — average, max (0–100)
- **Steps** — count, goal, calories, floors, intensity minutes
- **Sleep** — duration, score, deep/light/REM/awake phases
- **HRV** — last night ms, status (BALANCED/LOW/UNBALANCED), feedback
- **Activities** — per-workout: type, duration, distance, HR, speed, elevation
- **Weight** — if Garmin Index scale connected
- **Training Readiness** — score + level

### SUP-specific fields

SUP activities are automatically enriched with full detail data:

- Stroke count, average/max cadence, distance per stroke
- Respiration rate (avg/min/max) — from Polar Verity Sense if worn
- Training effect label, body battery delta
- Water consumption estimate
- External HR sensor info (type, battery level)

## Sample Report

```
📊 Garmin — 2025-07-20

🔋 Body Battery: 72 → 45
✅ HRV: 41ms (balanced)
😴 Sonno: 7h 20min — score 78
   Deep: 1h 12min | REM: 1h 45min
💓 FC riposo: 52 bpm
😌 Stress medio: 22/100
🎯 Training readiness: 74/100 (good)
👟 Passi: 8,420/10,000 (84%)
🔥 Calorie attive: 412 kcal (totali: 2100)

🏅 Attività (1):
   🏄 Falconara SUP: 32min · 3.1km · ❤️ 142bpm
   🚣 Colpi: 1369 · 42 str/min (max 56) · 2.33m/stroke
   🌬️ Respirazione: 34 rpm (24–38)
   📈 TE: TEMPO · BB: -11
   💧 Acqua stimata: 392ml
   📡 Sensore HR: ANTPLUS 🔋45%
```

## Pitfalls

- **`auth_domain` removed** — don't pass `auth_domain="GARMIN"` to the Garmin constructor (0.3.x)
- **IP rate-limiting (429)** — wait 5–10 min after failed login attempts
- **MFA codes expire in ~30 seconds** — run setup immediately with the code
- **`client.garth` may not exist** — the code uses safe attribute probing
- **`garth` standalone is deprecated** — don't install separately, `garminconnect` bundles it
- **Data availability** — fetch yesterday for complete data; today's data may be partial

## Hermes Agent Integration

Copy the included skill for automated deployment:

```bash
cp -r hermes/skill/ ~/.hermes/skills/health/garmin-connect/
```

## License

MIT
