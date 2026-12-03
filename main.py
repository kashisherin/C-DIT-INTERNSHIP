from dotenv import load_dotenv

load_dotenv()

from fastapi import (
    FastAPI,
    HTTPException,
    UploadFile,
    Form,
    Query,
    Depends,
    Request,
    Response,
)
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from typing import Literal
from fastapi.responses import FileResponse

import mimetypes
import os
import shutil
import base64
import requests
from dotenv import load_dotenv
from functools import lru_cache
from pathlib import Path

load_dotenv()

import rag
import scraper
import grievance
import database
import official_assistant
import official_auth
import database_management_auth
import requests

# ============================================================
# 1. APPLICATION CONFIGURATION
# ============================================================

app = FastAPI(
    title="Multilingual RAG AI Application",
    description=(
        "Multilingual document question answering using "
        "MIRA-IndicLID, local EmbeddingGemma and Google Gemma 4."
    ),
    version="2.1.0",
)

database.init_db()


# ============================================================
# 2. OFFICIAL AUTHENTICATION
# ============================================================

OFFICIAL_COOKIE_SECURE = (
    os.getenv("OFFICIAL_COOKIE_SECURE", "true").lower() == "true"
)


class OfficialLoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=1, max_length=256)


def require_official(request: Request):
    token = request.cookies.get(official_auth.COOKIE_NAME)

    username = official_auth.validate_session_token(token)

    if not username:
        raise HTTPException(
            status_code=401,
            detail="Official login required. Please sign in.",
        )

    return username


# ============================================================
# 3. DATABASE MANAGEMENT AUTHENTICATION
# ============================================================

DATABASE_MANAGEMENT_COOKIE_SECURE = True
DATABASE_MANAGEMENT_COOKIE_SAMESITE = "none"
DATABASE_MANAGEMENT_COOKIE_PATH = "/official/database"


def require_database_management(request: Request):
    token = request.cookies.get(
        database_management_auth.COOKIE_NAME
    )

    username = database_management_auth.validate_session_token(
        token
    )

    if not username:
        raise HTTPException(
            status_code=401,
            detail="Separate Database Management login required.",
        )

    return username


def require_database_management_action(security_password: str):
    if not database_management_auth.verify_action_password(
        security_password
    ):
        raise HTTPException(
            status_code=403,
            detail="The separate edit/delete security password is incorrect.",
        )


@app.post("/official/login")
def official_login(
    request: OfficialLoginRequest,
    response: Response,
):
    if not official_auth.verify_credentials(
        request.username,
        request.password,
    ):
        raise HTTPException(
            status_code=401,
            detail="Invalid username or password.",
        )

    token = official_auth.create_session_token(
        request.username
    )

    response.set_cookie(
        key=official_auth.COOKIE_NAME,
        value=token,
        max_age=official_auth.SESSION_DURATION_SECONDS,
        httponly=True,
        secure=True,
        samesite="none",
        path="/",
    )

    return {
        "authenticated": True,
        "username": request.username,
    }


@app.get("/official/session")
def official_session(
    username: str = Depends(require_official),
):
    return {
        "authenticated": True,
        "username": username,
    }


@app.post("/official/logout")
def official_logout(response: Response):
    response.delete_cookie(
        key=official_auth.COOKIE_NAME,
        path="/",
        httponly=True,
        secure=True,
        samesite="none",
    )

    response.delete_cookie(
        key=database_management_auth.COOKIE_NAME,
        path=DATABASE_MANAGEMENT_COOKIE_PATH,
        httponly=True,
        secure=True,
        samesite="none",
    )

    return {
        "authenticated": False,
        "message": "Logged out successfully.",
    }


# ============================================================
# 4. CORS CONFIGURATION
# ============================================================

ALLOWED_ORIGINS = [
    origin.strip()
    for origin in os.getenv(
        "ALLOWED_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173",
    ).split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
    allow_credentials=True,
)


# ============================================================
# 5. REQUEST AND RESPONSE MODELS
# ============================================================

class ChatRequest(BaseModel):
    message: str = Field(
        min_length=1,
        max_length=12000,
    )


class ChatResponse(BaseModel):
    reply: str


class AskRequest(BaseModel):
    question: str = Field(
        min_length=1,
        max_length=12000,
    )
    response_language: str = Field(
        default="en",
        pattern="^(en|ml)$",
    )


class Source(BaseModel):
    source: str
    text: str
    distance: float


class AskResponse(BaseModel):
    answer: str
    sources: list[Source]


class FetchRequest(BaseModel):
    url: str


