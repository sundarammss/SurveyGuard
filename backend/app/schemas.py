from datetime import datetime
from typing import Optional
from pydantic import BaseModel, ConfigDict, Field
from uuid import UUID


# --- Auth ---
class LoginRequest(BaseModel):
    email: str
    password: str


class UserResponse(BaseModel):
    id: int
    name: str
    email: str
    role: str
    workspace_id: Optional[int] = None
    model_config = ConfigDict(from_attributes=True)


# --- Survey ---
class SurveyCreate(BaseModel):
    title: str
    description: str = ""


class SurveyResponse(BaseModel):
    id: int
    title: str
    description: Optional[str] = None
    created_by: int
    created_at: datetime
    is_active: bool
    model_config = ConfigDict(from_attributes=True)


# --- Question ---
class QuestionCreate(BaseModel):
    text: str
    type: str = "single_select"
    options_json: Optional[str] = None
    order: int = 0
    ai_generated: Optional[bool] = False


class QuestionResponse(BaseModel):
    id: int
    survey_id: int
    text: str
    type: str
    options_json: Optional[str] = None
    order: int
    ai_generated: bool
    validation_status: str
    model_config = ConfigDict(from_attributes=True)


# --- Branch Rule ---
class BranchRuleCreate(BaseModel):
    from_question_id: int
    condition_json: dict
    to_question_id: int


class BranchRuleResponse(BaseModel):
    id: int
    survey_id: int
    from_question_id: int
    condition_json: str
    to_question_id: int
    model_config = ConfigDict(from_attributes=True)


class SurveyDetail(SurveyResponse):
    definition_fingerprint: Optional[str] = None
    questions: list[QuestionResponse] = []
    branch_rules: list[BranchRuleResponse] = []


# --- Response / Answer ---
class AnswerSubmission(BaseModel):
    question_id: int
    value: str
    answer_duration_seconds: float = 0.0


class QuestionTimingInput(BaseModel):
    question_id: int
    duration_ms: float


class ResponseSubmission(BaseModel):
    submission_id: Optional[UUID] = None
    collected_by: Optional[int] = None
    definition_fingerprint: Optional[str] = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    duration_seconds: Optional[float] = None
    gps_lat: Optional[float] = None
    gps_lng: Optional[float] = None
    answers: list[AnswerSubmission]
    # Paradata additions
    question_timings: Optional[list[QuestionTimingInput]] = None
    gps_start_lat: Optional[float] = None
    gps_start_lng: Optional[float] = None
    gps_end_lat: Optional[float] = None
    gps_end_lng: Optional[float] = None
    gps_available: Optional[bool] = None
    total_duration_ms: Optional[int] = None


class AnswerResponse(BaseModel):
    id: int
    response_id: int
    question_id: int
    value: Optional[str] = None
    answer_duration_seconds: Optional[float] = None
    question_text: Optional[str] = None
    model_config = ConfigDict(from_attributes=True)


class ResponseResponse(BaseModel):
    id: int
    survey_id: int
    enumerator_id: Optional[int] = None  # None for public-link responses
    submitted_at: datetime
    duration_seconds: Optional[float] = None
    gps_lat: Optional[float] = None
    gps_lng: Optional[float] = None
    enumerator_name: Optional[str] = None
    model_config = ConfigDict(from_attributes=True)


class ResponseDetail(ResponseResponse):
    answers: list[AnswerResponse] = []


# --- Fraud ---
class FraudScoreResponse(BaseModel):
    id: int
    response_id: int
    score: float
    features_json: Optional[str] = None
    explanation: Optional[str] = None
    status: str
    enumerator_name: Optional[str] = None
    survey_title: Optional[str] = None
    model_config = ConfigDict(from_attributes=True)


class FraudUpdateRequest(BaseModel):
    status: str


# --- AI ---
class AIGenerateRequest(BaseModel):
    topic: str
    n: int = 5
    question_type: str = "single_select"


class QuestionCandidate(BaseModel):
    text: str
    type: str
    options: Optional[list[str]] = None
    validation_status: str = "pending"
    validation_notes: Optional[str] = None


# --- AI Branch Logic Suggestion ---
class QuestionSummary(BaseModel):
    id: int
    text: str
    type: str
    options: Optional[list[str]] = None


class BranchSuggestionRequest(BaseModel):
    questions: list[QuestionSummary]


class BranchConditionSuggestion(BaseModel):
    operator: str   # equals | not_equals | contains
    value: str


class BranchSuggestion(BaseModel):
    from_question_id: int
    condition: BranchConditionSuggestion
    to_question_id: int
    rationale: str


# --- Anonymization ---
class AnonymizedRecordResponse(BaseModel):
    id: int
    response_id: int
    generalized_fields_json: Optional[str] = None
    risk_metric: Optional[float] = None
    model_config = ConfigDict(from_attributes=True)


# --- Dashboard ---
class DashboardStats(BaseModel):
    active_surveys: int
    total_responses: int
    pending_fraud_reviews: int
    last_anonymized_run: Optional[str] = None


# --- Collectors ---
class CollectorCreate(BaseModel):
    collector_type: str  # 'enumerator_app' | 'public_link'
    response_limit: Optional[int] = None
    expires_at: Optional[datetime] = None


class CollectorUpdate(BaseModel):
    status: Optional[str] = None          # 'active' | 'closed'
    response_limit: Optional[int] = None
    expires_at: Optional[datetime] = None


class CollectorOut(BaseModel):
    id: int
    survey_id: int
    collector_type: str
    status: str
    public_token: Optional[str] = None
    response_limit: Optional[int] = None
    expires_at: Optional[datetime] = None
    created_at: datetime
    created_by: int
    response_count: int = 0
    shareable_url: Optional[str] = None
    model_config = ConfigDict(from_attributes=True)


# --- Public (unauthenticated) submission ---
class PublicResponseSubmission(BaseModel):
    """Same shape as ResponseSubmission but without GPS fields being required.
    respondent_session_id: browser-generated UUID; NOT for security."""
    duration_seconds: Optional[float] = None
    answers: list[AnswerSubmission]
    question_timings: Optional[list[QuestionTimingInput]] = None
    total_duration_ms: Optional[int] = None
    respondent_session_id: Optional[str] = None
    # GPS is optional for public respondents
    gps_lat: Optional[float] = None
    gps_lng: Optional[float] = None
    gps_available: Optional[bool] = False


# --- Public survey response (returned to anonymous respondents) ---
class PublicSurveyOut(BaseModel):
    """Minimal survey structure returned to unauthenticated public respondents."""
    id: int
    title: str
    description: Optional[str] = None
    questions: list[QuestionResponse] = []
    branch_rules: list[BranchRuleResponse] = []

