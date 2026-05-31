"""
Garmin Connect API client.

Handles authentication with token persistence — no re-login on every run.
"""

from __future__ import annotations

import os
from datetime import date, timedelta

from garminconnect import Garmin

from garmin_sync.config import (
    GARMIN_EMAIL,
    GARMIN_PASSWORD,
    SUP_TYPES,
    TOKEN_DIR,
    WALK_TYPES,
)

# Maps of {output key in our entry dict: Garmin summaryDTO source key}.
# Fields shared by every enriched activity (all confirmed via SUP enrichment).
_COMMON_DETAIL_FIELDS = {
    "training_effect_label": "trainingEffectLabel",
    "aerobic_te_message": "aerobicTrainingEffectMessage",
    "anaerobic_te_message": "anaerobicTrainingEffectMessage",
    "moderate_intensity_minutes": "moderateIntensityMinutes",
    "vigorous_intensity_minutes": "vigorousIntensityMinutes",
    "body_battery_diff": "differenceBodyBattery",
    "water_estimated_ml": "waterEstimated",
}

_SUP_DETAIL_FIELDS = {
    **_COMMON_DETAIL_FIELDS,
    "total_strokes": "totalNumberOfStrokes",
    "avg_stroke_distance_m": "averageStrokeDistance",
    "avg_stroke_cadence": "averageStrokeCadence",
    "max_stroke_cadence": "maxStrokeCadence",
    "avg_respiration_rate": "avgRespirationRate",
    "min_respiration_rate": "minRespirationRate",
    "max_respiration_rate": "maxRespirationRate",
    "recovery_hr": "recoveryHeartRate",
}

# Verified against activityId=23072434953 (Ancona Walking, 2026-05-30).
_WALK_DETAIL_FIELDS = {
    **_COMMON_DETAIL_FIELDS,
    "elevation_loss": "elevationLoss",
    "max_elevation": "maxElevation",
    "min_elevation": "minElevation",
    "avg_elevation": "avgElevation",
    "moving_duration": "movingDuration",
    "elapsed_duration": "elapsedDuration",
    "avg_moving_speed": "averageMovingSpeed",
    "max_speed": "maxSpeed",
    "steps": "steps",
    "avg_cadence": "averageRunCadence",
    "max_cadence": "maxRunCadence",
}


def get_client() -> Garmin:
    """Return an authenticated Garmin client, reusing saved tokens when possible."""
    if not GARMIN_EMAIL or not GARMIN_PASSWORD:
        raise ValueError(
            "GARMIN_EMAIL and GARMIN_PASSWORD must be set in .env or environment"
        )

    TOKEN_DIR.mkdir(parents=True, exist_ok=True)
    client = Garmin(email=GARMIN_EMAIL, password=GARMIN_PASSWORD)

    # Try token-based login first
    has_tokens = TOKEN_DIR.is_dir() and any(
        f.suffix == ".json" for f in TOKEN_DIR.iterdir()
    )
    if has_tokens:
        try:
            client.login(str(TOKEN_DIR))
            return client
        except Exception:
            pass  # token expired — fall through to full login

    client.login()

    # Save tokens (garminconnect 0.3.x attribute probing)
    for attr in ("garth", "_garth", "client"):
        obj = getattr(client, attr, None)
        if obj and hasattr(obj, "dump"):
            obj.dump(str(TOKEN_DIR))
            break

    return client