class LanguageRequest(BaseModel):
    text: str = Field(
        min_length=1,
        max_length=12000,
    )

class SpeechTTSRequest(BaseModel):
    text: str = Field(min_length=1, max_length=5000)
    language: Literal["ml"] = "ml"


class VoiceLetterGenerateRequest(BaseModel):
    transcript: str = Field(
        min_length=1,
        max_length=12000,
    )
    language: Literal["en", "ml"]
    existing_letter: str = Field(
        default="",
        max_length=20000,
    )


class VoiceGrievanceSubmitRequest(BaseModel):
    letter: str = Field(
        min_length=1,
        max_length=20000,
    )
    language: Literal["en", "ml"]

class OfficialHistoryMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(
        min_length=1,
        max_length=4000,
    )


class OfficialChatRequest(BaseModel):
    question: str = Field(
        min_length=1,
        max_length=12000,
    )
    history: list[OfficialHistoryMessage] = Field(
        default_factory=list,
        max_length=10,
    )


class GrievanceStatusRequest(BaseModel):
    status: str = Field(
        min_length=1,
        max_length=30,
    )
    security_password: str = Field(
        min_length=1,
        max_length=256,
    )


class DatabaseManagementLoginRequest(BaseModel):
    username: str = Field(
        min_length=1,
        max_length=100,
    )
    password: str = Field(
        min_length=1,
        max_length=256,
    )


class ManagementGrievanceUpdateRequest(BaseModel):
    citizen_name: str | None = Field(
        default=None,
        max_length=300,
    )
    summary: str = Field(
        min_length=1,
        max_length=20000,
    )
    description: str = Field(
        min_length=1,
        max_length=50000,
    )
    department_reason: str | None = Field(
        default=None,
        max_length=5000,
    )
    status: str = Field(
        min_length=1,
        max_length=30,
    )
    security_password: str = Field(
        min_length=1,
        max_length=256,
    )


class ManagementDeleteSelectedRequest(BaseModel):
    grievance_ids: list[str] = Field(
        min_length=1,
        max_length=500,
    )
    security_password: str = Field(
        min_length=1,
        max_length=256,
    )


class ManagementDeleteFilteredRequest(BaseModel):
    department_code: str | None = Field(
        default=None,
        max_length=50,
    )
    status: str | None = Field(
        default=None,
        max_length=30,
    )
    date_from: str | None = Field(
        default=None,
        max_length=10,
    )
    date_to: str | None = Field(
        default=None,
        max_length=10,
    )
    security_password: str = Field(
        min_length=1,
        max_length=256,
    )


class ManagementClearAllRequest(BaseModel):
    confirmation: str = Field(
        min_length=1,
        max_length=50,
    )
    security_password: str = Field(
        min_length=1,
        max_length=256,
    )


# ============================================================
# 6. SEPARATE DATABASE MANAGEMENT LOGIN
# ============================================================

@app.post(
    "/official/database/access/login",
    dependencies=[Depends(require_official)],
)
def database_management_login(
    request: DatabaseManagementLoginRequest,
    response: Response,
):
    if not database_management_auth.is_configured():
        raise HTTPException(
            status_code=503,
            detail=(
                "Database Management credentials are not configured. "
                "Configure the DB_MANAGEMENT environment variables."
            ),
        )

    if not database_management_auth.verify_login(
        request.username,
        request.password,
    ):
        raise HTTPException(
            status_code=401,
            detail="Invalid Database Management username or password.",
        )

    token = database_management_auth.create_session_token(
        request.username
    )

    response.set_cookie(
        key=database_management_auth.COOKIE_NAME,
        value=token,
        max_age=database_management_auth.SESSION_DURATION_SECONDS,
        httponly=True,
        secure=True,
        samesite="none",
        path=DATABASE_MANAGEMENT_COOKIE_PATH,
    )

    return {
        "authenticated": True,
        "username": request.username,
        "expires_in": database_management_auth.SESSION_DURATION_SECONDS,
    }


@app.get(
    "/official/database/access/session",
    dependencies=[
        Depends(require_official),
        Depends(require_database_management),
    ],
)
def database_management_session():
    return {"authenticated": True}


@app.post(
    "/official/database/access/logout",
    dependencies=[Depends(require_official)],
)
def database_management_logout(response: Response):
    response.delete_cookie(
        key=database_management_auth.COOKIE_NAME,
        path=DATABASE_MANAGEMENT_COOKIE_PATH,
        httponly=True,
        secure=True,
        samesite="none",
    )

    return {
        "authenticated": False,
        "message": "Database Management locked.",
    }


