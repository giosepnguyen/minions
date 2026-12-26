"""
HealthGuide FastAPI backend.

This file keeps the existing API routes and mock Health Check flow.
It does not create or migrate database tables. Chat persistence and the
Hybrid Context Manager can be added in a later, schema-aware change.
"""

import json
import re
import unicodedata
from pathlib import Path
from typing import Any, Dict, List, Optional
import base64
import binascii
from datetime import datetime, timezone

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy import func, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from typing import Optional

from database import engine, get_db
import models
from services.gemini_service import generate_healthguide_response
from services.candidate_disease_service import (
    build_candidate_diseases,
    get_mapping_coverage,
)
from services.evidence_service import (
    get_evidence_by_symptom,
    get_evidence_by_disease_symptom,
)
from services.auth_service import (
    create_access_token,
    get_current_user,
    hash_password,
    token_ttl_days,
    verify_password,
)

# =========================================================
# 1. APP CONFIGURATION
# =========================================================

app = FastAPI(
    title="HealthGuide API",
    version="1.0.0",
    description="Backend API for HealthGuide.",
)

MOCK_DATA_DIR = Path(__file__).resolve().parent / "mock_data"


def load_mock_json(filename: str) -> Dict[str, Any]:
    """Load a JSON file from backend/mock_data."""
    file_path = MOCK_DATA_DIR / filename

    try:
        with file_path.open("r", encoding="utf-8") as file:
            data = json.load(file)
    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Mock JSON file not found: {filename}",
        ) from exc
    except json.JSONDecodeError as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Mock JSON file is invalid: {filename}",
        ) from exc

    if not isinstance(data, dict):
        raise HTTPException(
            status_code=500,
            detail=f"Mock JSON must contain an object: {filename}",
        )

    return data


# =========================================================
# 2. REQUEST / RESPONSE SCHEMAS
# =========================================================

class EvidenceUpdate(BaseModel):
    title: Optional[str] = None
    organization: Optional[str] = None
    url: Optional[str] = None
    publication_year: Optional[int] = None
    evidence_type: Optional[str] = None
    verification_status: Optional[str] = None
    notes: Optional[str] = None

class UserContext(BaseModel):
    userId: str
    age: Optional[int] = None
    gender: Optional[str] = None
    primarySymptoms: List[str] = Field(default_factory=list)
    patientLocation: Optional[Dict[str, Any]] = None


class ConversationMessage(BaseModel):
    role: str
    content: str
    timestamp: Optional[str] = None

class AssessmentImage(BaseModel):
    imageBase64: str
    mimeType: str


class AIAssessmentInput(BaseModel):
    sessionId: str
    userContext: UserContext
    conversationHistory: List[ConversationMessage] = Field(
        default_factory=list
    )
    image: Optional[AssessmentImage] = None


class Question(BaseModel):
    id: str
    prompt: str
    inputType: str
    options: Optional[List[str]] = None

class SupportingFactor(BaseModel):
    symptomId: int
    symptomName: str
    evidence: Optional[str] = None


class PossibleCondition(BaseModel):
    diseaseId: int
    diseaseName: str
    diseaseNameVi: Optional[str] = None
    description: Optional[str] = None
    supportingFactors: List[SupportingFactor] = Field(
        default_factory=list
    )


class EmergencyFacility(BaseModel):
    name: str
    address: str
    phone: str
    distanceKm: float

class AssessmentResult(BaseModel):
    triageLevel: Optional[str] = None
    possibleConditions: List[PossibleCondition] = Field(
        default_factory=list
    )
    explanation: Optional[str] = None
    recommendations: List[str] = Field(
        default_factory=list
    )
    warningSigns: List[str] = Field(
        default_factory=list
    )
    emergencyFacilities: List[EmergencyFacility] = Field(
        default_factory=list
    )
    jsonAction: Optional[Dict[str, Any]] = None

class NextAction(BaseModel):
    type: str
    question: Optional[Question] = None
    assessmentResult: Optional[AssessmentResult] = None

class Question(BaseModel):
    id: str
    prompt: str
    inputType: str
    options: Optional[List[str]] = None



class AIAssessmentOutput(BaseModel):
    sessionId: str
    status: str
    confidenceScore: float
    nextAction: NextAction


# =========================================================
# 3. ASSESSMENT QUESTION DEFINITIONS
# =========================================================

DURATION_QUESTION = {
    "id": "q_duration",
    "prompt": "Bạn đã có các triệu chứng này bao lâu rồi?",
    "inputType": "SINGLE_CHOICE",
    "options": [
        "Dưới 24 giờ",
        "1–3 ngày",
        "4–7 ngày",
        "Hơn 1 tuần",
    ],
}

SEVERITY_QUESTION = {
    "id": "q_severity",
    "prompt": "Mức độ triệu chứng của bạn như thế nào?",
    "inputType": "SINGLE_CHOICE",
    "options": [
        "Nhẹ",
        "Vừa",
        "Nặng",
    ],
}

ASSOCIATED_SYMPTOMS_QUESTION = {
    "id": "q_associated_symptoms",
    "prompt": "Bạn có triệu chứng nào đi kèm không?",
    "inputType": "SINGLE_CHOICE",
    "options": [
        "Có sốt",
        "Có mệt",
        "Có buồn nôn",
        "Có nhiều triệu chứng trên",
        "Không có triệu chứng nào trên",
    ],
}

ASSESSMENT_QUESTIONS = [
    DURATION_QUESTION,
    SEVERITY_QUESTION,
    ASSOCIATED_SYMPTOMS_QUESTION,
]


# =========================================================
# 4. COMMON RESPONSE HELPERS
# =========================================================

def normalize_ai_question(raw_question: Any) -> Dict[str, Any]:
    """Chuẩn hóa câu hỏi Gemini thành object câu hỏi mà frontend đọc được."""

    prompt = ""
    raw_options = []
    selection_type = "multiple"

    if isinstance(raw_question, dict):
        prompt = str(
            raw_question.get("question")
            or raw_question.get("prompt")
            or ""
        ).strip()
        raw_options = (
            raw_question.get("options")
            or raw_question.get("choices")
            or raw_question.get("answer_options")
            or []
        )
        selection = str(
            raw_question.get("selection_type")
            or raw_question.get("selectionType")
            or ""
        ).strip().casefold()
        if selection in {"single", "one", "single_choice"}:
            selection_type = "single"
    else:
        prompt = str(raw_question or "").strip()

    options: List[str] = []

    if isinstance(raw_options, list):
        for item in raw_options:
            if isinstance(item, dict):
                label = (
                    item.get("label")
                    or item.get("text")
                    or item.get("value")
                    or ""
                )
            else:
                label = item
            label = str(label or "").strip()
            if not label:
                continue
            if label.casefold() in {value.casefold() for value in options}:
                continue
            options.append(label)
            if len(options) >= 5:
                break

    if len(options) < 2:
        options = []

    return {
        "id": "q_gemini",
        "prompt": prompt,
        "inputType": (
            "SINGLE_CHOICE"
            if selection_type == "single"
            else "MULTIPLE_CHOICE"
        ),
        "options": options or None,
    }


def question_response(
    session_id: str,
    question: Dict[str, Any],
    confidence: float = 0.45,
) -> Dict[str, Any]:
    return {
        "sessionId": session_id,
        "status": "NEEDS_CLARIFICATION",
        "confidenceScore": confidence,
        "nextAction": {
            "type": "QUESTION",
            "question": question,
            "assessmentResult": None,
        },
    }


# Nguồn tham khảo cố định. Không lấy nguồn do AI sinh ra để tránh
# đường dẫn không tồn tại.
REFERENCE_SOURCES = [
    {
        "name": "Tổ chức Y tế Thế giới (WHO)",
        "url": "https://www.who.int/",
    },
    {
        "name": "Bộ Y tế Việt Nam",
        "url": "https://moh.gov.vn/",
    },
    {
        "name": "MedlinePlus - Thư viện Y khoa Quốc gia Hoa Kỳ",
        "url": "https://medlineplus.gov/",
    },
]


def as_text_list(value: Any, limit: int = 8) -> List[str]:
    """Đưa một trường của Gemini về danh sách chuỗi sạch, không trùng."""

    if isinstance(value, str):
        value = [value]

    if not isinstance(value, list):
        return []

    items: List[str] = []

    for item in value:
        if not isinstance(item, str):
            continue

        text = item.strip()

        if text and text not in items:
            items.append(text)

        if len(items) >= limit:
            break

    return items