class GarminData:
    """Fetches all available health data for a given date."""

    def __init__(self) -> None:
        self.client = get_client()

    def get_all(self, target_date: date | None = None) -> dict:
        """Fetch all data for *target_date* (default: yesterday)."""
        if target_date is None:
            target_date = date.today() - timedelta(days=1)

        d = target_date.isoformat()
        data: dict = {"date": d}

        # ── daily stats ─────────────────────────────────────────────
        try:
            s = self.client.get_stats(d)
            data.update(
                steps=s.get("totalSteps"),
                steps_goal=s.get("dailyStepGoal"),
                calories_active=s.get("activeKilocalories"),
                calories_total=s.get("totalKilocalories"),
                floors=s.get("floorsAscended"),
                intensity_minutes_moderate=s.get("moderateIntensityMinutes"),
                intensity_minutes_vigorous=s.get("vigorousIntensityMinutes"),
                stress_avg=s.get("averageStressLevel"),
                stress_max=s.get("maxStressLevel"),
                resting_hr=s.get("restingHeartRate"),
                max_hr=s.get("maxHeartRate"),
                min_hr=s.get("minHeartRate"),
                body_battery_charged=s.get("bodyBatteryChargedValue"),
                body_battery_drained=s.get("bodyBatteryDrainedValue"),
                body_battery_highest=s.get("bodyBatteryHighestValue"),
                body_battery_lowest=s.get("bodyBatteryLowestValue"),
            )
        except Exception as e:
            data["stats_error"] = str(e)

        # ── sleep ───────────────────────────────────────────────────
        try:
            daily = self.client.get_sleep_data(d).get("dailySleepDTO", {})
            data.update(
                sleep_start=daily.get("sleepStartTimestampGMT"),
                sleep_end=daily.get("sleepEndTimestampGMT"),
                sleep_seconds=daily.get("sleepTimeSeconds"),
                sleep_score=daily.get("sleepScores", {}).get("overall", {}).get("value"),
                sleep_deep_seconds=daily.get("deepSleepSeconds"),
                sleep_light_seconds=daily.get("lightSleepSeconds"),
                sleep_rem_seconds=daily.get("remSleepSeconds"),
                sleep_awake_seconds=daily.get("awakeSleepSeconds"),
                sleep_avg_stress=daily.get("avgSleepStress"),
            )
        except Exception as e:
            data["sleep_error"] = str(e)

        # ── HRV ─────────────────────────────────────────────────────
        try:
            hs = self.client.get_hrv_data(d).get("hrvSummary", {})
            data.update(
                hrv_last_night=hs.get("lastNight"),
                hrv_last_5_nights=hs.get("lastNight5MinHigh"),
                hrv_status=hs.get("status"),
                hrv_feedback=hs.get("feedbackPhrase"),
            )
        except Exception as e:
            data["hrv_error"] = str(e)

        # ── activities ──────────────────────────────────────────────
        try:
            activities = self.client.get_activities_by_date(d, d)
            data["activities"] = []
            for act in activities:
                atype = act.get("activityType", {}).get("typeKey")
                entry = dict(
                    name=act.get("activityName"),
                    type=atype,
                    start=act.get("startTimeLocal"),
                    duration_seconds=act.get("duration"),
                    distance_meters=act.get("distance"),
                    avg_hr=act.get("averageHR"),
                    max_hr=act.get("maxHR"),
                    min_hr=act.get("minHR"),
                    calories=act.get("calories"),
                    avg_speed=act.get("averageSpeed"),
                    elevation_gain=act.get("elevationGain"),
                )

                if atype in SUP_TYPES:
                    self._enrich_sup(act.get("activityId"), entry)
                elif atype in WALK_TYPES:
                    self._enrich_detail(act.get("activityId"), entry, _WALK_DETAIL_FIELDS)

                data["activities"].append(entry)
        except Exception as e:
            data["activities_error"] = str(e)

        # ── weight ──────────────────────────────────────────────────
        try:
            wi = self.client.get_weigh_ins(d, d)
            dws = wi.get("dailyWeightSummaries", [])
            if dws:
                data["weight_grams"] = dws[0].get(
                    "summaryToEvenMorningWeight", {}
                ).get("weight")
        except Exception as e:
            data["weight_error"] = str(e)

        # ── training readiness ──────────────────────────────────────
        try:
            tr = self.client.get_training_readiness(d)
            if tr:
                item = tr[0] if isinstance(tr, list) else tr
                data["training_readiness_score"] = item.get("score")
                data["training_readiness_level"] = item.get("level")
        except Exception as e:
            data["training_readiness_error"] = str(e)

        return data

    # ── enrichment ──────────────────────────────────────────────────

    def _enrich_detail(
        self, activity_id: int | None, entry: dict, field_map: dict[str, str]
    ) -> dict | None:
        """Fetch full activity details and copy mapped summaryDTO fields into *entry*.

        Only present (non-null) values are copied. Returns the raw details dict
        for callers that need extra sub-objects (e.g. SUP sensor metadata).
        """
        if not activity_id:
            return None
        try:
            details = self.client.get_activity(activity_id)
        except Exception as e:
            entry["details_error"] = str(e)
            return None

        summary = details.get("summaryDTO", {})
        for out_key, src_key in field_map.items():
            value = summary.get(src_key)
            if value is not None:
                entry[out_key] = value
        return details

    def _enrich_sup(self, activity_id: int | None, entry: dict) -> None:
        """Add SUP paddle metrics plus external HR sensor info from metadata."""
        details = self._enrich_detail(activity_id, entry, _SUP_DETAIL_FIELDS)
        if not details:
            return

        # External HR sensor (e.g. Polar Verity Sense)
        sensors = details.get("metadataDTO", {}).get("sensors") or []
        hr_sensor = next(
            (s for s in sensors if s.get("antplusDeviceType") == "HEART_RATE"),
            None,
        )
        if hr_sensor:
            entry["hr_sensor_type"] = hr_sensor.get("sourceType")
            entry["hr_sensor_battery_status"] = hr_sensor.get("batteryStatus")
            entry["hr_sensor_battery_level"] = hr_sensor.get("batteryLevel")