# ============================================================
# 7. HEALTH CHECK
# ============================================================

@app.get("/")
def health_check():
    try:
        chunk_count = rag.get_collection().count()
        database_status = "ok"
    except Exception as error:
        chunk_count = 0
        database_status = f"error: {error}"

    return {
        "status": "ok",
        "database_status": database_status,
        "language_detector": "MIRA-IndicLID",
        "language_model_path": str(rag.MIRA_MODEL_PATH),
        "chat_model": rag.CHAT_MODEL,
        "vision_model": grievance.VISION_MODEL,
        "embed_model": rag.EMBED_MODEL,
        "chunks_in_database": chunk_count,
    }


# ============================================================
# 8. LANGUAGE DETECTION
# ============================================================

@app.post("/detect-language")
def detect_language(request: LanguageRequest):
    try:
        return rag.detect_language(request.text)
    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Language detection error: {error}",
        ) from error


# ============================================================
# 9. GENERAL CHAT
# ============================================================

@app.post(
    "/chat",
    response_model=ChatResponse,
)
def chat(request: ChatRequest):
    try:
        reply = rag.chat_without_documents(
            request.message
        )
    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Chat model error: {error}",
        ) from error

    return ChatResponse(reply=reply)


# ============================================================
# 10. FETCH A WEB PAGE AND INDEX IT
# ============================================================

@app.post("/fetch")
def fetch(request: FetchRequest):
    if not request.url.startswith(("http://", "https://")):
        raise HTTPException(
            status_code=400,
            detail="URL must start with http:// or https://",
        )

    try:
        page = scraper.fetch_and_save(request.url)

        page["chunks_indexed"] = rag.index_file(
            page["file"]
        )

        return page

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Fetch/index error: {error}",
        ) from error


# ============================================================
# 11. LIST INDEXED SOURCES
# ============================================================

@app.get("/sources")
def sources():
    try:
        return rag.list_sources()
    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Could not list sources: {error}",
        ) from error


# ============================================================
# 12. INGEST DOCUMENTS
# ============================================================

@app.post("/ingest")
def ingest():
    try:
        return rag.index_documents()
    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Ingest error: {error}",
        ) from error


# ============================================================
# 13. RAG QUESTION ANSWERING
# ============================================================

@app.post(
    "/ask",
    response_model=AskResponse,
)
def ask(request: AskRequest):
    try:
        answer, chunks = rag.answer_question(
            request.question,
            response_language=request.response_language,
        )

        return AskResponse(
            answer=answer,
            sources=chunks,
        )

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error),
        ) from error

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"RAG error: {error}",
        ) from error


# ============================================================
# 14. GRIEVANCE MANAGEMENT
# ============================================================

ALLOWED_TYPES = (
    ".jpg",
    ".jpeg",
    ".png",
    ".webp",
    ".pdf",
)

MAX_UPLOAD_MB = 10


@app.get("/departments")
def departments():
    return [
        {
            "code": code,
            "name": name,
        }
        for code, (name, _handles)
        in grievance.DEPARTMENTS.items()
    ]


@app.post(
    "/grievance/process",
    response_model=grievance.GrievanceResult,
)
def process_grievance(
    file: UploadFile,
    language: str = Form("en"),
):
    filename = file.filename or ""

    supported_languages = {
        "en": "English",
        "ml": "Malayalam",
    }

    output_language = supported_languages.get(
        language.strip().lower()
    )

    if output_language is None:
        raise HTTPException(
            status_code=400,
            detail="Unsupported language. Use 'en' or 'ml'.",
        )

    if not filename.lower().endswith(ALLOWED_TYPES):
        raise HTTPException(
            status_code=400,
            detail="Upload a JPG, JPEG, PNG, WEBP or PDF file.",
        )

    try:
        data = file.file.read()
    finally:
        file.file.close()

    if not data:
        raise HTTPException(
            status_code=400,
            detail="The uploaded file is empty.",
        )

    if len(data) > MAX_UPLOAD_MB * 1024 * 1024:
        raise HTTPException(
            status_code=400,
            detail=f"File is larger than {MAX_UPLOAD_MB} MB.",
        )

    try:
        images = grievance.file_to_images(
            data,
            filename,
        )

        if not images:
            raise ValueError(
                "No readable pages or images were found."
            )

    except Exception as error:
        raise HTTPException(
            status_code=400,
            detail=f"Could not open the file: {error}",
        ) from error

    try:
        result = grievance.analyze_grievance(
            images,
            output_language=output_language,
        )

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Grievance analysis error: {error}",
        ) from error

    name, _handles = grievance.DEPARTMENTS[
        result.department
    ]

    try:
        registration = database.register_grievance(
            department_code=result.department,
            original_filename=filename,
            document_bytes=data,
            summary=result.summary,
            description=result.description,
            department_reason=result.department_reason,
            citizen_name=result.citizen_name,
            original_language="unknown",
            response_language=language.lower(),
        )

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Grievance registration error: {error}",
        ) from error

    return grievance.GrievanceResult(
        summary=result.summary,
        description=result.description,
        department=result.department,
        department_name=name,
        department_reason=result.department_reason,
        pages_read=len(images),
        citizen_name=result.citizen_name,
        grievance_id=registration["grievance_id"],
        department_slot=registration["department_slot"],
        status=registration["status"],
    )

