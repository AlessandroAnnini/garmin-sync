#!/usr/bin/env python3
"""
Garmin Connect MCP Server — query health data conversationally.

Exposes tools for Hermes Agent to query Garmin data stored in the local
SQLite database (populated by the daily sync cron job).

Usage (stdio, configured in ~/.hermes/config.yaml):
  mcp_servers:
    garmin:
      command: /path/to/venv/bin/garmin-mcp
"""

import json
import sqlite3
from datetime import date, timedelta
from typing import Optional

from mcp.server.fastmcp import FastMCP

from garmin_sync.config import DB_PATH

_server = FastMCP("garmin")


# ── helpers ──────────────────────────────────────────────────────────

def _get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def _load_day(date_str: str) -> dict | None:
    conn = _get_conn()
    row = conn.execute(
        "SELECT data_json FROM daily_data WHERE date = ?", (date_str,)
    ).fetchone()
    conn.close()
    return json.loads(row["data_json"]) if row else None


def _load_range(start: str, end: str) -> list[dict]:
    conn = _get_conn()
    rows = conn.execute(
        "SELECT data_json FROM daily_data WHERE date BETWEEN ? AND ? ORDER BY date",
        (start, end),
    ).fetchall()
    conn.close()
    return [json.loads(r["data_json"]) for r in rows]


def _date_or_yesterday(d: Optional[str]) -> str:
    if d:
        return d
    return (date.today() - timedelta(days=1)).isoformat()


def _fmt_duration(seconds: int | None) -> str:
    if not seconds:
        return "—"
    h = seconds // 3600
    m = (seconds % 3600) // 60
    return f"{h}h {m:02d}min" if h > 0 else f"{m}min"


# ── tools ────────────────────────────────────────────────────────────

@_server.tool()
def get_daily_stats(date: Optional[str] = None) -> str:
    """Get full health stats for a specific date (default: yesterday).
    Returns body battery, HRV, sleep, stress, steps, calories, heart rate,
    training readiness, and activities. Date format: YYYY-MM-DD."""
    d = _date_or_yesterday(date)
    data = _load_day(d)
    if not data:
        return json.dumps({"error": f"No data for {d}. Run sync first."})
    return json.dumps(data, default=str)


@_server.tool()
def get_sleep(date: Optional[str] = None) -> str:
    """Get sleep data for a specific date (default: yesterday).
    Returns duration, score, deep/light/REM/awake phases, and avg stress during sleep."""
    d = _date_or_yesterday(date)
    data = _load_day(d)
    if not data:
        return json.dumps({"error": f"No data for {d}"})
    sleep = {
        "date": d,
        "sleep_seconds": data.get("sleep_seconds"),
        "sleep_duration": _fmt_duration(data.get("sleep_seconds")),
        "sleep_score": data.get("sleep_score"),
        "deep_seconds": data.get("sleep_deep_seconds"),
        "deep_duration": _fmt_duration(data.get("sleep_deep_seconds")),
        "light_seconds": data.get("sleep_light_seconds"),
        "light_duration": _fmt_duration(data.get("sleep_light_seconds")),
        "rem_seconds": data.get("sleep_rem_seconds"),
        "rem_duration": _fmt_duration(data.get("sleep_rem_seconds")),
        "awake_seconds": data.get("sleep_awake_seconds"),
        "awake_duration": _fmt_duration(data.get("sleep_awake_seconds")),
        "avg_stress": data.get("sleep_avg_stress"),
    }
    return json.dumps(sleep)


@_server.tool()
def get_hrv(date: Optional[str] = None) -> str:
    """Get HRV (Heart Rate Variability) data for a specific date (default: yesterday).
    Returns last night HRV in ms, status (BALANCED/LOW/UNBALANCED), and feedback phrase."""
    d = _date_or_yesterday(date)
    data = _load_day(d)
    if not data:
        return json.dumps({"error": f"No data for {d}"})
    hrv = {
        "date": d,
        "hrv_last_night_ms": data.get("hrv_last_night"),
        "hrv_status": data.get("hrv_status"),
        "hrv_feedback": data.get("hrv_feedback"),
        "hrv_last_5_nights": data.get("hrv_last_5_nights"),
    }
    return json.dumps(hrv)