def build_json_action(
    triage_level: str,
    assessment: Dict[str, Any],
) -> Dict[str, Any]:
    """Gộp đề xuất xử lý, mức độ ưu tiên và nguồn tham khảo."""

    return {
        "triage_level": triage_level,
        "should_do": as_text_list(
            assessment.get("should_do") or assessment.get("next_steps")
        ),
        "should_avoid": as_text_list(assessment.get("should_avoid")),
        "warning_signs": as_text_list(
            assessment.get("warning_signs")
            or assessment.get("warningSigns")
        ),
        "when_to_seek_emergency_care": as_text_list(
            assessment.get("when_to_seek_emergency_care")
        ),
        "sources": [dict(item) for item in REFERENCE_SOURCES],
    }


def completed_response(
    session_id: str,
    answers: Dict[str, str],
) -> Dict[str, Any]:
    """
    Return the existing mock completion payload.

    This is demonstration data, not a real medical diagnosis or validated
    clinical triage result.
    """
    mock = load_mock_json("mock_completed.json")
    assessment = mock.get("assessment_result", {})

    suspected_condition = assessment.get("suspected_condition")
    reasoning = assessment.get("reasoning")
    disease_overview = assessment.get("disease_overview")
    next_steps = assessment.get("next_steps") or []

    supporting_factors = []
    if disease_overview:
        supporting_factors.append(str(disease_overview))

    for question in ASSESSMENT_QUESTIONS:
        question_id = question["id"]
        if question_id in answers:
            supporting_factors.append(
                f'{question["prompt"]} {answers[question_id]}'
            )

    return {
        "sessionId": session_id,
        "status": "COMPLETED",
        "confidenceScore": 0.60,
        "nextAction": {
            "type": "RESULT",
            "question": None,
            "assessmentResult": {
                "triageLevel": "MEDIUM",
                "possibleConditions": (
                    [suspected_condition] if suspected_condition else []
                ),
                "explanation": reasoning,
                "supportingFactors": supporting_factors,
                "recommendations": next_steps,
                "warningSigns": [],
                "emergencyFacilities": [],
                "jsonAction": build_json_action(
                    "MEDIUM",
                    {"next_steps": next_steps},
                ),
            },
        },
    }


def emergency_response(session_id: str) -> Dict[str, Any]:
    """
    Return the project's existing mock emergency response.

    The keyword check that leads here is only a simple demo rule. It must not
    be treated as a clinically validated emergency detector.
    """
    mock = load_mock_json("mock_emergency.json")

    emergency_message = mock.get(
        "emergency_message",
        "Bạn có dấu hiệu cần được hỗ trợ y tế khẩn cấp.",
    )
    recommended_action = mock.get("recommended_action", "")

    emergency_facilities = []
    for facility in mock.get("emergency_facilities", []):
        distance_text = str(facility.get("distance", "0"))
        match = re.search(r"([0-9]+(?:\.[0-9]+)?)", distance_text)
        distance_km = float(match.group(1)) if match else 0.0

        emergency_facilities.append({
            "name": facility.get("name", ""),
            "address": facility.get("address", ""),
            "phone": facility.get("phone", ""),
            "distanceKm": distance_km,
        })

    return {
        "sessionId": session_id,
        "status": "EMERGENCY_REDIRECTIONS",
        "confidenceScore": 1.0,
        "nextAction": {
            "type": "REDIRECT",
            "question": None,
            "assessmentResult": {
                "triageLevel": "CRITICAL",
                "possibleConditions": [],
                "explanation": emergency_message,
                "supportingFactors": [],
                "recommendations": (
                    [recommended_action] if recommended_action else []
                ),
                "warningSigns": [],
                "emergencyFacilities": emergency_facilities,
                "jsonAction": build_json_action(
                    "CRITICAL",
                    {"should_do": [recommended_action]},
                ),
            },
        },
    }


# =========================================================
# 5. DATABASE / SYMPTOM HELPERS
# =========================================================

def get_symptoms_by_ids(
    db: Session,
    symptom_ids: List[str],
) -> List[models.Symptoms]:
    """
    Find symptoms by either:
      - symptoms.id (database primary key), or
      - symptom_data["symptom_id"] (dataset identifier).

    Frontend should send one of these identifiers. A body-region label is not
    automatically assumed to be a symptom ID.
    """
    normalized_ids = {
        str(value).strip()
        for value in symptom_ids
        if value is not None and str(value).strip()
    }

    if not normalized_ids:
        return []

    all_symptoms = db.query(models.Symptoms).all()
    selected = []

    for symptom in all_symptoms:
        symptom_data = symptom.symptom_data or {}

        database_id = str(symptom.id)
        dataset_id = symptom_data.get("symptom_id")
        dataset_id = str(dataset_id).strip() if dataset_id is not None else ""

        if database_id in normalized_ids or dataset_id in normalized_ids:
            selected.append(symptom)

    return selected


def build_symptom_context(
    symptoms: List[models.Symptoms],
) -> Dict[str, List[Dict[str, Any]]]:
    """
    Convert symptom rows into the clinical_context and metadata structures
    already expected by the project's mock assessment logic.
    """
    clinical_context = []
    metadata = []

    for symptom in symptoms:
        data = symptom.symptom_data or {}
        severity_question = data.get("severity_question") or {}

        severity_variants = []
        for variant in data.get("severity_variants") or []:
            clinical = variant.get("clinical") or {}
            severity_variants.append({
                "severity": variant.get("severity"),
                "clinical": clinical,
            })

        clinical_context.append({
            "symptom_id": data.get("symptom_id"),
            "name": symptom.name,
            "name_vi": symptom.name_vi,
            "standard_name": data.get("standard_name"),
            "common_name_vi": data.get("common_name_vi"),
            "body_region": data.get("body_region"),
            "question": data.get("question"),
            "severity_question": {
                "text_vi": severity_question.get("text_vi"),
                "allow_other": severity_question.get("allow_other"),
                "answer_type": severity_question.get("answer_type"),
                "other_label_vi": severity_question.get("other_label_vi"),
                "answer_options": [
                    {
                        "value": option.get("value"),
                        "label_vi": option.get("label_vi"),
                    }
                    for option in severity_question.get("answer_options") or []
                ],
            },
            "severity_variants": severity_variants,
        })

        symptom_metadata = {
            "symptom_id": data.get("symptom_id"),
            "source_pending": data.get("source_pending"),
            "image": data.get("image"),
            "severity_question_metadata": {
                "answer_options": [],
            },
            "severity_metadata": [],
        }

        for option in severity_question.get("answer_options") or []:
            symptom_metadata["severity_question_metadata"][
                "answer_options"
            ].append({
                "value": option.get("value"),
                "related_disease_ids": (
                    option.get("related_disease_ids") or []
                ),
            })

        for variant in data.get("severity_variants") or []:
            clinical = variant.get("clinical") or {}
            evidence_ids = []
            source_status = []

            for factor in clinical.get("relieving_factors") or []:
                evidence_ids.extend(factor.get("evidence_id") or [])
                source_status.append({
                    "type": factor.get("type"),
                    "level": factor.get("level"),
                    "source_pending": factor.get("source_pending"),
                })

            symptom_metadata["severity_metadata"].append({
                "severity": variant.get("severity"),
                "evidence_id": list(dict.fromkeys(evidence_ids)),
                "source_status": source_status,
            })

        metadata.append(symptom_metadata)

    return {
        "clinical_context": clinical_context,
        "metadata": metadata,
    }


# =========================================================
# 6. CONVERSATION HISTORY HELPERS
# =========================================================

def identify_question(prompt: str) -> Optional[int]:
    """Return the index of a known assessment question, if matched."""
    normalized_prompt = " ".join((prompt or "").strip().lower().split())

    for index, question in enumerate(ASSESSMENT_QUESTIONS):
        expected = " ".join(question["prompt"].strip().lower().split())
        if expected and expected in normalized_prompt:
            return index

    return None


def collect_question_answers(
    history: List[ConversationMessage],
) -> Dict[str, str]:
    """
    Match each known assistant question with the next non-empty user message
    before the next assistant message.
    """
    answers: Dict[str, str] = {}

    for index, message in enumerate(history):
        if message.role.lower() != "assistant":
            continue

        question_index = identify_question(message.content)
        if question_index is None:
            continue

        question_id = ASSESSMENT_QUESTIONS[question_index]["id"]

        for next_message in history[index + 1:]:
            role = next_message.role.lower()

            if role == "assistant":
                break

            if role == "user" and next_message.content.strip():
                answers[question_id] = next_message.content.strip()
                break

    return answers


def get_latest_assistant_question_index(
    history: List[ConversationMessage],
) -> Optional[int]:
    """Find the latest assistant message that matches a known question."""
    for message in reversed(history):
        if message.role.lower() != "assistant":
            continue

        question_index = identify_question(message.content)
        if question_index is not None:
            return question_index

    return None