# ============================================================
# VOICE GRIEVANCE LETTER GENERATION API
# ============================================================

@app.post("/grievance/voice/generate")
def generate_voice_grievance_letter(
    request: VoiceLetterGenerateRequest,
):
    supported_languages = {
        "en": "English",
        "ml": "Malayalam",
    }

    output_language = supported_languages.get(request.language)

    try:
        letter = grievance.generate_grievance_letter(
            transcript=request.transcript,
            output_language=output_language,
            existing_letter=request.existing_letter,
        )

        return {
            "letter": letter,
            "language": request.language,
        }

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error),
        ) from error

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Voice letter generation failed: {error}",
        ) from error

# ============================================================
# VOICE GRIEVANCE SUBMISSION API
# ============================================================

@app.post(
    "/grievance/voice/submit",
    response_model=grievance.GrievanceResult,
)
def submit_voice_grievance(
    request: VoiceGrievanceSubmitRequest,
):
    supported_languages = {
        "en": "English",
        "ml": "Malayalam",
    }

    output_language = supported_languages.get(
        request.language
    )

    if output_language is None:
        raise HTTPException(
            status_code=400,
            detail="Unsupported language.",
        )

    # Step 1: Analyze the citizen-approved letter.
    try:
        result = grievance.analyze_grievance_text(
            letter=request.letter,
            output_language=output_language,
        )

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Grievance analysis failed: {error}",
        ) from error

    # Step 2: Generate the final PDF.
    try:
        pdf_bytes = grievance.generate_grievance_pdf(
            letter=request.letter,
            output_language=output_language,
        )

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"PDF generation failed: {error}",
        ) from error

    # Step 3: Register using the existing database workflow.
    name, _handles = grievance.DEPARTMENTS[
        result.department
    ]

    try:
        registration = database.register_grievance(
            department_code=result.department,
            original_filename="voice_grievance.pdf",
            document_bytes=pdf_bytes,
            summary=result.summary,
            description=result.description,
            department_reason=result.department_reason,
            citizen_name=result.citizen_name,
            original_language="unknown",
            response_language=request.language,
        )

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Grievance registration failed: {error}",
        ) from error

    # Step 4: Return the same response as file upload.
    return grievance.GrievanceResult(
        summary=result.summary,
        description=result.description,
        department=result.department,
        department_name=name,
        department_reason=result.department_reason,
        pages_read=1,
        citizen_name=result.citizen_name,
        grievance_id=registration["grievance_id"],
        department_slot=registration["department_slot"],
        status=registration["status"],
    )

# ============================================================
# BHASHINI TEXT-TO-SPEECH (MALAYALAM)
# ============================================================

BHASHINI_BASE_URL = os.getenv(
    "BHASHINI_BASE_URL", "https://meity-auth.ulcacontrib.org"
).rstrip("/")
BHASHINI_PIPELINE_ENDPOINT = "/ulca/apis/v0/model/getModelsPipeline"
# Set this to a pipeline ID that explicitly supports Malayalam TTS.
BHASHINI_PIPELINE_ID = os.getenv("BHASHINI_PIPELINE_ID", "").strip()