@_server.tool()
def get_activities(date: Optional[str] = None) -> str:
    """Get activities for a specific date (default: yesterday).
    For SUP activities, includes paddle metrics (strokes, cadence, respiration, training effect)."""
    d = _date_or_yesterday(date)
    data = _load_day(d)
    if not data:
        return json.dumps({"error": f"No data for {d}"})
    activities = data.get("activities", [])
    return json.dumps({"date": d, "count": len(activities), "activities": activities}, default=str)


@_server.tool()
def get_body_battery(date: Optional[str] = None) -> str:
    """Get Body Battery data for a specific date (default: yesterday).
    Returns highest, lowest, charged, and drained values."""
    d = _date_or_yesterday(date)
    data = _load_day(d)
    if not data:
        return json.dumps({"error": f"No data for {d}"})
    bb = {
        "date": d,
        "highest": data.get("body_battery_highest"),
        "lowest": data.get("body_battery_lowest"),
        "charged": data.get("body_battery_charged"),
        "drained": data.get("body_battery_drained"),
    }
    return json.dumps(bb)


@_server.tool()
def get_sleep_trend(days: int = 7) -> str:
    """Get sleep trend for the last N days (default: 7).
    Returns daily sleep duration, score, and phases for trend analysis."""
    end = (date.today() - timedelta(days=1)).isoformat()
    start = (date.today() - timedelta(days=days)).isoformat()
    data_list = _load_range(start, end)
    if not data_list:
        return json.dumps({"error": f"No data in range {start} to {end}"})
    trend = []
    for data in data_list:
        trend.append({
            "date": data.get("date"),
            "sleep_duration": _fmt_duration(data.get("sleep_seconds")),
            "sleep_seconds": data.get("sleep_seconds"),
            "sleep_score": data.get("sleep_score"),
            "deep_seconds": data.get("sleep_deep_seconds"),
            "rem_seconds": data.get("sleep_rem_seconds"),
        })
    avg_score = sum(t["sleep_score"] for t in trend if t["sleep_score"]) / max(
        sum(1 for t in trend if t["sleep_score"]), 1
    )
    avg_duration = sum(t["sleep_seconds"] for t in trend if t["sleep_seconds"]) / max(
        sum(1 for t in trend if t["sleep_seconds"]), 1
    )
    return json.dumps({
        "period": f"{start} to {end}",
        "days_with_data": len(trend),
        "avg_sleep_score": round(avg_score, 1),
        "avg_sleep_duration": _fmt_duration(int(avg_duration)),
        "daily": trend,
    })


@_server.tool()
def get_hrv_trend(days: int = 7) -> str:
    """Get HRV trend for the last N days (default: 7).
    Returns daily HRV values and status for trend analysis."""
    end = (date.today() - timedelta(days=1)).isoformat()
    start = (date.today() - timedelta(days=days)).isoformat()
    data_list = _load_range(start, end)
    if not data_list:
        return json.dumps({"error": f"No data in range {start} to {end}"})
    trend = []
    for data in data_list:
        trend.append({
            "date": data.get("date"),
            "hrv_ms": data.get("hrv_last_night"),
            "status": data.get("hrv_status"),
        })
    values = [t["hrv_ms"] for t in trend if t["hrv_ms"]]
    avg_hrv = sum(values) / len(values) if values else 0
    return json.dumps({
        "period": f"{start} to {end}",
        "days_with_data": len(values),
        "avg_hrv_ms": round(avg_hrv, 1),
        "min_hrv_ms": min(values) if values else None,
        "max_hrv_ms": max(values) if values else None,
        "daily": trend,
    })


@_server.tool()
def get_stress_trend(days: int = 7) -> str:
    """Get stress trend for the last N days (default: 7).
    Returns daily average and max stress levels (0-100 scale)."""
    end = (date.today() - timedelta(days=1)).isoformat()
    start = (date.today() - timedelta(days=days)).isoformat()
    data_list = _load_range(start, end)
    if not data_list:
        return json.dumps({"error": f"No data in range {start} to {end}"})
    trend = []
    for data in data_list:
        trend.append({
            "date": data.get("date"),
            "stress_avg": data.get("stress_avg"),
            "stress_max": data.get("stress_max"),
        })
    values = [t["stress_avg"] for t in trend if t["stress_avg"] and t["stress_avg"] > 0]
    avg_stress = sum(values) / len(values) if values else 0
    return json.dumps({
        "period": f"{start} to {end}",
        "days_with_data": len(values),
        "avg_stress": round(avg_stress, 1),
        "daily": trend,
    })


