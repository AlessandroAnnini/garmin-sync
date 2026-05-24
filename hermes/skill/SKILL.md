---
name: garmin-connect
description: "Fetch health and activity data from Garmin Connect via garminconnect Python library. Daily sync, SQLite storage, Telegram reports."
version: 1.3.0
author: agent
tags: [Garmin, health, fitness, activity, sleep, HRV, Body Battery, SUP, cron]
related_skills: []
---

# Garmin Connect Integration

Sync health and activity data from Garmin Connect using the `garminconnect` Python library. The working implementation lives at `/projects/garmin-sync/`.

## Credentials

In `~/.hermes/.env`:
```
GARMIN_EMAIL=<garmin connect email>
GARMIN_PASSWORD=<garmin connect password>
```

Tokens are saved to `~/.hermes/garmin_tokens/` after first login. Subsequent runs reuse the token — no re-login needed.

## Library

```bash
uv pip install --python ~/.hermes/hermes-agent/venv/bin/python garminconnect
```

Library: `garminconnect` (wraps `garth` for OAuth). Version in use: 0.3.2+

## First-Time Login (MFA)

Garmin Connect requires MFA on first login. The library supports it via a `prompt_mfa` callback:

```python
from garminconnect import Garmin

def prompt_mfa():
    return "123456"  # pass the 6-digit code as argument

client = Garmin(email=email, password=password, prompt_mfa=prompt_mfa)
client.login()
client.garth.dump(TOKEN_DIR)  # save token for reuse
```

**Script to run interactively with MFA code as CLI arg:**
```bash
~/.hermes/hermes-agent/venv/bin/python /projects/garmin-sync/setup_login.py <MFA_CODE>
```

The MFA code is sent to the user's email or Garmin Connect app.

## ⚠️ Pitfalls

### `auth_domain` argument removed in recent versions
`Garmin(email, password, auth_domain="GARMIN")` raises `TypeError: unexpected keyword argument 'auth_domain'` on garminconnect 0.3.x. Use:
```python
client = Garmin(email=email, password=password)
```

### Garmin IP rate-limiting (429)
Multiple rapid login attempts from the same IP trigger HTTP 429 from Garmin's mobile login endpoint. Messages: `Mobile login returned 429 — IP rate limited`. Wait 5-10 minutes before retrying. This affects the first login only — token reuse is never rate-limited.

### MFA cannot be done non-interactively without the code
If `prompt_mfa` raises `EOFError` (stdin is a pipe, not a TTY), the login fails. Solution: pass the MFA code as a CLI argument to the setup script, not via stdin. Never try to do first-time MFA login from within `execute_code` or a background terminal — it will always fail with EOFError.

### MFA codes expire in ~30 seconds
Garmin MFA codes are TOTP-style — they expire very quickly. The correct flow:
1. Run the login script immediately when the user says "vai"
2. User sends the code as soon as it arrives
3. Pass the code as a CLI argument: `setup_login.py <MFA_CODE>`
Do NOT use a background PTY process to wait for the code — the process exits before the user can respond via Telegram. Do NOT accumulate failed attempts before trying the code — each failed attempt triggers rate limiting.

### `client.garth` attribute may not exist on garminconnect 0.3.x
`client.garth.dump(TOKEN_DIR)` raises `AttributeError: 'Garmin' object has no attribute 'garth'`. Safe token save pattern:
```python
for attr in ("garth", "_garth", "client"):
    obj = getattr(client, attr, None)
    if obj and hasattr(obj, "dump"):
        obj.dump(TOKEN_DIR)
        break
```

### `garth` standalone package is deprecated
`garth` (standalone pip package) is deprecated as of 2025 — see https://github.com/matin/garth/discussions/222. Do NOT install it separately. `garminconnect` 0.3.x bundles its own internal garth equivalent. Use `garminconnect` only.

### Token persistence
After saving tokens, subsequent logins use:
```python
client.login(TOKEN_DIR)  # pass dir, not file
```
If the token is expired, falls back to full login. Token files are in `~/.hermes/garmin_tokens/`.

### Data availability timing
Garmin finalises daily data (sleep, HRV, Body Battery) overnight. Fetch **yesterday's data** for complete results. Fetching today's data mid-day may return partial or None values. The daily cron runs at 08:00 and fetches yesterday's date.

## Data Available

```python
client.get_stats(date_str)           # steps, calories, HR, stress, Body Battery
client.get_sleep_data(date_str)      # sleep duration, score, phases, HRV
client.get_hrv_data(date_str)        # HRV last night, status, feedback phrase
client.get_activities_by_date(s, e)  # activities list with type, distance, HR, pace
client.get_activity(activity_id)     # full detail for one activity (summaryDTO + metadataDTO)
client.get_weigh_ins(s, e)           # weight if Garmin Index scale connected
client.get_training_readiness(date)  # training readiness score + level
client.get_full_name()               # display name (use to verify login)
```