@lru_cache(maxsize=1)
def _get_bhashini_tts_config():
    user_id = os.getenv("BHASHINI_USER_ID", "").strip()
    api_key = os.getenv("BHASHINI_API_KEY", "").strip()

    if not user_id or not api_key or not BHASHINI_PIPELINE_ID:
        raise HTTPException(
            status_code=503,
            detail="Bhashini is not configured. Set BHASHINI_USER_ID, BHASHINI_API_KEY and a Malayalam-capable BHASHINI_PIPELINE_ID on the backend.",
        )

    try:
        response = requests.post(
            f"{BHASHINI_BASE_URL}{BHASHINI_PIPELINE_ENDPOINT}",
            headers={"userID": user_id, "ulcaApiKey": api_key,
                     "Content-Type": "application/json"},
            json={
                "pipelineTasks": [{"taskType": "tts"}],
                "pipelineRequestConfig": {"pipelineId": BHASHINI_PIPELINE_ID},
            },
            timeout=30,
        )
        response.raise_for_status()
        data = response.json()
    except requests.RequestException as error:
        raise HTTPException(
            status_code=502,
            detail="Could not retrieve the Bhashini TTS pipeline configuration. Check the backend credentials and pipeline ID.",
        ) from error
    except ValueError as error:
        raise HTTPException(status_code=502, detail="Bhashini returned an invalid pipeline configuration.") from error

    endpoint = data.get("pipelineInferenceAPIEndPoint") or {}
    callback_url = endpoint.get("callbackUrl")
    inference_key = endpoint.get("inferenceApiKey") or {}
    auth_name = inference_key.get("name")
    auth_value = inference_key.get("value")

    tts_task = next(
        (task for task in data.get("pipelineResponseConfig", [])
         if task.get("taskType") == "tts"),
        None,
    )
    configs = (tts_task or {}).get("config") or []
    tts_config = next(
        (item for item in configs
         if (item.get("language") or {}).get("sourceLanguage") == "ml"),
        None,
    )

    if not all([callback_url, auth_name, auth_value, tts_config, tts_config.get("serviceId")]):
        raise HTTPException(
            status_code=502,
            detail="The configured Bhashini pipeline does not provide a Malayalam TTS service. Verify that the selected pipeline supports Malayalam TTS.",
        )

    return callback_url, auth_name, auth_value, tts_config["serviceId"]


@app.post("/speech/tts")
def speech_text_to_speech(request: SpeechTTSRequest):
    callback_url, auth_name, auth_value, service_id = _get_bhashini_tts_config()
    payload = {
        "pipelineTasks": [{
            "taskType": "tts",
            "config": {
                "language": {"sourceLanguage": "ml"},
                "serviceId": service_id,
                "gender": os.getenv("BHASHINI_TTS_GENDER", "female"),
                "samplingRate": 8000,
            },
        }],
        "inputData": {"input": [{"source": request.text}]},
    }

    try:
        response = requests.post(
            callback_url,
            headers={auth_name: auth_value, "Accept": "*/*",
                     "Content-Type": "application/json"},
            json=payload,
            timeout=60,
        )
        response.raise_for_status()
        result = response.json()
    except requests.RequestException as error:
        raise HTTPException(status_code=502, detail="Bhashini speech generation request failed. Please try again.") from error
    except ValueError as error:
        raise HTTPException(status_code=502, detail="Bhashini returned an invalid speech response.") from error

    audio_content = None
    for task in result.get("pipelineResponse", []):
        if task.get("taskType") == "tts":
            audio_items = task.get("audio") or []
            if audio_items:
                audio_content = audio_items[0].get("audioContent")
                break

    if not audio_content:
        raise HTTPException(status_code=502, detail="Bhashini did not return Malayalam audio.")

    # Validate that the response contains valid base64 before sending it to the browser.
    try:
        base64.b64decode(audio_content, validate=True)
    except Exception as error:
        raise HTTPException(status_code=502, detail="Bhashini returned invalid audio data.") from error

    return {"audioContent": audio_content, "mimeType": "audio/wav", "language": "ml"}


# ============================================================
# 15. OFFICIAL GRIEVANCE MANAGEMENT API
# ============================================================

@app.get(
    "/official/grievances/summary",
    dependencies=[Depends(require_official)],
)
def official_grievance_summary():
    try:
        return database.get_grievance_counts()
    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Could not retrieve grievance counts: {error}",
        ) from error


@app.get(
    "/official/grievances",
    dependencies=[Depends(require_official)],
)
def official_list_grievances(
    department: str | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
):
    try:
        records = database.list_grievances(
            department_code=department,
            limit=limit,
            offset=offset,
        )

        return {
            "count": len(records),
            "limit": limit,
            "offset": offset,
            "grievances": records,
        }

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error),
        ) from error

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Could not retrieve grievances: {error}",
        ) from error