def persist_conversation_history(
    db: Session,
    session_id: str,
    history: List[ConversationMessage],
) -> int:
    """
    Persist completed assistant-question/user-answer pairs for known
    assessment questions.

    The Frontend sends the full conversation history on every request, so
    existing (session_id, question, answer) pairs are checked before insert
    to prevent ordinary repeated requests from creating duplicate rows.
    """
    completed_pairs = []

    for index, message in enumerate(history):
        if message.role.lower() != "assistant":
            continue

        if identify_question(message.content) is None:
            continue

        question = message.content.strip()
        answer = None

        for next_message in history[index + 1:]:
            role = next_message.role.lower()

            if role == "assistant":
                break

            if role == "user" and next_message.content.strip():
                answer = next_message.content.strip()
                break

        if answer:
            completed_pairs.append((question, answer))

    if not completed_pairs:
        return 0

    try:
        existing_rows = (
            db.query(models.ChatHistory.question, models.ChatHistory.answer)
            .filter(models.ChatHistory.session_id == session_id)
            .all()
        )

        def normalize_pair(question: str, answer: str):
            normalized_question = " ".join((question or "").split()).casefold()
            normalized_answer = " ".join((answer or "").split()).casefold()
            return normalized_question, normalized_answer

        existing_pairs = {
            normalize_pair(question, answer)
            for question, answer in existing_rows
        }

        inserted_count = 0

        for question, answer in completed_pairs:
            pair_key = normalize_pair(question, answer)

            if pair_key in existing_pairs:
                continue

            db.add(
                models.ChatHistory(
                    session_id=session_id,
                    question=question,
                    answer=answer,
                )
            )
            existing_pairs.add(pair_key)
            inserted_count += 1

        if inserted_count:
            db.commit()

        return inserted_count

    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Could not save conversation history.",
        ) from exc


# =========================================================
# 7. MOCK ASSESSMENT ENGINE
# =========================================================

