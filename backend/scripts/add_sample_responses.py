"""Add deterministic sample responses to an existing SurveyGuard database.

Run from the backend directory after the base seed has been applied:

    uv run python scripts/add_sample_responses.py

The script requires a MySQL ``DATABASE_URL`` (for example,
``mysql+pymysql://user:password@localhost:3306/surveyguard``). It will refuse
to run against SQLite or any other database engine.

The script is safe to run repeatedly. Responses created by this script are
identified by ``respondent_session_id`` and are not inserted twice.
"""

from __future__ import annotations

import argparse
import json
import random
from datetime import datetime, timedelta, timezone

from app.database import Base, SessionLocal, engine
from app.models import Answer, Question, Response, Survey
from app.services.analytics.service import add_outbox_row


DEFAULT_SURVEY_TITLE = "Household Water & Sanitation Survey"
DEFAULT_COUNT = 25


def _require_mysql() -> None:
    if engine.dialect.name != "mysql":
        raise RuntimeError(
            "This script only supports MySQL. Set DATABASE_URL to a "
            "mysql+pymysql://... connection before running it."
        )


def _parse_options(question: Question) -> list[str]:
    if not question.options_json:
        return []
    options = json.loads(question.options_json)
    if not isinstance(options, list) or not all(isinstance(option, str) for option in options):
        raise ValueError(f"Question {question.id} has invalid options_json")
    return options


def _answer_value(
    question: Question,
    response_number: int,
    rng: random.Random,
) -> str:
    options = _parse_options(question)
    if question.type == "free_text":
        return (
            "The household would like more information about reliable water access."
        )
    if not options:
        raise ValueError(f"Question {question.id} has no options")

    # Keep the generated data varied while making the first few records useful
    # for testing branch rules and analytics.
    if question.order == 1:
        return ["Tap", "Well", "River/Stream", "Bottled"][response_number % 4]
    if question.order == 3:
        return "Yes" if response_number % 3 else "No"
    if question.type == "multi_select":
        count = 1 + response_number % min(3, len(options))
        return json.dumps(rng.sample(options, count))
    return rng.choice(options)


def add_sample_responses(
    survey_id: int | None,
    count: int,
    seed: int,
) -> int:
    if count < 1:
        raise ValueError("count must be at least 1")

    _require_mysql()
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        query = db.query(Survey)
        survey = (
            query.filter(Survey.id == survey_id).first()
            if survey_id is not None
            else query.filter(Survey.title == DEFAULT_SURVEY_TITLE).first()
        )
        if survey is None:
            target = f"ID {survey_id}" if survey_id is not None else repr(DEFAULT_SURVEY_TITLE)
            raise RuntimeError(
                f"Survey {target} was not found. Run `uv run python -m app.seed` first."
            )

        questions = (
            db.query(Question)
            .filter(Question.survey_id == survey.id)
            .order_by(Question.order)
            .all()
        )
        if not questions:
            raise RuntimeError(f"Survey {survey.id} has no questions")

        rng = random.Random(seed)
        created = 0
        now = datetime.now(timezone.utc)
        for response_number in range(count):
            session_id = f"sample-response-{seed}-{response_number + 1}"
            if (
                db.query(Response)
                .filter(
                    Response.survey_id == survey.id,
                    Response.respondent_session_id == session_id,
                )
                .first()
                is not None
            ):
                continue

            submitted_at = now - timedelta(days=response_number % 14, hours=response_number)
            duration_seconds = float(480 + rng.randint(0, 900))
            response = Response(
                survey_id=survey.id,
                respondent_session_id=session_id,
                submitted_at=submitted_at,
                duration_seconds=duration_seconds,
                gps_lat=12.9716 + rng.uniform(-0.03, 0.03),
                gps_lng=77.5946 + rng.uniform(-0.03, 0.03),
                gps_available=True,
                total_duration_ms=int(duration_seconds * 1000),
            )
            db.add(response)
            db.flush()

            for question in questions:
                value = _answer_value(question, response_number, rng)
                db.add(
                    Answer(
                        response_id=response.id,
                        question_id=question.id,
                        value=value,
                        answer_duration_seconds=duration_seconds / len(questions),
                    )
                )

            add_outbox_row(db, response.id, survey.id)
            created += 1

        db.commit()
        return created
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--survey-id", type=int, help="Survey ID (defaults to the seeded survey)")
    parser.add_argument(
        "--count",
        type=int,
        default=DEFAULT_COUNT,
        help=f"Number of sample responses to add (default: {DEFAULT_COUNT})",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=2026,
        help="Random seed; also makes repeated runs idempotent (default: 2026)",
    )
    args = parser.parse_args()

    created = add_sample_responses(args.survey_id, args.count, args.seed)
    print(f"Added {created} sample response(s). Existing sample responses were skipped.")


if __name__ == "__main__":
    main()