@app.get(
    "/official/grievances/search",
    dependencies=[Depends(require_official)],
)
def official_search_grievances(
    q: str = Query(min_length=1, max_length=200),
    department: str | None = None,
    limit: int = Query(default=50, ge=1, le=500),
):
    try:
        records = database.search_grievances(
            query=q,
            department_code=department,
            limit=limit,
        )

        return {
            "query": q,
            "count": len(records),
            "grievances": records,
        }

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error),
        ) from error

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Grievance search failed: {error}",
        ) from error


@app.get(
    "/official/grievances/id/{grievance_id}",
    dependencies=[Depends(require_official)],
)
def official_get_grievance(grievance_id: str):
    try:
        record = database.get_grievance_by_id(
            grievance_id
        )

        if record is None:
            raise HTTPException(
                status_code=404,
                detail="Grievance not found.",
            )

        record.pop("document_path", None)

        return record

    except HTTPException:
        raise

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Could not retrieve grievance: {error}",
        ) from error


@app.get(
    "/official/grievances/department/{department_code}/slot/{department_slot}",
    dependencies=[Depends(require_official)],
)
def official_get_grievance_by_slot(
    department_code: str,
    department_slot: int,
):
    try:
        record = database.get_grievance_by_department_slot(
            department_code,
            department_slot,
        )

        if record is None:
            raise HTTPException(
                status_code=404,
                detail="No grievance found for this department and slot.",
            )

        record.pop("document_path", None)

        return record

    except HTTPException:
        raise

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error),
        ) from error

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Could not retrieve grievance: {error}",
        ) from error


@app.get(
    "/official/grievances/id/{grievance_id}/document",
    dependencies=[Depends(require_official)],
)
def official_get_grievance_document(grievance_id: str):
    try:
        record = database.get_grievance_by_id(
            grievance_id
        )

        if record is None:
            raise HTTPException(
                status_code=404,
                detail="Grievance not found.",
            )

        relative_path = record.get("document_path")

        if not relative_path:
            raise HTTPException(
                status_code=404,
                detail="No document is associated with this grievance.",
            )

        storage_root = database.DEPARTMENT_STORAGE.resolve()

        document_path = (
            database.BASE_DIR / relative_path
        ).resolve()

        if not document_path.is_relative_to(storage_root):
            raise HTTPException(
                status_code=403,
                detail="Access to this document path is not allowed.",
            )

        if not document_path.is_file():
            raise HTTPException(
                status_code=404,
                detail="Original grievance document not found.",
            )

        media_type, _ = mimetypes.guess_type(
            str(document_path)
        )

        return FileResponse(
            path=document_path,
            media_type=media_type or "application/octet-stream",
            filename=document_path.name,
        )

    except HTTPException:
        raise

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Could not retrieve original document: {error}",
        ) from error


# ============================================================
# 16. OFFICIAL AI CHATBOT
# ============================================================

@app.post(
    "/official/chat",
    dependencies=[Depends(require_official)],
)
def official_chat(request: OfficialChatRequest):
    try:
        history = [
            message.model_dump()
            for message in request.history
        ]

        result = official_assistant.answer_official_question(
            question=request.question,
            history=history,
        )

        return result

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error),
        ) from error

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Official assistant error: {error}",
        ) from error


# ============================================================
# 17. UPDATE GRIEVANCE STATUS
# ============================================================

@app.patch(
    "/official/grievances/id/{grievance_id}/status",
    dependencies=[Depends(require_official)],
)
def official_update_grievance_status(
    grievance_id: str,
    request: GrievanceStatusRequest,
):
    require_database_management_action(
        request.security_password
    )

    try:
        record = database.update_grievance_status(
            grievance_id=grievance_id,
            new_status=request.status,
        )

        if record is None:
            raise HTTPException(
                status_code=404,
                detail="Grievance not found.",
            )

        return {
            "message": "Grievance status updated successfully.",
            "grievance_id": record["grievance_id"],
            "department_code": record["department_code"],
            "department_slot": record["department_slot"],
            "status": record["status"],
            "updated_at": record["updated_at"],
        }

    except HTTPException:
        raise

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error),
        ) from error

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Status update failed: {error}",
        ) from error


# ============================================================
# 18. OFFICIAL DATABASE MANAGEMENT
# ============================================================

@app.get(
    "/official/database/summary",
    dependencies=[
        Depends(require_official),
        Depends(require_database_management),
    ],
)
def official_database_summary():
    try:
        return database.get_grievance_counts()

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Could not retrieve database summary: {error}",
        ) from error