def mock_ai_assessment(
    data: AIAssessmentInput,
    clinical_context: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """
    Run the existing question-based mock assessment.

    This function is deliberately isolated from the API route so a future
    Gemini/AI service can replace it without changing the route contract.
    """
    session_id = data.sessionId
    history = data.conversationHistory
    clinical_context = clinical_context or []

    # Existing test hooks used to verify API error handling.
    if session_id == "TEST_AI_SERVICE_ERROR":
        raise HTTPException(
            status_code=503,
            detail={
                "code": "AI_SERVICE_ERROR",
                "message": "AI service is temporarily unavailable",
            },
        )

    if session_id == "TEST_INTERNAL_ERROR":
        raise HTTPException(
            status_code=500,
            detail={
                "code": "INTERNAL_ERROR",
                "message": "An unexpected error occurred",
            },
        )

    # Simple demonstration-only emergency keyword screening.
    emergency_keywords = [
        "severe chest pain",
        "chest pain",
        "difficulty breathing",
        "breathing difficulty",
        "shortness of breath",
        "loss of consciousness",
        "đau ngực dữ dội",
        "đau ngực nghiêm trọng",
        "khó thở nghiêm trọng",
        "khó thở dữ dội",
        "không thở được",
        "mất ý thức",
        "bất tỉnh",
    ]

    user_messages = [
        message.content.strip()
        for message in history
        if message.role.lower() == "user" and message.content.strip()
    ]
    user_text = " ".join(user_messages).lower()

    symptom_names = [
        str(symptom.get("name") or "").strip().lower()
        for symptom in clinical_context
    ]

    has_emergency_keyword = any(
        keyword in user_text
        or any(keyword in symptom_name for symptom_name in symptom_names)
        for keyword in emergency_keywords
    )

    if has_emergency_keyword:
        return emergency_response(session_id)

    answers = collect_question_answers(history)
    latest_question_index = get_latest_assistant_question_index(history)

    # If no recognized question has been sent yet, ask the first unanswered
    # question. This also handles an empty conversation history on first call.
    if latest_question_index is None:
        for index, question in enumerate(ASSESSMENT_QUESTIONS):
            if question["id"] not in answers:
                return question_response(
                    session_id,
                    question,
                    min(0.45 + 0.05 * index, 0.60),
                )

        return completed_response(session_id, answers)

    latest_question = ASSESSMENT_QUESTIONS[latest_question_index]

    # If the latest question has not yet received a user answer, repeat it.
    latest_question_has_answer = (
        latest_question["id"] in answers
    )
    if not latest_question_has_answer:
        return question_response(
            session_id,
            latest_question,
            min(0.45 + 0.05 * latest_question_index, 0.60),
        )

    # Ask the first unanswered question after the latest known question.
    for index in range(latest_question_index + 1, len(ASSESSMENT_QUESTIONS)):
        question = ASSESSMENT_QUESTIONS[index]
        if question["id"] not in answers:
            return question_response(
                session_id,
                question,
                min(0.45 + 0.05 * index, 0.60),
            )

    # Only complete when every configured question has a collected answer.
    required_question_ids = {
        question["id"] for question in ASSESSMENT_QUESTIONS
    }
    if required_question_ids.issubset(answers.keys()):
        return completed_response(session_id, answers)

    # Defensive fallback: ask the first missing question.
    for index, question in enumerate(ASSESSMENT_QUESTIONS):
        if question["id"] not in answers:
            return question_response(
                session_id,
                question,
                min(0.45 + 0.05 * index, 0.60),
            )

    return question_response(session_id, DURATION_QUESTION)


# =========================================================
# 8. HEALTH CHECK API ROUTES
# =========================================================

@app.post(
    "/mock-ai/assessment",
    response_model=AIAssessmentOutput,
)
def evaluate_mock_assessment(
    data: AIAssessmentInput,
    db: Session = Depends(get_db),
):
    """Run the mock assessment endpoint."""
    symptom_ids = data.userContext.primarySymptoms
    selected_symptoms = get_symptoms_by_ids(db, symptom_ids)
    symptom_context = build_symptom_context(selected_symptoms)

    result = mock_ai_assessment(
        data,
        symptom_context["clinical_context"],
    )
    persist_conversation_history(db, data.sessionId, data.conversationHistory)
    return result



def convert_gemini_response(
    session_id: str,
    ai_result: dict,
    candidate_diseases: list,
) -> dict:

    status = ai_result.get("status")

    urgency_map = {
        "Low": "LOW",
        "Moderate": "MEDIUM",
        "High": "HIGH",
        "Emergency": "CRITICAL",
    }

    urgency = urgency_map.get(
        ai_result.get("urgency_level"),
        "MEDIUM",
    )

    # ==========================================
    # 1. IN PROGRESS
    # ==========================================

    if status == "IN_PROGRESS":
        questions = ai_result.get("follow_up_questions", [])

        if not isinstance(questions, list) or not questions:
            raise HTTPException(
                status_code=502,
                detail="Gemini không trả về câu hỏi hợp lệ.",
            )

        question = normalize_ai_question(questions[0])

        if not question["prompt"]:
            raise HTTPException(
                status_code=502,
                detail="Câu hỏi Gemini bị trống.",
            )

        return {
            "sessionId": session_id,
            "status": "NEEDS_CLARIFICATION",
            "confidenceScore": 0.0,
            "nextAction": {
                "type": "QUESTION",
                "question": question,
                "assessmentResult": None,
            },
        }

    # ==========================================
    # 2. COMPLETED
    # ==========================================

    if status == "COMPLETED":

        assessment = ai_result.get("assessment_result", {})

        if not isinstance(assessment, dict):
            raise HTTPException(
                status_code=502,
                detail="Gemini trả về assessment_result không hợp lệ.",
            )

        # Chỉ sử dụng candidate hợp lệ từ database.
        candidate_by_name = {
            item["disease_name"].strip().casefold(): item
            for item in candidate_diseases
            if isinstance(item, dict)
            and isinstance(item.get("disease_name"), str)
            and item.get("disease_name").strip()
            and item.get("disease_id") is not None
        }

        suspected = assessment.get("suspected_condition", [])

        if not isinstance(suspected, list):
            suspected = []

        # Tên bệnh tiếng Việt để hiển thị (Gemini trả về cùng thứ tự).
        suspected_vi = assessment.get("suspected_condition_vi", [])

        if not isinstance(suspected_vi, list):
            suspected_vi = []

        possible_conditions = []

        for disease_index, disease_name in enumerate(suspected):

            if not isinstance(disease_name, str):
                continue

            disease_name = disease_name.strip()

            candidate = candidate_by_name.get(
                disease_name.strip().casefold()
            )
            # Không cho phép Gemini tự thêm bệnh.
            if candidate is None:
                continue

            matched_symptoms = candidate.get(
                "matched_symptoms", []
            )

            mapping_evidence = candidate.get(
                "mapping_evidence", []
            )

            if not isinstance(matched_symptoms, list):
                matched_symptoms = []

            if not isinstance(mapping_evidence, list):
                mapping_evidence = []

            evidence_by_symptom = {
                item.get("symptom_id"): item
                for item in mapping_evidence
                if isinstance(item, dict)
            }

            supporting_factors = []

            for symptom in matched_symptoms:

                if not isinstance(symptom, dict):
                    continue

                symptom_id = symptom.get("symptom_id")

                if symptom_id is None:
                    continue

                mapping = evidence_by_symptom.get(symptom_id, {})

                mapping_status = mapping.get("status")

                # Bỏ mapping không dùng được. Dữ liệu hiện chỉ có
                # mapping "draft", nên vẫn dùng được nhưng phải nói rõ.
                if mapping_status not in ("verified", "draft"):
                    continue

                symptom_label = (
                    symptom.get("symptom_name_vi")
                    or symptom.get("symptom_name")
                    or "Triệu chứng chưa rõ tên"
                )

                # Chỉ hiển thị tên triệu chứng khớp. Không hiển thị
                # nhãn kỹ thuật (mức hỗ trợ, trạng thái ánh xạ).
                supporting_factors.append({
                    "symptomId": symptom_id,
                    "symptomName": symptom_label,
                })

            disease_name_vi = None

            if disease_index < len(suspected_vi):
                candidate_vi = suspected_vi[disease_index]

                if isinstance(candidate_vi, str) and candidate_vi.strip():
                    disease_name_vi = candidate_vi.strip()

            possible_conditions.append({
                "diseaseId": candidate["disease_id"],
                "diseaseName": candidate["disease_name"],
                "diseaseNameVi": disease_name_vi,
                "description": candidate.get("description"),
                "supportingFactors": supporting_factors,
            })

            if len(possible_conditions) >= 2:
                break

        explanation_parts = [
            assessment.get("reasoning", ""),
            assessment.get("disease_overview", ""),
            assessment.get("uncertainty_disclaimer", ""),
        ]

        explanation = "\n\n".join(
            str(part).strip()
            for part in explanation_parts
            if isinstance(part, str) and part.strip()
        )

        next_steps = assessment.get("next_steps", [])

        if isinstance(next_steps, str):
            next_steps = [next_steps]

        if not isinstance(next_steps, list):
            next_steps = []

        next_steps = [
            item.strip()
            for item in next_steps
            if isinstance(item, str) and item.strip()
        ]

        return {
            "sessionId": session_id,
            "status": "COMPLETED",
            "confidenceScore": 0.0,
            "nextAction": {
                "type": "RESULT",
                "question": None,
                "assessmentResult": {
                    "triageLevel": urgency,
                    "possibleConditions": possible_conditions,
                    "explanation": explanation,
                    "recommendations": next_steps,
                    "warningSigns": [],
                    "emergencyFacilities": [],
                    "jsonAction": build_json_action(
                        urgency,
                        assessment,
                    ),
                },
            },
        }

    # ==========================================
    # 3. EMERGENCY OVERRIDE
    # ==========================================

    if status == "EMERGENCY_OVERRIDE":

        recommended_action = ai_result.get(
            "recommended_action", ""
        )

        recommendations = (
            [recommended_action]
            if isinstance(recommended_action, str)
            and recommended_action.strip()
            else []
        )

        return {
            "sessionId": session_id,
            "status": "EMERGENCY_REDIRECTIONS",
            "confidenceScore": 0.0,
            "nextAction": {
                "type": "RESULT",
                "question": None,
                "assessmentResult": {
                    "triageLevel": "CRITICAL",
                    "possibleConditions": [],
                    "explanation": ai_result.get(
                        "emergency_message", ""
                    ),
                    "recommendations": recommendations,
                    "warningSigns": [],
                    "emergencyFacilities": [],
                    "jsonAction": build_json_action(
                        "CRITICAL",
                        {
                            "should_do": recommendations,
                            "should_avoid": ai_result.get("should_avoid"),
                            "warning_signs": ai_result.get("warning_signs"),
                            "when_to_seek_emergency_care": ai_result.get(
                                "when_to_seek_emergency_care"
                            ),
                        },
                    ),
                },
            },
        }

    raise HTTPException(
        status_code=502,
        detail="Gemini trả về status không được hỗ trợ.",
    )

    status = ai_result.get("status")

    urgency_map = {
        "Low": "LOW",
        "Moderate": "MEDIUM",
        "High": "HIGH",
        "Emergency": "CRITICAL",
    }

    urgency = urgency_map.get(
        ai_result.get("urgency_level"),
        "MEDIUM",
    )

    if status == "IN_PROGRESS":
        questions = ai_result.get("follow_up_questions", [])

        if not isinstance(questions, list) or not questions:
            raise HTTPException(
                status_code=502,
                detail="Gemini không trả về câu hỏi hợp lệ.",
            )

        question = normalize_ai_question(questions[0])

        if not question["prompt"]:
            raise HTTPException(
                status_code=502,
                detail="Câu hỏi Gemini bị trống.",
            )

        return {
            "sessionId": session_id,
            "status": "NEEDS_CLARIFICATION",
            "confidenceScore": 0.0,
            "nextAction": {
                "type": "QUESTION",
                "question": question,
                "assessmentResult": None,
            },
        }

    if status == "COMPLETED":
        assessment = ai_result.get("assessment_result", {})

        if not isinstance(assessment, dict):
            raise HTTPException(
                status_code=502,
                detail="Gemini trả về assessment_result không hợp lệ.",
            )

        allowed_names = {
            item["disease_name"]
            for item in candidate_diseases
        }

        suspected = assessment.get("suspected_condition", [])

        if not isinstance(suspected, list):
            suspected = []

        suspected = [
            name for name in suspected
            if isinstance(name, str) and name in allowed_names
        ][:2]

        explanation_parts = [
            assessment.get("reasoning", ""),
            assessment.get("disease_overview", ""),
            assessment.get("uncertainty_disclaimer", ""),
        ]

        explanation = "\n\n".join(
            str(part).strip()
            for part in explanation_parts
            if part
        )

        next_steps = assessment.get("next_steps", [])

        if isinstance(next_steps, str):
            next_steps = [next_steps]

        if not isinstance(next_steps, list):
            next_steps = []

        return {
            "sessionId": session_id,
            "status": "COMPLETED",
            "confidenceScore": 0.0,
            "nextAction": {
                "type": "RESULT",
                "question": None,
                "assessmentResult": {
                    "triageLevel": urgency,
                    "possibleConditions": suspected,
                    "explanation": explanation,
                    "supportingFactors": [],
                    "recommendations": next_steps,
                    "warningSigns": [],
                    "emergencyFacilities": [],
                    "jsonAction": build_json_action(
                        urgency,
                        assessment,
                    ),
                },
            },
        }

    if status == "EMERGENCY_OVERRIDE":
        return {
            "sessionId": session_id,
            "status": "EMERGENCY_REDIRECTIONS",
            "confidenceScore": 0.0,
            "nextAction": {
                "type": "RESULT",
                "question": None,
                "assessmentResult": {
                    "triageLevel": "CRITICAL",
                    "possibleConditions": [],
                    "explanation": ai_result.get(
                        "emergency_message", ""
                    ),
                    "supportingFactors": [],
                    "recommendations": [
                        ai_result.get("recommended_action", "")
                    ],
                    "warningSigns": [],
                    "emergencyFacilities": [],
                    "jsonAction": build_json_action(
                        "CRITICAL",
                        {
                            "should_do": [
                                ai_result.get("recommended_action", "")
                            ],
                            "should_avoid": ai_result.get("should_avoid"),
                            "warning_signs": ai_result.get("warning_signs"),
                            "when_to_seek_emergency_care": ai_result.get(
                                "when_to_seek_emergency_care"
                            ),
                        },
                    ),
                },
            },
        }

    raise HTTPException(
        status_code=502,
        detail="Gemini trả về status không được hỗ trợ.",
    )

def extract_confirmed_symptoms(
    db: Session,
    conversation_history: List[ConversationMessage],
    primary_symptoms: Optional[List[str]] = None,
) -> List[models.Symptoms]:
    """
    Resolve explicitly selected symptom IDs/codes and symptom mentions
    in user messages to rows in the symptoms table.

    This is deterministic text matching, not clinical NLP. Negated or
    historical mentions are excluded by the existing mention matcher.
    """
    selected_by_id: Dict[int, models.Symptoms] = {}

    # 1. Resolve symptoms explicitly selected by the frontend.
    # Accepts symptoms.id or symptom_data["symptom_id"] (e.g. SYM_001).
    for symptom in get_symptoms_by_ids(db, primary_symptoms or []):
        selected_by_id[symptom.id] = symptom

    # 2. Match only user-authored conversation messages.
    user_text = " ".join(
        message.content.strip()
        for message in conversation_history
        if message.role.lower() == "user"
        and message.content
        and message.content.strip()
    )

    if user_text:
        symptom_rows = db.query(models.Symptoms).all()
        normalized_text = _normalize_medical_text(user_text)
        mentions = _extract_symptom_mentions(
            normalized_text,
            symptom_rows,
        )

        for symptom_id, entry in mentions.items():
            symptom = entry["symptom"]
            selected_by_id[symptom_id] = symptom

    return sorted(
        selected_by_id.values(),
        key=lambda symptom: symptom.id,
    )

@app.post(
    "/api/v1/assessment/evaluate",
    response_model=AIAssessmentOutput,
)

def evaluate_health_assessment(
    data: AIAssessmentInput,
    db: Session = Depends(get_db),
):
    """
    Main Health Check endpoint using Gemini.
    """

    selected_symptoms = extract_confirmed_symptoms(
        db,
        data.conversationHistory,
        data.userContext.primarySymptoms,
    )

    print("\n========== SELECTED SYMPTOMS ==========")
    for symptom in selected_symptoms:
        print({
            "id": symptom.id,
            "name": symptom.name,
            "name_vi": symptom.name_vi,
        })

    symptom_context = build_symptom_context(selected_symptoms)

    gemini_input = build_gemini_input(
        data,
        selected_symptoms,
        symptom_context,
        db,
    )

    print("\n========== IMAGE DEBUG ==========")

    if data.image:
        print("IMAGE PROVIDED: True")
        print("IMAGE MIME TYPE:", data.image.mimeType)
        print(
            "IMAGE SIZE:",
            len(gemini_input.get("_image_bytes", b"")),
            "bytes"
        )
    else:
        print("IMAGE PROVIDED: False")

    print("=================================\n")

    candidate_diseases = gemini_input["candidate_diseases_db"]

    print("\n========== DATABASE CANDIDATES ==========")
    print("TOTAL CANDIDATES:", len(candidate_diseases))

    for candidate in candidate_diseases:
        print({
            "disease_id": candidate.get("disease_id"),
            "disease_name": candidate.get("disease_name"),
            "match_count": candidate.get("match_count"),
            "matched_symptoms": candidate.get("matched_symptoms"),
            "mapping_evidence": candidate.get("mapping_evidence"),
        })

    print("========================================\n")

    try:
        print("\n========== GEMINI INPUT DEBUG ==========")

        print("SELECTED SYMPTOMS:")
        print(gemini_input["selected_symptoms"])

        print("\nCANDIDATE DISEASES:")
        print(gemini_input["candidate_diseases_db"])

        print("\nCONVERSATION HISTORY:")
        for message in gemini_input["conversation_history"]:
            print(message)

        print("\n========================================")

        ai_result = generate_healthguide_response(gemini_input)

        print("\n========== GEMINI RAW RESPONSE ==========")
        print(ai_result)

    # Các dòng xử lý kết quả hiện tại giữ nguyên

    except Exception as exc:
        import traceback
        traceback.print_exc()

        raise HTTPException(
            status_code=503,
            detail="AI service is temporarily unavailable.",
        ) from exc

    print("\n========== MAPPING COVERAGE ==========")
    print(gemini_input.get("mapping_coverage"))

    print("\n========== GEMINI RAW RESPONSE ==========")
    print(ai_result)

    result = convert_gemini_response(
        data.sessionId,
        ai_result,
        candidate_diseases,
    )

    persist_conversation_history(
        db,
        data.sessionId,
        data.conversationHistory,
    )

    return result


MAX_IMAGE_SIZE = 5 * 1024 * 1024  # 5 MB

ALLOWED_IMAGE_TYPES = {
    "image/jpeg",
    "image/png",
    "image/webp",
}


def decode_assessment_image(image: AssessmentImage):
    if image.mimeType not in ALLOWED_IMAGE_TYPES:
        raise HTTPException(
            status_code=400,
            detail="Unsupported image format."
        )

    try:
        image_bytes = base64.b64decode(
            image.imageBase64,
            validate=True,
        )
    except (binascii.Error, ValueError):
        raise HTTPException(
            status_code=400,
            detail="Invalid Base64 image data."
        )

    if not image_bytes:
        raise HTTPException(
            status_code=400,
            detail="Image is empty."
        )

    if len(image_bytes) > MAX_IMAGE_SIZE:
        raise HTTPException(
            status_code=413,
            detail="Image size must not exceed 5 MB."
        )

    # Kiểm tra chữ ký file thực tế, không chỉ tin MIME type.
    is_jpeg = image_bytes.startswith(b"\xff\xd8\xff")
    is_png = image_bytes.startswith(b"\x89PNG\r\n\x1a\n")
    is_webp = (
        len(image_bytes) >= 12
        and image_bytes[:4] == b"RIFF"
        and image_bytes[8:12] == b"WEBP"
    )

    valid_signatures = {
        "image/jpeg": is_jpeg,
        "image/png": is_png,
        "image/webp": is_webp,
    }

    if not valid_signatures.get(image.mimeType, False):
        raise HTTPException(
            status_code=400,
            detail="Image content does not match MIME type."
        )

    return image_bytes
    

MAX_IMAGE_SIZE = 5 * 1024 * 1024  # 5 MB

ALLOWED_IMAGE_TYPES = {
    "image/jpeg",
    "image/png",
    "image/webp",
}


def decode_assessment_image(image: AssessmentImage):
    if image.mimeType not in ALLOWED_IMAGE_TYPES:
        raise HTTPException(
            status_code=400,
            detail="Unsupported image format."
        )

    try:
        image_bytes = base64.b64decode(
            image.imageBase64,
            validate=True,
        )
    except (binascii.Error, ValueError):
        raise HTTPException(
            status_code=400,
            detail="Invalid Base64 image data."
        )

    if not image_bytes:
        raise HTTPException(
            status_code=400,
            detail="Image is empty."
        )

    if len(image_bytes) > MAX_IMAGE_SIZE:
        raise HTTPException(
            status_code=413,
            detail="Image size must not exceed 5 MB."
        )

    is_jpeg = image_bytes.startswith(b"\xff\xd8\xff")
    is_png = image_bytes.startswith(b"\x89PNG\r\n\x1a\n")
    is_webp = (
        len(image_bytes) >= 12
        and image_bytes[:4] == b"RIFF"
        and image_bytes[8:12] == b"WEBP"
    )

    valid_signatures = {
        "image/jpeg": is_jpeg,
        "image/png": is_png,
        "image/webp": is_webp,
    }

    if not valid_signatures.get(image.mimeType, False):
        raise HTTPException(
            status_code=400,
            detail="Image content does not match MIME type."
        )

    return image_bytes

def build_gemini_input(data, selected_symptoms, symptom_context, db):
    candidate_diseases = build_candidate_diseases(
        db,
        selected_symptoms,
    )

    mapping_coverage = get_mapping_coverage(
        db,
        selected_symptoms,
    )

    conversation_history = [
        {
            "role": message.role,
            "content": message.content.strip(),
            "timestamp": message.timestamp,
        }
        for message in data.conversationHistory
        if message.content
        and message.content.strip()
        and message.role in ("user", "assistant")
    ]

    gemini_input = {
        "user_context": {
            "user_id": data.userContext.userId,
            "age": data.userContext.age,
            "gender": data.userContext.gender,
            "patient_location": data.userContext.patientLocation,
        },
        "selected_symptoms": [
            {
                "id": symptom.id,
                "name": symptom.name,
                "name_vi": symptom.name_vi,
            }
            for symptom in selected_symptoms
        ],
        "clinical_context": symptom_context["clinical_context"],
        "candidate_diseases_db": candidate_diseases,
        "mapping_coverage": mapping_coverage,
        "conversation_history": conversation_history,
        "emergency_screening": {
            "status": "not_implemented"
        },
        "verified_facilities": [],
    }

    # Thêm ảnh nếu người dùng gửi ảnh.
    if data.image:
        image_bytes = decode_assessment_image(data.image)

        gemini_input["_image_bytes"] = image_bytes
        gemini_input["_image_mime_type"] = data.image.mimeType

        gemini_input["image_context"] = {
            "image_provided": True,
            "mime_type": data.image.mimeType,
        }
    else:
        gemini_input["image_context"] = {
            "image_provided": False,
        }

    return gemini_input

# =========================================================
# 9. SYMPTOM DEBUG / CONTEXT API ROUTES
# =========================================================

@app.get("/api/test-symptom-filter")
def test_symptom_filter(
    ids: str = Query(..., description="Comma-separated symptom IDs"),
    db: Session = Depends(get_db),
):
    symptom_ids = [value.strip() for value in ids.split(",") if value.strip()]
    symptoms = get_symptoms_by_ids(db, symptom_ids)

    return [
        {
            "id": symptom.id,
            "symptom_id": (symptom.symptom_data or {}).get("symptom_id"),
            "name": symptom.name,
            "name_vi": symptom.name_vi,
        }
        for symptom in symptoms
    ]


@app.get("/api/test-symptom-context")
def test_symptom_context(
    ids: str = Query(..., description="Comma-separated symptom IDs"),
    db: Session = Depends(get_db),
):
    symptom_ids = [value.strip() for value in ids.split(",") if value.strip()]
    symptoms = get_symptoms_by_ids(db, symptom_ids)
    return build_symptom_context(symptoms)


# =========================================================
# 10. BASIC / DATABASE API ROUTES
# =========================================================

@app.get("/")
def home():
    return {"message": "Backend đang chạy!"}


@app.get("/api/db-test")
def test_database():
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))

        return {
            "ok": True,
            "message": "Database connection works!",
        }
    except Exception as exc:
        # Avoid returning connection strings or other potentially sensitive
        # database details to API clients.
        return {
            "ok": False,
            "error_type": type(exc).__name__,
            "message": "Database connection failed. Check backend logs.",
        }


