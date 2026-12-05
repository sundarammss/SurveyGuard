"""The survey preset and its adapter for response and enumerator paradata."""
from app.services.anonymization.engine import transform
from app.services.anonymization.generalizers import date_only
from app.services.anonymization.policy import Geographic, Interval

SURVEY_QUASI_IDENTIFIERS = ["gps_lat_gen", "gps_lng_gen", "duration_bucket", "date"]
SURVEY_GPS_LEVELS = (
    Geographic(method="geographic", precision=1),
    Geographic(method="geographic", precision=0),
)
SURVEY_DURATION = Interval(method="duration", interval=5)


def survey_coordinates(latitude, longitude, level=0):
    if latitude is None or longitude is None:
        return None, None
    try:
        rule = SURVEY_GPS_LEVELS[level]
        return transform(latitude, rule), transform(longitude, rule)
    except (ValueError, ArithmeticError):
        return None, None


def survey_paradata(response):
    latitude, longitude = survey_coordinates(response.gps_lat, response.gps_lng)
    submitted = date_only(response.submitted_at)
    try:
        duration = transform(response.duration_seconds, SURVEY_DURATION) or "unknown"
    except (ValueError, ArithmeticError):
        duration = "unknown"
    return {
        "gps_lat_gen": latitude,
        "gps_lng_gen": longitude,
        "duration_bucket": duration,
        "date": submitted.isoformat() if submitted else None,
    }