@app.get(
    "/official/database/grievances",
    dependencies=[
        Depends(require_official),
        Depends(require_database_management),
    ],
)
def official_database_list_grievances(
    department_code: str | None = None,
    status: str | None = None,
    search: str | None = Query(
        default=None,
        max_length=200,
    ),
    date_from: str | None = Query(
        default=None,
        max_length=10,
    ),
    date_to: str | None = Query(
        default=None,
        max_length=10,
    ),
    limit: int = Query(
        default=500,
        ge=1,
        le=500,
    ),
    offset: int = Query(
        default=0,
        ge=0,
    ),
):
    try:
        records = database.list_management_grievances(
            department_code=department_code,
            status=status,
            search=search,
            date_from=date_from,
            date_to=date_to,
            limit=limit,
            offset=offset,
        )

        return {
            "count": len(records),
            "grievances": records,
        }

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error),
        ) from error

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Could not list managed grievances: {error}",
        ) from error


@app.patch(
    "/official/database/grievances/{grievance_id}",
    dependencies=[
        Depends(require_official),
        Depends(require_database_management),
    ],
)
def official_database_update_grievance(
    grievance_id: str,
    request: ManagementGrievanceUpdateRequest,
):
    require_database_management_action(
        request.security_password
    )

    try:
        record = database.update_grievance_record(
            grievance_id=grievance_id,
            citizen_name=request.citizen_name,
            summary=request.summary,
            description=request.description,
            department_reason=request.department_reason,
            status=request.status,
        )

        if record is None:
            raise HTTPException(
                status_code=404,
                detail="Grievance not found.",
            )

        record.pop("document_path", None)

        return {
            "message": "Grievance updated successfully.",
            "record": record,
        }

    except HTTPException:
        raise

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error),
        ) from error

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Could not update grievance: {error}",
        ) from error


@app.post(
    "/official/database/grievances/delete-selected",
    dependencies=[
        Depends(require_official),
        Depends(require_database_management),
    ],
)
def official_database_delete_selected(
    request: ManagementDeleteSelectedRequest,
):
    require_database_management_action(
        request.security_password
    )

    try:
        result = database.delete_grievances_by_ids(
            request.grievance_ids
        )

        return {
            "message": "Selected grievances deleted.",
            **result,
        }

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error),
        ) from error

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Could not delete selected grievances: {error}",
        ) from error


@app.post(
    "/official/database/grievances/delete-filtered",
    dependencies=[
        Depends(require_official),
        Depends(require_database_management),
    ],
)
def official_database_delete_filtered(
    request: ManagementDeleteFilteredRequest,
):
    require_database_management_action(
        request.security_password
    )

    if not any((
        request.department_code,
        request.status,
        request.date_from,
        request.date_to,
    )):
        raise HTTPException(
            status_code=400,
            detail=(
                "Choose a department, status or date range "
                "before filtered deletion."
            ),
        )

    try:
        result = database.delete_grievances_by_filters(
            department_code=request.department_code,
            status=request.status,
            date_from=request.date_from,
            date_to=request.date_to,
        )

        return {
            "message": "Filtered grievances deleted.",
            **result,
        }

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error),
        ) from error

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Could not delete filtered grievances: {error}",
        ) from error


@app.post(
    "/official/database/clear-all",
    dependencies=[
        Depends(require_official),
        Depends(require_database_management),
    ],
)
def official_database_clear_all(
    request: ManagementClearAllRequest,
):
    require_database_management_action(
        request.security_password
    )

    if request.confirmation != "DELETE ALL GRIEVANCES":
        raise HTTPException(
            status_code=400,
            detail="Type DELETE ALL GRIEVANCES exactly to confirm.",
        )

    try:
        result = database.clear_all_grievances()

        storage_root = Path(
            database.DEPARTMENT_STORAGE
        ).resolve()

        storage_root.mkdir(
            parents=True,
            exist_ok=True,
        )

        orphan_items_removed = 0
        cleanup_errors = list(
            result.get("cleanup_errors", [])
        )

        for department in database.DEPARTMENTS:
            department_folder = (
                storage_root / department
            )

            if department_folder.is_symlink():
                cleanup_errors.append(
                    f"Skipped symbolic-link department folder: {department}"
                )
                continue

            department_folder.mkdir(
                parents=True,
                exist_ok=True,
            )

            for item in department_folder.iterdir():
                try:
                    if item.is_symlink() or item.is_file():
                        item.unlink()

                    elif item.is_dir():
                        shutil.rmtree(item)

                    orphan_items_removed += 1

                except OSError as error:
                    cleanup_errors.append(
                        f"{item.name}: {error}"
                    )

        result["orphan_items_removed"] = (
            orphan_items_removed
        )

        result["cleanup_errors"] = cleanup_errors

        result["message"] = (
            "All grievance database records have been cleared."
        )

        return result

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Could not clear the grievance database: {error}",
        ) from error