@app.get("/api/diseases")
def get_diseases(db: Session = Depends(get_db)):
    return db.query(models.Diseases).all()


@app.get("/api/symptoms")
def get_symptoms(db: Session = Depends(get_db)):
    return db.query(models.Symptoms).all()


@app.get("/api/diseases-by-symptoms")
def get_diseases_by_symptoms(
    symptom_ids: str = Query(
        ...,
        description="Comma-separated symptoms table primary-key IDs",
    ),
    db: Session = Depends(get_db),
):
    ids = [
        int(value.strip())
        for value in symptom_ids.split(",")
        if value.strip().isdigit()
    ]

    if not ids:
        return []

    results = (
        db.query(
            models.Diseases,
            func.count(
                models.DiseaseSymptoms.disease_id
            ).label("match_count"),
        )
        .join(
            models.DiseaseSymptoms,
            models.DiseaseSymptoms.disease_id == models.Diseases.id,
        )
        .filter(models.DiseaseSymptoms.symptom_id.in_(ids))
        .group_by(models.Diseases.id)
        .order_by(
            func.count(models.DiseaseSymptoms.disease_id).desc()
        )
        .all()
    )

    return [
        {
            "id": disease.id,
            "name": disease.name,
            "description": disease.description,
            "causes": disease.causes,
            "match_count": match_count,
        }
        for disease, match_count in results
    ]