@_server.tool()
def get_steps_trend(days: int = 7) -> str:
    """Get steps trend for the last N days (default: 7).
    Returns daily steps, goal, and completion percentage."""
    end = (date.today() - timedelta(days=1)).isoformat()
    start = (date.today() - timedelta(days=days)).isoformat()
    data_list = _load_range(start, end)
    if not data_list:
        return json.dumps({"error": f"No data in range {start} to {end}"})
    trend = []
    for data in data_list:
        steps = data.get("steps")
        goal = data.get("steps_goal")
        pct = round(steps / goal * 100) if steps and goal else None
        trend.append({
            "date": data.get("date"),
            "steps": steps,
            "goal": goal,
            "pct": pct,
        })
    total_steps = sum(t["steps"] for t in trend if t["steps"])
    avg_steps = total_steps / max(sum(1 for t in trend if t["steps"]), 1)
    return json.dumps({
        "period": f"{start} to {end}",
        "days_with_data": sum(1 for t in trend if t["steps"]),
        "total_steps": total_steps,
        "avg_daily_steps": round(avg_steps),
        "daily": trend,
    })


@_server.tool()
def get_activity_history(activity_type: Optional[str] = None, days: int = 30) -> str:
    """Get activity history for the last N days (default: 30).
    Optionally filter by type (e.g. 'running', 'stand_up_paddleboarding_v2', 'strength_training').
    Returns all activities with details. SUP activities include paddle metrics."""
    end = (date.today() - timedelta(days=1)).isoformat()
    start = (date.today() - timedelta(days=days)).isoformat()
    data_list = _load_range(start, end)
    if not data_list:
        return json.dumps({"error": f"No data in range {start} to {end}"})
    all_activities = []
    for data in data_list:
        for act in data.get("activities", []):
            if activity_type and act.get("type") != activity_type:
                # Also match partial type (e.g. "sup" matches "stand_up_paddleboarding_v2")
                if activity_type.lower() not in (act.get("type") or "").lower():
                    continue
            act_with_date = {"activity_date": data.get("date"), **act}
            all_activities.append(act_with_date)
    return json.dumps({
        "period": f"{start} to {end}",
        "filter": activity_type or "all",
        "count": len(all_activities),
        "activities": all_activities,
    }, default=str)


@_server.tool()
def get_body_battery_trend(days: int = 7) -> str:
    """Get Body Battery trend for the last N days (default: 7).
    Returns daily highest and lowest values."""
    end = (date.today() - timedelta(days=1)).isoformat()
    start = (date.today() - timedelta(days=days)).isoformat()
    data_list = _load_range(start, end)
    if not data_list:
        return json.dumps({"error": f"No data in range {start} to {end}"})
    trend = []
    for data in data_list:
        trend.append({
            "date": data.get("date"),
            "highest": data.get("body_battery_highest"),
            "lowest": data.get("body_battery_lowest"),
            "charged": data.get("body_battery_charged"),
            "drained": data.get("body_battery_drained"),
        })
    return json.dumps({
        "period": f"{start} to {end}",
        "days_with_data": len(trend),
        "daily": trend,
    })


