"""
Generates a human-readable daily report from Garmin data.
"""

from datetime import timedelta


def fmt_duration(seconds: int | None) -> str:
    if not seconds:
        return "—"
    h = seconds // 3600
    m = (seconds % 3600) // 60
    if h > 0:
        return f"{h}h {m:02d}min"
    return f"{m}min"


def fmt_distance(meters: float | None) -> str:
    if not meters:
        return "—"
    return f"{meters / 1000:.1f}km"


def fmt_pace(speed_ms: float | None) -> str:
    """Convert m/s to min/km pace."""
    if not speed_ms or speed_ms == 0:
        return "—"
    pace_secs = 1000 / speed_ms
    m = int(pace_secs // 60)
    s = int(pace_secs % 60)
    return f"{m}:{s:02d}/km"


ACTIVITY_EMOJI = {
    "running": "🏃",
    "cycling": "🚴",
    "swimming": "🏊",
    "stand_up_paddleboarding": "🏄",
    "stand_up_paddleboarding_v2": "🏄",
    "walking": "🚶",
    "hiking": "🥾",
    "strength_training": "🏋️",
    "yoga": "🧘",
    "open_water_swimming": "🌊",
}

SUP_TYPES = {"stand_up_paddleboarding", "stand_up_paddleboarding_v2"}


def generate_report(data: dict) -> str:
    lines = []
    d = data.get("date", "?")
    lines.append(f"📊 **Garmin — {d}**\n")

    # Body Battery
    bb_high = data.get("body_battery_highest")
    bb_low = data.get("body_battery_lowest")
    if bb_high is not None or bb_low is not None:
        lines.append(f"🔋 Body Battery: {bb_high or '?'} → {bb_low or '?'}")

    # HRV
    hrv = data.get("hrv_last_night")
    hrv_status = data.get("hrv_status", "")
    if hrv:
        status_emoji = {"BALANCED": "✅", "LOW": "⚠️", "UNBALANCED": "⚠️"}.get(hrv_status, "💓")
        lines.append(f"{status_emoji} HRV: {hrv}ms ({hrv_status.lower() if hrv_status else '—'})")

    # Sonno
    sleep_sec = data.get("sleep_seconds")
    sleep_score = data.get("sleep_score")
    deep = data.get("sleep_deep_seconds")
    rem = data.get("sleep_rem_seconds")
    if sleep_sec:
        score_str = f" — score {sleep_score}" if sleep_score else ""
        lines.append(f"😴 Sonno: {fmt_duration(sleep_sec)}{score_str}")
        if deep or rem:
            lines.append(f"   Deep: {fmt_duration(deep)} | REM: {fmt_duration(rem)}")

    # FC riposo
    rhr = data.get("resting_hr")
    if rhr:
        lines.append(f"💓 FC riposo: {rhr} bpm")

    # Stress
    stress = data.get("stress_avg")
    if stress and stress > 0:
        emoji = "😌" if stress < 26 else "😐" if stress < 51 else "😰" if stress < 76 else "😤"
        lines.append(f"{emoji} Stress medio: {stress}/100")

    # Training readiness
    tr_score = data.get("training_readiness_score")
    tr_level = data.get("training_readiness_level", "")
    if tr_score:
        lines.append(f"🎯 Training readiness: {tr_score}/100 ({tr_level.lower() if tr_level else '—'})")

    # Passi
    steps = data.get("steps")
    steps_goal = data.get("steps_goal")
    if steps:
        goal_str = f"/{steps_goal:,}" if steps_goal else ""
        pct = int(steps / steps_goal * 100) if steps_goal else None
        bar = f" ({pct}%)" if pct else ""
        lines.append(f"👟 Passi: {steps:,}{goal_str}{bar}")

    # Calorie
    cal_active = data.get("calories_active")
    cal_total = data.get("calories_total")
    if cal_active:
        lines.append(f"🔥 Calorie attive: {cal_active} kcal (totali: {cal_total or '—'})")

    # Intensità
    mod = data.get("intensity_minutes_moderate", 0) or 0
    vig = data.get("intensity_minutes_vigorous", 0) or 0
    if mod + vig > 0:
        lines.append(f"⚡ Intensità: {mod}min moderata + {vig}min vigorosa")

    # Peso
    weight = data.get("weight_kg")
    if weight:
        lines.append(f"⚖️ Peso: {weight / 1000:.1f} kg")

    # Attività
    activities = data.get("activities", [])
    if activities:
        lines.append(f"\n🏅 **Attività ({len(activities)}):**")
        for act in activities:
            atype = act.get("type", "")
            emoji = ACTIVITY_EMOJI.get(atype, "🏋️")
            name = act.get("name") or atype.replace("_", " ").title()
            dur = fmt_duration(int(act.get("duration_seconds") or 0))
            dist = fmt_distance(act.get("distance_meters"))
            hr = act.get("avg_hr")
            pace = fmt_pace(act.get("avg_speed"))
            elev = act.get("elevation_gain")

            parts = [f"{emoji} {name}: {dur}"]
            if dist != "—":
                parts.append(f"{dist}")
            if pace != "—":
                parts.append(f"@ {pace}")
            if hr:
                parts.append(f"❤️ {hr}bpm")
            if elev:
                parts.append(f"↑{elev:.0f}m")
            lines.append("   " + " · ".join(parts))

            # SUP-specific detail block
            if atype in SUP_TYPES:
                sup_lines = []
                strokes = act.get("total_strokes")
                cadence = act.get("avg_stroke_cadence")
                stroke_dist = act.get("avg_stroke_distance_m")
                max_cad = act.get("max_stroke_cadence")
                if strokes or cadence:
                    cad_str = f"{cadence:.0f} str/min" if cadence else "—"
                    max_cad_str = f" (max {max_cad:.0f})" if max_cad else ""
                    sd_str = f" · {stroke_dist:.2f}m/stroke" if stroke_dist else ""
                    sup_lines.append(f"   🚣 Colpi: {strokes or '—'} · {cad_str}{max_cad_str}{sd_str}")

                resp = act.get("avg_respiration_rate")
                if resp:
                    rmin = act.get("min_respiration_rate")
                    rmax = act.get("max_respiration_rate")
                    range_str = f" ({rmin:.0f}–{rmax:.0f})" if rmin and rmax else ""
                    sup_lines.append(f"   🌬️ Respirazione: {resp:.0f} rpm{range_str}")

                te_label = act.get("training_effect_label")
                rec_hr = act.get("recovery_hr")
                bb_diff = act.get("body_battery_diff")
                if te_label or rec_hr or bb_diff is not None:
                    te_str = f"TE: {te_label}" if te_label else ""
                    rec_str = f"FC rec: {rec_hr}bpm" if rec_hr else ""
                    bb_str = f"BB: {bb_diff:+d}" if bb_diff is not None else ""
                    parts2 = [s for s in [te_str, rec_str, bb_str] if s]
                    sup_lines.append("   📈 " + " · ".join(parts2))

                water = act.get("water_estimated_ml")
                if water:
                    sup_lines.append(f"   💧 Acqua stimata: {water:.0f}ml")

                hr_sensor = act.get("hr_sensor_type")
                hr_bat = act.get("hr_sensor_battery_level")
                if hr_sensor:
                    bat_str = f" 🔋{hr_bat}%" if hr_bat is not None else ""
                    sup_lines.append(f"   📡 Sensore HR: {hr_sensor}{bat_str}")

                lines.extend(sup_lines)
    else:
        lines.append("\n🛋️ Nessuna attività registrata")

    return "\n".join(lines)