@app.get("/api/evidence/symptom/{symptom_id}")
def get_symptom_evidence(
    symptom_id: int,
    db: Session = Depends(get_db),
):
    symptom = db.query(models.Symptoms).filter(
        models.Symptoms.id == symptom_id
    ).first()

    if not symptom:
        raise HTTPException(
            status_code=404,
            detail="Symptom not found",
        )

    return get_evidence_by_symptom(db, symptom_id)


@app.get("/api/evidence/disease-symptom/{mapping_id}")
def get_disease_symptom_evidence(
    mapping_id: int,
    db: Session = Depends(get_db),
):
    mapping = db.query(models.DiseaseSymptoms).filter(
        models.DiseaseSymptoms.id == mapping_id
    ).first()

    if not mapping:
        raise HTTPException(
            status_code=404,
            detail="Disease-symptom mapping not found",
        )

    return get_evidence_by_disease_symptom(db, mapping_id)

@app.put("/api/evidence/{evidence_id}")
def update_evidence(
    evidence_id: int,
    data: EvidenceUpdate,
    db: Session = Depends(get_db),
):
    evidence = db.query(models.Evidence).filter(
        models.Evidence.id == evidence_id
    ).first()

    if not evidence:
        raise HTTPException(
            status_code=404,
            detail="Evidence not found",
        )

    allowed_statuses = ["pending", "verified", "rejected"]

    update_data = data.model_dump(exclude_unset=True)

    if (
        "verification_status" in update_data
        and update_data["verification_status"] not in allowed_statuses
    ):
        raise HTTPException(
            status_code=400,
            detail="Invalid verification_status",
        )

    for field, value in update_data.items():
        setattr(evidence, field, value)

    try:
        db.commit()
        db.refresh(evidence)
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Failed to update evidence",
        )

    return {
        "message": "Evidence updated successfully",
        "data": {
            "id": evidence.id,
            "evidence_code": evidence.evidence_code,
            "title": evidence.title,
            "organization": evidence.organization,
            "url": evidence.url,
            "publication_year": evidence.publication_year,
            "evidence_type": evidence.evidence_type,
            "verification_status": evidence.verification_status,
            "notes": evidence.notes,
        },
    }


# =========================================================
# 12. CHAT-BASED DISEASE FILTERING
# Rule-based baseline, canonical symptom mapping
# =========================================================

class ChatDiseaseFilterInput(BaseModel):
    text: Optional[str] = None
    conversationHistory: List[ConversationMessage] = Field(
        default_factory=list
    )


def _normalize_medical_text(value: Any) -> str:
    """Normalize Vietnamese text for phrase matching."""
    value = str(value or "").strip().casefold()
    value = unicodedata.normalize("NFD", value)
    value = "".join(
        char for char in value
        if unicodedata.category(char) != "Mn"
    )
    value = value.replace("đ", "d")
    value = re.sub(r"[^a-z0-9]+", " ", value)
    return " ".join(value.split())


def _safe_json_dict(value: Any) -> Dict[str, Any]:
    """Return a dictionary whether JSON data is already decoded or a string."""
    if isinstance(value, dict):
        return value

    if isinstance(value, str):
        try:
            parsed = json.loads(value)
            return parsed if isinstance(parsed, dict) else {}
        except (json.JSONDecodeError, TypeError):
            return {}

    return {}


def _collect_symptom_terms(
    symptom: models.Symptoms,
) -> List[str]:
    """Collect explicit symptom names and configured aliases."""
    data = _safe_json_dict(symptom.symptom_data)

    candidates = [
        symptom.name,
        symptom.name_vi,
        data.get("standard_name"),
        data.get("common_name_vi"),
    ]

    for key in ("aliases", "synonyms", "keywords", "name_variants"):
        values = data.get(key) or []

        if isinstance(values, str):
            candidates.append(values)
        elif isinstance(values, list):
            candidates.extend(
                item for item in values if isinstance(item, str)
            )

    normalized = {
        _normalize_medical_text(item)
        for item in candidates
        if item and len(_normalize_medical_text(item)) >= 3
    }

    return sorted(normalized, key=len, reverse=True)


def _split_user_text(text: str) -> List[str]:
    """
    Split text into smaller clauses to reduce context mistakes.

    Example:
    'Không sốt nhưng tôi bị đau đầu'
    becomes two clauses.
    """
    parts = re.split(
        r"[.!?;,\n]+|\b(?:nhung|tuy nhien|con)\b",
        text,
    )

    return [part.strip() for part in parts if part.strip()]


def _is_negated_or_historical(
    clause: str,
    start: int,
) -> Optional[str]:
    """
    Detect common negation and historical-context expressions
    immediately before a symptom mention.

    This is a conservative rule-based filter, not full NLP.
    """
    prefix = clause[:start]
    prefix_words = prefix.split()[-5:]
    recent_prefix = " ".join(prefix_words)

    negation_patterns = [
        r"\bkhong\b",
        r"\bchua\b",
        r"\bchang\b",
        r"\bkhong con\b",
        r"\bchua tung\b",
        r"\bhet\b",
        r"\bkhoi\b",
    ]

    for pattern in negation_patterns:
        if re.search(pattern, recent_prefix):
            return "negated"

    historical_patterns = [
        r"\btruoc day\b",
        r"\bhoi truoc\b",
        r"\btung\b",
        r"\btrong qua khu\b",
        r"\bda khoi\b",
    ]

    for pattern in historical_patterns:
        if re.search(pattern, recent_prefix):
            return "historical"

    return None


def _extract_symptom_mentions(
    normalized_text: str,
    symptom_rows: List[models.Symptoms],
) -> Dict[int, Dict[str, Any]]:
    """
    Find symptom mentions and group them by database row ID.

    Negated and historical mentions are excluded from current symptoms.
    """
    mentions: Dict[int, Dict[str, Any]] = {}

    clauses = _split_user_text(normalized_text)

    for symptom in symptom_rows:
        terms = _collect_symptom_terms(symptom)

        for clause in clauses:
            for term in terms:
                pattern = re.compile(
                    r"(?<![a-z0-9])"
                    + re.escape(term)
                    + r"(?![a-z0-9])"
                )

                for match in pattern.finditer(clause):
                    ignored_reason = _is_negated_or_historical(
                        clause,
                        match.start(),
                    )

                    if ignored_reason:
                        continue

                    entry = mentions.setdefault(
                        symptom.id,
                        {
                            "symptom": symptom,
                            "matched_terms": set(),
                        },
                    )
                    entry["matched_terms"].add(term)

    return mentions