@_server.tool()
def get_weekly_summary(weeks_ago: int = 0) -> str:
    """Get a comprehensive weekly summary. weeks_ago=0 means current/last week,
    weeks_ago=1 means the week before, etc. Includes averages for all metrics."""
    today = date.today()
    # Week starts on Monday
    week_start = today - timedelta(days=today.weekday() + (weeks_ago * 7))
    week_end = week_start + timedelta(days=6)
    # Cap end at yesterday
    if week_end >= today:
        week_end = today - timedelta(days=1)

    data_list = _load_range(week_start.isoformat(), week_end.isoformat())
    if not data_list:
        return json.dumps({"error": f"No data for week {week_start} to {week_end}"})

    # Aggregate
    sleep_scores = [d.get("sleep_score") for d in data_list if d.get("sleep_score")]
    sleep_secs = [d.get("sleep_seconds") for d in data_list if d.get("sleep_seconds")]
    hrvs = [d.get("hrv_last_night") for d in data_list if d.get("hrv_last_night")]
    stresses = [d.get("stress_avg") for d in data_list if d.get("stress_avg") and d["stress_avg"] > 0]
    steps_list = [d.get("steps") for d in data_list if d.get("steps")]
    bb_highs = [d.get("body_battery_highest") for d in data_list if d.get("body_battery_highest")]
    bb_lows = [d.get("body_battery_lowest") for d in data_list if d.get("body_battery_lowest")]
    rhr_list = [d.get("resting_hr") for d in data_list if d.get("resting_hr")]

    all_activities = []
    for d in data_list:
        all_activities.extend(d.get("activities", []))

    def _avg(lst):
        return round(sum(lst) / len(lst), 1) if lst else None

    summary = {
        "period": f"{week_start.isoformat()} to {week_end.isoformat()}",
        "days_with_data": len(data_list),
        "sleep": {
            "avg_score": _avg(sleep_scores),
            "avg_duration": _fmt_duration(int(_avg(sleep_secs))) if sleep_secs else None,
            "best_score": max(sleep_scores) if sleep_scores else None,
            "worst_score": min(sleep_scores) if sleep_scores else None,
        },
        "hrv": {
            "avg_ms": _avg(hrvs),
            "min_ms": min(hrvs) if hrvs else None,
            "max_ms": max(hrvs) if hrvs else None,
        },
        "stress": {
            "avg": _avg(stresses),
        },
        "steps": {
            "total": sum(steps_list) if steps_list else 0,
            "avg_daily": round(_avg(steps_list)) if steps_list else None,
        },
        "body_battery": {
            "avg_highest": _avg(bb_highs),
            "avg_lowest": _avg(bb_lows),
        },
        "resting_hr": {
            "avg_bpm": _avg(rhr_list),
        },
        "activities": {
            "total_count": len(all_activities),
            "types": list(set(a.get("type", "?") for a in all_activities)),
        },
    }
    return json.dumps(summary)


@_server.tool()
def get_data_range() -> str:
    """Get the date range of available data in the local database.
    Use this to know which dates you can query."""
    conn = _get_conn()
    row = conn.execute(
        "SELECT MIN(date) as min_date, MAX(date) as max_date, COUNT(*) as total_days FROM daily_data"
    ).fetchone()
    conn.close()
    return json.dumps({
        "earliest_date": row["min_date"],
        "latest_date": row["max_date"],
        "total_days": row["total_days"],
    })


@_server.tool()
def compare_days(date1: str, date2: str) -> str:
    """Compare two specific days side by side. Both dates in YYYY-MM-DD format.
    Returns key metrics for both days for easy comparison."""
    d1 = _load_day(date1)
    d2 = _load_day(date2)
    if not d1:
        return json.dumps({"error": f"No data for {date1}"})
    if not d2:
        return json.dumps({"error": f"No data for {date2}"})

    def _extract(data):
        return {
            "date": data.get("date"),
            "sleep_score": data.get("sleep_score"),
            "sleep_duration": _fmt_duration(data.get("sleep_seconds")),
            "hrv_ms": data.get("hrv_last_night"),
            "hrv_status": data.get("hrv_status"),
            "stress_avg": data.get("stress_avg"),
            "body_battery_high": data.get("body_battery_highest"),
            "body_battery_low": data.get("body_battery_lowest"),
            "resting_hr": data.get("resting_hr"),
            "steps": data.get("steps"),
            "calories_active": data.get("calories_active"),
            "training_readiness": data.get("training_readiness_score"),
            "activities_count": len(data.get("activities", [])),
        }

    return json.dumps({
        "day1": _extract(d1),
        "day2": _extract(d2),
    })


def run() -> None:
    """Entry point for ``garmin-mcp`` console script."""
    _server.run(transport="stdio")


if __name__ == "__main__":
    run()