### Activity Detail (`get_activity`)

Returns a richer payload than the list endpoint. Key sub-objects:

- **`summaryDTO`** — all numeric metrics: HR (avg/max/min), speed, distance, calories, stroke data, respiration, training effect, body battery delta, intensity minutes, recovery HR
- **`metadataDTO`** — device info, sensor list, lap count, file format, upload timestamp
- **`activityTypeDTO`** — `typeKey` (e.g. `stand_up_paddleboarding_v2`), `typeId`
- **`locationName`** — city name string

### SUP Activity Type Key

The correct type key for modern stand-up paddleboarding activities is **`stand_up_paddleboarding_v2`**, not `stand_up_paddleboarding`. Both exist — always check for both:

```python
SUP_TYPES = {"stand_up_paddleboarding", "stand_up_paddleboarding_v2"}
```

### Polar Verity Sense / External HR Sensor

External ANT+ sensors (e.g. Polar Verity Sense armband) appear in `metadataDTO.sensors` as:

```json
{
  "sourceType": "ANTPLUS",
  "antplusDeviceType": "HEART_RATE",
  "softwareVersion": 1.1,
  "batteryStatus": "OK",
  "batteryLevel": 45
}
```

The sensor data is NOT in a separate namespace — HR values (avg/max/min) in `summaryDTO` are just more accurate when the Polar is worn. The `sensors` list confirms which device provided them. `sensors` can be `null` when no external sensor was used.

### SUP-Specific Fields in `summaryDTO`

These are present for SUP but not for most other activity types:

```
totalNumberOfStrokes       — total paddle strokes
averageStrokeDistance      — meters per stroke
averageStrokeCadence       — strokes per minute
maxStrokeCadence
waterEstimated             — estimated water consumption (ml)
avgRespirationRate         — from optical sensor (Polar Verity Sense if worn)
minRespirationRate
maxRespirationRate
trainingEffectLabel        — e.g. "TEMPO", "VO2MAX"
aerobicTrainingEffectMessage
anaerobicTrainingEffectMessage
recoveryHeartRate          — bpm post-activity
differenceBodyBattery      — body battery delta (negative = drained)
```

### DB Date Range

The local SQLite DB (`/projects/garmin-sync/data/garmin.db`) only stores dates from the first sync onwards (currently Nov 2025). For older dates (e.g. July 2025) you must fetch live from the API — the data is available, just not cached locally.

### Activity-type enrichment pattern (implemented for SUP)

For certain activity types, the list endpoint (`get_activities_by_date`) returns only basic fields. To get sport-specific metrics, fetch full details via `client.get_activity(act_id)` and extract from `summaryDTO` + `metadataDTO`.

Currently implemented for SUP (`stand_up_paddleboarding`, `stand_up_paddleboarding_v2`). The same pattern can be extended to cycling (power data), swimming (SWOLF), etc. — add the `typeKey` to the check set in `garmin_client.py` and extract the relevant fields.

The report (`report.py`) displays SUP activities with extra lines: strokes/cadence, respiration rate, training effect, water estimate, and sensor info.

Key stats fields:
- `totalSteps`, `dailyStepGoal`, `activeKilocalories`, `totalKilocalories`
- `restingHeartRate`, `maxHeartRate`, `minHeartRate`
- `averageStressLevel`, `maxStressLevel`
- `bodyBatteryChargedValue`, `bodyBatteryDrainedValue`, `bodyBatteryHighestValue`, `bodyBatteryLowestValue`
- `moderateIntensityMinutes`, `vigorousIntensityMinutes`

Key sleep fields (under `dailySleepDTO`):
- `sleepTimeSeconds`, `deepSleepSeconds`, `remSleepSeconds`, `lightSleepSeconds`, `awakeSleepSeconds`
- `sleepScores.overall.value` — sleep score (0-100)

Key HRV fields (under `hrvSummary`):
- `lastNight` — HRV ms
- `status` — BALANCED / LOW / UNBALANCED
- `feedbackPhrase` — human-readable status

## Architecture Notes

**Plugin vs MCP vs Skill+Project:**
This project is correctly structured as a **skill + independent project** (batch pipeline). It does NOT belong as a Hermes plugin (no need to hook into agent lifecycle) or standalone MCP server. However, if interactive querying over historical data is desired ("how did I sleep last week?", "compare my last 5 SUP sessions"), the natural evolution is to add an **MCP server** (`mcp_server.py`) that reads from the same SQLite DB. The cron pipeline continues to populate data; the MCP server exposes it as queryable tools. Two access modes, one data source.

**Idempotent sync:** Running `main.py` twice for the same date is safe — `INSERT OR REPLACE` on the `date` PRIMARY KEY overwrites the row (no duplicates). Without `--force`, the second run reads from cache and skips the API call entirely.

## Reference Files