def _build_canonical_symptom_map(
    db: Session,
    symptom_rows: List[models.Symptoms],
) -> Dict[str, str]:
    """
    Build dataset symptom-code -> canonical symptom-code mapping.

    Sources:
    1. disease_symptoms.mapping_data.symptom_entry.symptom_id
    2. Explicit merge notes in mapping_data.
    3. Same standard symptom name, but only when exactly one
       canonical code in that group has disease relationships.

    No database schema changes are required.
    """
    symptoms_by_id = {
        symptom.id: symptom
        for symptom in symptom_rows
    }

    relations = db.query(models.DiseaseSymptoms).all()

    canonical_map: Dict[str, str] = {}
    linked_codes = set()
    grouped_merge_codes: Dict[str, str] = {}

    for relation in relations:
        symptom = symptoms_by_id.get(relation.symptom_id)

        if symptom is None:
            continue

        symptom_data = _safe_json_dict(symptom.symptom_data)
        row_code = str(
            symptom_data.get("symptom_id") or ""
        ).strip()

        if not row_code:
            continue

        linked_codes.add(row_code)

        mapping_data = _safe_json_dict(relation.mapping_data)
        symptom_entry = mapping_data.get("symptom_entry") or {}

        canonical_code = str(
            symptom_entry.get("symptom_id") or ""
        ).strip()

        if canonical_code:
            canonical_map[row_code] = canonical_code

        # Read explicit merge notes, e.g.
        # "Gộp các SYM trùng nghĩa: SYM_011, SYM_049..."
        notes = str(mapping_data.get("notes") or "")

        if "gop" in _normalize_medical_text(notes):
            codes = re.findall(r"SYM_\d+", notes.upper())

            if canonical_code:
                for code in codes:
                    grouped_merge_codes[code] = canonical_code

    canonical_map.update(grouped_merge_codes)

    # Fallback for variants sharing a standard symptom name.
    # Only map when exactly one linked canonical code exists.
    groups: Dict[str, set] = {}

    for symptom in symptom_rows:
        data = _safe_json_dict(symptom.symptom_data)
        code = str(data.get("symptom_id") or "").strip()

        if not code:
            continue

        group_name = _normalize_medical_text(
            data.get("standard_name")
            or data.get("common_name_vi")
            or symptom.name_vi
            or symptom.name
        )

        if group_name:
            groups.setdefault(group_name, set()).add(code)

    for codes in groups.values():
        candidate_canonicals = {
            canonical_map.get(code, code)
            for code in codes
            if code in linked_codes
        }

        if len(candidate_canonicals) == 1:
            canonical_code = next(iter(candidate_canonicals))

            for code in codes:
                canonical_map.setdefault(code, canonical_code)

    return canonical_map


@app.post("/api/diseases-by-chat")
def get_diseases_by_chat(
    data: ChatDiseaseFilterInput,
    db: Session = Depends(get_db),
):
    """
    Find database diseases associated with current symptoms mentioned
    in user messages.

    This endpoint is a rule-based matching feature, not a diagnosis.
    """
    user_parts = [
        message.content.strip()
        for message in data.conversationHistory
        if message.role.lower() == "user"
        and message.content.strip()
    ]

    if data.text and data.text.strip():
        user_parts.append(data.text.strip())

    source_text = " ".join(user_parts)
    normalized_text = _normalize_medical_text(source_text)

    if not normalized_text:
        return {
            "matched_symptoms": [],
            "related_diseases": [],
            "message": "No user chat text was provided.",
        }

    symptom_rows = db.query(models.Symptoms).all()
    print("\n===== SYMPTOM TERMS DEBUG =====")

    for symptom in symptom_rows:
        terms = _collect_symptom_terms(symptom)

        if any(
            keyword in term
            for term in terms
            for keyword in ["ho", "dom", "hong"]
        ):
            print({
                "id": symptom.id,
                "name": symptom.name,
                "name_vi": symptom.name_vi,
                "terms": terms,
            })

    print("===============================\n")

    # 1. Extract symptom mentions.
    mentions = _extract_symptom_mentions(
        normalized_text,
        symptom_rows,
    )
    print("\n===== SYMPTOM EXTRACTION DEBUG =====")
    print("USER TEXT:", user_text)
    print("NORMALIZED TEXT:", normalized_text)
    print("SYMPTOM ROW COUNT:", len(symptom_rows))
    print("MATCHED SYMPTOMS:", {
        symptom_id: entry["symptom"].name
        for symptom_id, entry in mentions.items()
    })
    print("===================================\n")

    if not mentions:
        return {
            "matched_symptoms": [],
            "related_diseases": [],
            "message": (
                "No current symptom mentions matched the "
                "configured database symptom names or aliases."
            ),
        }

    # 2. Build canonical mapping.
    canonical_map = _build_canonical_symptom_map(
        db,
        symptom_rows,
    )

    symptoms_by_code = {}

    for symptom in symptom_rows:
        symptom_data = _safe_json_dict(symptom.symptom_data)
        code = str(
            symptom_data.get("symptom_id") or ""
        ).strip()

        if code:
            symptoms_by_code[code] = symptom

    # 3. Merge variants into canonical symptoms.
    canonical_matches: Dict[str, Dict[str, Any]] = {}

    for entry in mentions.values():
        symptom = entry["symptom"]
        symptom_data = _safe_json_dict(symptom.symptom_data)

        row_code = str(
            symptom_data.get("symptom_id") or ""
        ).strip()

        if not row_code:
            continue

        canonical_code = canonical_map.get(row_code, row_code)

        canonical_entry = canonical_matches.setdefault(
            canonical_code,
            {
                "matched_terms": set(),
                "source_codes": set(),
            },
        )

        canonical_entry["matched_terms"].update(
            entry["matched_terms"]
        )
        canonical_entry["source_codes"].add(row_code)

    # 4. Find canonical database IDs.
    canonical_ids = []
    matched_symptoms = []

    for canonical_code, entry in canonical_matches.items():
        canonical_symptom = symptoms_by_code.get(canonical_code)

        # If the canonical row is missing, do not guess a database ID.
        if canonical_symptom is None:
            continue

        canonical_ids.append(canonical_symptom.id)

        matched_symptoms.append({
            "id": canonical_symptom.id,
            "symptom_id": canonical_code,
            "name": canonical_symptom.name,
            "name_vi": canonical_symptom.name_vi,
            "matched_terms": sorted(entry["matched_terms"]),
            "matched_variants": sorted(entry["source_codes"]),
        })

    canonical_ids = list(set(canonical_ids))

    if not canonical_ids:
        return {
            "matched_symptoms": matched_symptoms,
            "related_diseases": [],
            "message": (
                "Symptoms were recognized, but no canonical database "
                "mapping was available."
            ),
        }

    # 5. Query disease associations in one grouped query.
    disease_rows = (
        db.query(
            models.Diseases,
            func.count(
                func.distinct(models.DiseaseSymptoms.symptom_id)
            ).label("match_count"),
        )
        .join(
            models.DiseaseSymptoms,
            models.DiseaseSymptoms.disease_id == models.Diseases.id,
        )
        .filter(
            models.DiseaseSymptoms.symptom_id.in_(canonical_ids)
        )
        .group_by(models.Diseases.id)
        .order_by(
            func.count(
                func.distinct(models.DiseaseSymptoms.symptom_id)
            ).desc(),
            models.Diseases.id.asc(),
        )
        .all()
    )

    # 6. Fetch all matched relations together (avoid N+1 queries).
    disease_ids = [
        disease.id for disease, _ in disease_rows
    ]

    relation_rows = []

    if disease_ids:
        relation_rows = (
            db.query(models.DiseaseSymptoms)
            .filter(
                models.DiseaseSymptoms.disease_id.in_(disease_ids),
                models.DiseaseSymptoms.symptom_id.in_(canonical_ids),
            )
            .all()
        )

    relations_by_disease: Dict[int, List[int]] = {}

    for relation in relation_rows:
        relations_by_disease.setdefault(
            relation.disease_id,
            [],
        ).append(relation.symptom_id)

    matched_by_id = {
        item["id"]: item
        for item in matched_symptoms
    }

    # 7. Build response.
    related_diseases = []

    for disease, match_count in disease_rows:
        disease_matched_ids = sorted(
            set(relations_by_disease.get(disease.id, []))
        )

        related_diseases.append({
            "id": disease.id,
            "name": disease.name,
            "description": disease.description,
            "causes": disease.causes,
            "match_count": len(disease_matched_ids),
            "matched_symptoms": [
                {
                    "id": matched_by_id[symptom_id]["id"],
                    "symptom_id": matched_by_id[symptom_id]["symptom_id"],
                    "name": matched_by_id[symptom_id]["name"],
                    "name_vi": matched_by_id[symptom_id]["name_vi"],
                }
                for symptom_id in disease_matched_ids
                if symptom_id in matched_by_id
            ],
        })

    return {
        "matched_symptoms": matched_symptoms,
        "related_diseases": related_diseases,
        "message": (
            "Results show database associations with the mentioned "
            "symptoms. They are not a diagnosis or probability of disease."
        ),
    }

