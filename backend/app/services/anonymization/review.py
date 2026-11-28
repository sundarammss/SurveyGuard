from hashlib import sha256
from app.models import AnonymizedResponse, RedactionReview


def payload_hash(row):
    return sha256(row.anonymized_payload.encode()).hexdigest()


def review_summary(db, run_id):
    rows = db.query(AnonymizedResponse).filter_by(run_id=run_id).all()
    reviews = {review.row_id: review for review in db.query(RedactionReview).join(
        AnonymizedResponse, AnonymizedResponse.id == RedactionReview.row_id,
    ).filter(AnonymizedResponse.run_id == run_id)}
    pending = 0
    flagged = 0
    for row in rows:
        review = reviews.get(row.id)
        if not review or review.payload_hash != payload_hash(row):
            pending += 1
        elif review.status == 'flagged':
            flagged += 1
        elif review.status not in ('reviewed', 'excluded'):
            pending += 1
    return {'pending': pending, 'flagged': flagged, 'complete': bool(rows) and not pending and not flagged}