<<<<<<< HEAD
=======
    if not audio_bytes:
        raise HTTPException(
            status_code=400,
            detail="Audio file is empty."
        )

    if len(audio_bytes) > 15 * 1024 * 1024:
        raise HTTPException(
            status_code=400,
            detail="Audio file exceeds 15 MB."
        )

    suffix = Path(file.filename or "recording.wav").suffix

    with tempfile.NamedTemporaryFile(
        suffix=suffix,
        delete=False
    ) as temp_file:
        temp_file.write(audio_bytes)
        temp_path = temp_file.name

    try:
        transcription = transcribe_audio(temp_path)

        return {
            "language": "ml",
            "transcription": transcription
        }

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Speech recognition failed: {str(error)}"
        )

    finally:
        if os.path.exists(temp_path):
            os.remove(temp_path)



# ============================================================
# BHASHINI MALAYALAM TEXT-TO-SPEECH
# ============================================================

from pydantic import BaseModel, Field
import base64


class BhashiniTTSRequest(BaseModel):
    text: str = Field(min_length=1, max_length=3000)


def get_bhashini_pipeline_config():
    user_id = os.getenv("BHASHINI_USER_ID")
    api_key = os.getenv("BHASHINI_ULCA_API_KEY")
    pipeline_id = os.getenv("BHASHINI_PIPELINE_ID")

    if not all([user_id, api_key, pipeline_id]):
        raise HTTPException(
            status_code=500,
            detail="BHASHINI configuration is incomplete."
        )

    response = requests.post(
        "https://meity-auth.ulcacontrib.org/ulca/apis/v0/model/getModelsPipeline",
        headers={
            "userID": user_id,
            "ulcaApiKey": api_key,
            "Content-Type": "application/json"
        },
        json={
            "pipelineTasks": [{"taskType": "tts"}],
            "pipelineRequestConfig": {"pipelineId": pipeline_id}
        },
        timeout=30
    )

    response.raise_for_status()
    data = response.json()

    endpoint = data.get("pipelineInferenceAPIEndPoint", {})
    inference_key = endpoint.get("inferenceApiKey", {})

    service_id = None

    for task in data.get("pipelineResponseConfig", []):
        if task.get("taskType") == "tts":
            for config in task.get("config", []):
                if config.get("language", {}).get("sourceLanguage") == "ml":
                    service_id = config.get("serviceId")
                    break

    if not endpoint.get("callbackUrl") or not inference_key.get("name") or not inference_key.get("value") or not service_id:
        raise HTTPException(
            status_code=502,
            detail="Malayalam TTS configuration is incomplete."
        )

    return {
        "callback_url": endpoint["callbackUrl"],
        "auth_name": inference_key["name"],
        "auth_value": inference_key["value"],
        "service_id": service_id
    }


@app.post("/speech/bhashini/tts")
def bhashini_malayalam_tts(request: BhashiniTTSRequest):

    try:
        config = get_bhashini_pipeline_config()

        response = requests.post(
            config["callback_url"],
            headers={
                config["auth_name"]: config["auth_value"],
                "Content-Type": "application/json"
            },
            json={
                "pipelineTasks": [
                    {
                        "taskType": "tts",
                        "config": {
                            "language": {
                                "sourceLanguage": "ml"
                            },
                            "serviceId": config["service_id"],
                            "gender": "female",
                            "samplingRate": 8000
                        }
                    }
                ],
                "inputData": {
                    "input": [
                        {"source": request.text}
                    ]
                }
            },
            timeout=60
        )

        response.raise_for_status()
        result = response.json()

        audio = (
            result.get("pipelineResponse", [{}])[0]
            .get("audio", [{}])[0]
            .get("audioContent")
        )

        if not audio:
            raise HTTPException(
                status_code=502,
                detail="BHASHINI did not return audio."
            )

        return {
            "audio_base64": audio,
            "mime_type": "audio/wav"
        }

    except HTTPException:
        raise
    except requests.RequestException as error:
        raise HTTPException(
            status_code=502,
            detail=f"BHASHINI request failed: {error}"
        ) from error
    except (ValueError, KeyError, IndexError) as error:
        raise HTTPException(
            status_code=502,
            detail="Could not process BHASHINI audio response."
        ) from error
>>>>>>> d807169 (Bhashini Update)
