from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import uvicorn

from app.config import get_settings
from app.database import engine, Base
from app.routers import auth, surveys, ai, responses, fraud, anonymization, analytics, datasets

@asynccontextmanager
async def lifespan(app: FastAPI):
    # For prototype convenience, create all tables on startup
    Base.metadata.create_all(bind=engine)
    yield

app = FastAPI(title="SurveyGuard API", lifespan=lifespan)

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

@app.get("/")
def read_root():
    return {"message": "SurveyGuard API is running"}

if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
