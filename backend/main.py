from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
import uvicorn
from sqlalchemy import text

from app.config import get_settings
from app.database import engine
from app.routers import auth, surveys, ai, responses, fraud, anonymization, analytics, datasets
from app.routers import collectors as collectors_router
from app.routers import public_survey as public_survey_router
from app.routers import workspaces, redaction_review, synthetic


app = FastAPI(title="SurveyGuard API")

settings = get_settings()

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(surveys.router)
app.include_router(ai.router)
app.include_router(responses.router)
app.include_router(fraud.router)
app.include_router(anonymization.router)
app.include_router(analytics.router)
app.include_router(datasets.router)
app.include_router(datasets.alias_router)
app.include_router(collectors_router.router)
app.include_router(public_survey_router.router)
app.include_router(workspaces.router)
app.include_router(redaction_review.router)
app.include_router(synthetic.router)

@app.get("/")
def read_root():
    return {"message": "SurveyGuard API is running"}

@app.get("/ready")
def readiness():
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Database unavailable") from exc
    return {"status": "ready"}


if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