- `references/data-schema.md` — full JSON schema for the `GarminDailyData` dict, including all SUP-specific fields and notes on data quirks.

## MCP Server (Interactive Queries)

The MCP server exposes Garmin data as tools that Hermes can call conversationally. It reads from the same SQLite DB populated by the daily sync cron.

### Configuration

Already configured in `~/.hermes/config.yaml`:
```yaml
mcp_servers:
  garmin:
    command: /home/alan/.hermes/hermes-agent/venv/bin/python
    args:
    - /projects/garmin-sync/mcp_server.py
```

### Available Tools (14 total)

**Single-day queries** (default: yesterday):
- `mcp_garmin_get_daily_stats(date?)` — full data dump for a day
- `mcp_garmin_get_sleep(date?)` — sleep duration, score, phases
- `mcp_garmin_get_hrv(date?)` — HRV ms, status, feedback
- `mcp_garmin_get_activities(date?)` — activities list (SUP includes paddle metrics)
- `mcp_garmin_get_body_battery(date?)` — highest/lowest/charged/drained

**Trend queries** (default: 7 days):
- `mcp_garmin_get_sleep_trend(days?)` — sleep scores + duration trend with averages
- `mcp_garmin_get_hrv_trend(days?)` — HRV trend with min/max/avg
- `mcp_garmin_get_stress_trend(days?)` — stress levels trend
- `mcp_garmin_get_steps_trend(days?)` — steps + goal completion trend
- `mcp_garmin_get_body_battery_trend(days?)` — BB highest/lowest trend

**Analysis tools**:
- `mcp_garmin_get_activity_history(activity_type?, days?)` — filter activities by type (e.g. "sup", "running") over N days
- `mcp_garmin_get_weekly_summary(weeks_ago?)` — comprehensive weekly aggregate of all metrics
- `mcp_garmin_compare_days(date1, date2)` — side-by-side comparison of two days
- `mcp_garmin_get_data_range()` — earliest/latest date in DB + total days

### Example Queries

User can ask naturally:
- "Come ho dormito la settimana scorsa?"
- "Confronta le mie ultime 5 sessioni SUP"
- "Mostrami il trend HRV dell'ultimo mese"
- "Qual è la mia media passi questa settimana?"
- "Confronta ieri con lunedì scorso"

### Architecture

The cron job (`main.py`) populates the SQLite DB daily. The MCP server reads from the same DB — two access modes, one data source:

```
Cron (08:00 daily) → main.py → Garmin API → SQLite DB
                                                ↑
MCP Server → query tools → reads from ─────────┘
```

## Project Structure

```
/projects/garmin-sync/
  ├── main.py            # entry: sync date, print report (cron)
  ├── mcp_server.py      # MCP server: 14 query tools (interactive)
  ├── garmin_client.py   # auth + all data fetching
  ├── storage.py         # SQLite persistence (garmin.db)
  ├── report.py          # format Telegram-friendly report
  ├── setup_login.py     # first-time MFA login helper
  └── data/
      └── garmin.db      # daily data store
```

## Usage

```bash
PYTHON=~/.hermes/hermes-agent/venv/bin/python

# First-time login with MFA
$PYTHON /projects/garmin-sync/setup_login.py <MFA_CODE>

# Sync yesterday (default)
$PYTHON /projects/garmin-sync/main.py

# Sync specific date
$PYTHON /projects/garmin-sync/main.py 2026-05-20

# Force re-sync (ignore cache)
$PYTHON /projects/garmin-sync/main.py --force
```

## Cron Job

Daily at 08:00 — fetches yesterday's data and sends report to Telegram:
```
job_id: 0737dd8d8067
schedule: 0 8 * * *
```

## Sample Report Output

```
📊 Garmin — 2026-05-22

🔋 Body Battery: 72 → 45
✅ HRV: 41ms (balanced)
😴 Sonno: 7h 20min — score 78
   Deep: 1h 12min | REM: 1h 45min
💓 FC riposo: 52 bpm
😌 Stress medio: 22/100
🎯 Training readiness: 74/100 (good)
👟 Passi: 8,420/10,000 (84%)
🔥 Calorie attive: 412 kcal (totali: 2100)
⚡ Intensità: 15min moderata + 32min vigorosa

🏅 Attività (1):
   🏃 Corsa: 42min · 8.3km @ 5:04/km · ❤️ 158bpm · ↑45m
```

### SUP Report Example

When a SUP activity is present, additional paddle metrics are shown:

```
🏅 Attività (1):
   🏄 Falconara Marittima Stand Up Paddleboarding: 32min · 3.1km · @ 10:27/km · ❤️ 142bpm
   🚣 Colpi: 1369 · 42 str/min (max 56) · 2.33m/stroke
   🌬️ Respirazione: 34 rpm (24–38)
   📈 TE: TEMPO · BB: -11
   💧 Acqua stimata: 392ml
   📡 Sensore HR: ANTPLUS 🔋45%
```