def get_diseases_by_chat(
    data: ChatDiseaseFilterInput,
    db: Session = Depends(get_db),
):
    """
    Find diseases related to symptoms explicitly mentioned by the user.

    This is a deterministic keyword baseline, not an AI diagnosis.
    It reads user messages only, maps matched symptom rows to the existing
    disease_symptoms relation, and ranks diseases by matched symptom count.
    """
    user_parts = [
        message.content.strip()
        for message in data.conversationHistory
        if message.role.lower() == "user" and message.content.strip()
    ]
    if data.text and data.text.strip():
        user_parts.append(data.text.strip())

    source_text = " ".join(user_parts)
    normalized_text = _normalize_medical_text(source_text)

    if not normalized_text:
        return {
            "matched_symptoms": [],
            "related_diseases": [],
            "message": "No user chat text was provided.",
        }

    symptom_rows = db.query(models.Symptoms).all()
    matched_symptoms = []

    for symptom in symptom_rows:
        terms = _collect_symptom_terms(symptom)
        matched_terms = [
            term for term in terms
            if _text_mentions_term(normalized_text, term)
        ]
        if matched_terms:
            matched_symptoms.append({
                "id": symptom.id,
                "symptom_id": (symptom.symptom_data or {}).get("symptom_id"),
                "name": symptom.name,
                "name_vi": symptom.name_vi,
                "matched_terms": matched_terms,
            })

    if not matched_symptoms:
        return {
            "matched_symptoms": [],
            "related_diseases": [],
            "message": (
                "No database symptom names or configured aliases "
                "were matched in the user messages."
            ),
        }

    matched_ids = [item["id"] for item in matched_symptoms]

    rows = (
        db.query(
            models.Diseases,
            func.count(models.DiseaseSymptoms.symptom_id).label("match_count"),
        )
        .join(
            models.DiseaseSymptoms,
            models.DiseaseSymptoms.disease_id == models.Diseases.id,
        )
        .filter(models.DiseaseSymptoms.symptom_id.in_(matched_ids))
        .group_by(models.Diseases.id)
        .order_by(
            func.count(models.DiseaseSymptoms.symptom_id).desc(),
            models.Diseases.id.asc(),
        )
        .all()
    )

    matched_by_id = {item["id"]: item for item in matched_symptoms}
    related_diseases = []

    for disease, match_count in rows:
        disease_symptom_rows = (
            db.query(models.DiseaseSymptoms.symptom_id)
            .filter(
                models.DiseaseSymptoms.disease_id == disease.id,
                models.DiseaseSymptoms.symptom_id.in_(matched_ids),
            )
            .all()
        )
        disease_matched_ids = [row[0] for row in disease_symptom_rows]
        related_diseases.append({
            "id": disease.id,
            "name": disease.name,
            "description": disease.description,
            "causes": disease.causes,
            "match_count": match_count,
            "matched_symptoms": [
                {
                    "id": matched_by_id[symptom_id]["id"],
                    "name": matched_by_id[symptom_id]["name"],
                    "name_vi": matched_by_id[symptom_id]["name_vi"],
                }
                for symptom_id in disease_matched_ids
            ],
        })

    return {
        "matched_symptoms": matched_symptoms,
        "related_diseases": related_diseases,
        "message": (
            "Results are symptom associations from the database, "
            "not a diagnosis."
        ),
    }

@app.get("/api/evidence")
def get_all_evidence(
    verification_status: Optional[str] = Query(None),
    evidence_code: Optional[str] = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    query = db.query(models.Evidence)

    if verification_status:
        query = query.filter(
            models.Evidence.verification_status == verification_status
        )

    if evidence_code:
        query = query.filter(
            models.Evidence.evidence_code.ilike(f"%{evidence_code}%")
        )

    total = query.count()

    results = (
        query.order_by(models.Evidence.id.asc())
        .offset(skip)
        .limit(limit)
        .all()
    )

    return {
        "total": total,
        "skip": skip,
        "limit": limit,
        "data": [
            {
                "id": item.id,
                "evidence_code": item.evidence_code,
                "title": item.title,
                "organization": item.organization,
                "url": item.url,
                "publication_year": item.publication_year,
                "evidence_type": item.evidence_type,
                "verification_status": item.verification_status,
                "notes": item.notes,
            }
            for item in results
        ],
    }

@app.get("/api/evidence/{evidence_id}")
def get_evidence_detail(
    evidence_id: int,
    db: Session = Depends(get_db),
):
    evidence = db.query(models.Evidence).filter(
        models.Evidence.id == evidence_id
    ).first()

    if not evidence:
        raise HTTPException(
            status_code=404,
            detail="Evidence not found",
        )

    return {
        "id": evidence.id,
        "evidence_code": evidence.evidence_code,
        "title": evidence.title,
        "organization": evidence.organization,
        "url": evidence.url,
        "publication_year": evidence.publication_year,
        "evidence_type": evidence.evidence_type,
        "verification_status": evidence.verification_status,
        "notes": evidence.notes,
    }

# =========================================================
# 11. CORS
# =========================================================

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "https://healthguide-web.onrender.com",
        "https://vntgtranthienminh-sys.github.io",
        "http://localhost:300",
        "http://127.0.0.1:300",
        "http://127.0.0.1:5500",
        "http://localhost:5500",
    ],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/api/test-canonical-mapping")
def test_canonical_mapping(db: Session = Depends(get_db)):
    symptom_rows = db.query(models.Symptoms).all()

    canonical_map = _build_canonical_symptom_map(
        db,
        symptom_rows
    )

    test_codes = [
        "SYM_011",
        "SYM_049",
        "SYM_110",
        "SYM_112",
        "SYM_016",
        "SYM_035",
    ]

    return {
        code: canonical_map.get(code, code)
        for code in test_codes
    }


# =========================================================
# 12. AUTHENTICATION
# =========================================================

EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class RegisterInput(BaseModel):
    email: str = Field(min_length=5, max_length=255)
    password: str = Field(min_length=8, max_length=72)
    displayName: Optional[str] = Field(default=None, max_length=255)


class LoginInput(BaseModel):
    email: str = Field(min_length=5, max_length=255)
    password: str = Field(min_length=1, max_length=72)


class PublicUser(BaseModel):
    id: int
    email: str
    displayName: Optional[str] = None


class AuthResponse(BaseModel):
    accessToken: str
    tokenType: str = "bearer"
    expiresInDays: int
    user: PublicUser


def _build_auth_response(user: models.User) -> AuthResponse:
    return AuthResponse(
        accessToken=create_access_token(user.id, user.email),
        expiresInDays=token_ttl_days(),
        user=PublicUser(
            id=user.id,
            email=user.email,
            displayName=user.display_name,
        ),
    )


@app.post("/api/v1/auth/register", response_model=AuthResponse)
def register_user(
    data: RegisterInput,
    db: Session = Depends(get_db),
):
    email = data.email.strip().lower()

    if not EMAIL_PATTERN.match(email):
        raise HTTPException(status_code=422, detail="Email is not valid.")

    existing = db.query(models.User).filter(models.User.email == email).first()
    if existing:
        raise HTTPException(
            status_code=409,
            detail="This email is already registered.",
        )

    display_name = (data.displayName or "").strip() or None

    user = models.User(
        email=email,
        password_hash=hash_password(data.password),
        display_name=display_name,
    )

    try:
        db.add(user)
        db.commit()
        db.refresh(user)
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Could not create the account.",
        ) from exc

    return _build_auth_response(user)


@app.post("/api/v1/auth/login", response_model=AuthResponse)
def login_user(
    data: LoginInput,
    db: Session = Depends(get_db),
):
    email = data.email.strip().lower()

    user = db.query(models.User).filter(models.User.email == email).first()

    if not user or not verify_password(data.password, user.password_hash):
        raise HTTPException(
            status_code=401,
            detail="Email or password is not correct.",
        )

    user.last_login_at = datetime.now(timezone.utc).replace(tzinfo=None)

    try:
        db.commit()
        db.refresh(user)
    except SQLAlchemyError:
        db.rollback()

    return _build_auth_response(user)


@app.get("/api/v1/auth/me", response_model=PublicUser)
def read_current_user(current_user: models.User = Depends(get_current_user)):
    return PublicUser(
        id=current_user.id,
        email=current_user.email,
        displayName=current_user.display_name,
    )


@app.post("/api/v1/auth/logout")
def logout_user(current_user: models.User = Depends(get_current_user)):
    # Stateless token: the client deletes it. The route only confirms the user.
    return {"ok": True}