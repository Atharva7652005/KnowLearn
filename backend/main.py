"""FastAPI entry point for the KnowLearn processing pipeline."""

from __future__ import annotations

import logging
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal
from uuid import uuid4

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile, status
from fastapi.responses import FileResponse, JSONResponse
from starlette.background import BackgroundTask
from fastapi.concurrency import run_in_threadpool
from pydantic import AnyHttpUrl, BaseModel, Field, ValidationError

import pptx_translator

from content_store import ContentRecord, LearningStore
from model_pipeline import (
    ProcessingError,
    answer_from_transcript,
    fetch_youtube_transcript,
    generate_detailed_summary,
    generate_flashcards,
    generate_notes,
    generate_quiz_questions,
    translate_transcript,
)
from speech_to_text import MediaTranscriptionError, transcribe_media

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("knowlearn.api")

app = FastAPI(title="KnowLearn API", version="1.0.0")

INTERNAL_SERVICE_SECRET = os.getenv("INTERNAL_SERVICE_SECRET", "knowlearn_internal_secret_default")

@app.middleware("http")
async def verify_internal_secret(request: Request, call_next):
    # Public endpoints (health probes and OpenAPI docs)
    if request.url.path in ["/health", "/docs", "/openapi.json", "/redoc"]:
        return await call_next(request)
    
    secret = request.headers.get("X-Internal-Secret")
    if not secret or secret != INTERNAL_SERVICE_SECRET:
        return JSONResponse(
            status_code=status.HTTP_401_UNAUTHORIZED,
            content={"detail": "Unauthorized internal service request."}
        )
    return await call_next(request)

store = LearningStore()
MAX_UPLOAD_BYTES = 200 * 1024 * 1024
ALLOWED_MEDIA_EXTENSIONS = {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac", ".mp4", ".mov", ".mkv", ".webm"}
DEFAULT_QUESTION = "Summarize this educational content in 3 concise lines."

class YouTubeProcessRequest(BaseModel):
    url: AnyHttpUrl = Field(description="A YouTube watch, short, embed, or youtu.be URL.")
    question: str = Field(default=DEFAULT_QUESTION, min_length=3, max_length=2000)

class ProcessResponse(BaseModel):
    request_id: str
    content_id: str
    input_type: str
    transcript: str
    answer: str
    retrieved_context: list[str]


class TranscriptUrlRequest(BaseModel):
    youtube_url: AnyHttpUrl


class TranscriptResponse(BaseModel):
    content_id: str
    source_type: Literal["youtube_url", "media_upload"]
    original_transcript: str
    english_translation: str | None = None
    language: str


class ContentRequest(BaseModel):
    content_id: str = Field(min_length=1)
    model: str = Field(default="openai/gpt-4o-mini")

class TranslateRequest(BaseModel):
    transcript: str = Field(min_length=10)
    target_language: str = Field(min_length=2)
    model: str = Field(default="openai/gpt-4o-mini")

class TranslateResponse(BaseModel):
    translation: str


class ChatRequest(ContentRequest):
    question: str = Field(min_length=3, max_length=2000)
    previous_feedback: list[str] | None = None


class GeneralChatRequest(BaseModel):
    question: str = Field(min_length=3, max_length=2000)
    model: str = Field(default="openai/gpt-4o-mini")


class QuizRequest(ContentRequest):
    count: int = Field(default=5, ge=1, le=30)


class FlashcardRequest(ContentRequest):
    count: int = Field(default=8, ge=1, le=30)


class QuizAnswer(BaseModel):
    question_id: str
    answer: str


class EvaluateRequest(BaseModel):
    quiz_id: str = Field(min_length=1)
    answers: list[QuizAnswer] = Field(min_length=1)


@app.get("/health", tags=["Health"])
def health() -> dict[str, str]:
    """Return service health for deployment checks."""
    return {"status": "ok"}


def _pipeline_error(exc: Exception) -> HTTPException:

    if isinstance(exc, ValidationError):
        return HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=exc.errors())

    if isinstance(exc, (ProcessingError, MediaTranscriptionError)):
        error_msg = str(exc).lower()
        if "429" in error_msg or "resource_exhausted" in error_msg or "too many requests" in error_msg or "quota" in error_msg:
            return HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="AI processing limit exceeded. Please try again later.")
        if "403" in error_msg or "permission_denied" in error_msg:
            return HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="AI API Key is unauthorized or the specified model is restricted (403 Forbidden).")
        return HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc))

    logger.exception("Unexpected processing failure")

    return HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Processing failed unexpectedly.")


def _content_or_404(content_id: str) -> ContentRecord:

    record = store.get_content(content_id)

    if not record:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Content was not found or has expired.")

    return record


async def _save_uploaded_transcript(file: UploadFile) -> tuple[str, str]:

    filename = file.filename or "upload"

    extension = Path(filename).suffix.lower()

    if extension not in ALLOWED_MEDIA_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"Unsupported media type. Supported extensions: {', '.join(sorted(ALLOWED_MEDIA_EXTENSIONS))}.",
        )

    with TemporaryDirectory(prefix="knowlearn-") as directory:
        media_path = Path(directory) / f"upload{extension}"
        size = 0
        with media_path.open("wb") as destination:
            while chunk := await file.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_UPLOAD_BYTES:
                    raise HTTPException(
                        status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                        detail="Upload exceeds the 200 MB MVP limit.",
                    )
                destination.write(chunk)

        return await run_in_threadpool(transcribe_media, media_path)


@app.post("/transcript", response_model=TranscriptResponse, tags=["Learning workflow"])
async def create_transcript(request: Request) -> TranscriptResponse:
    """Create a transcript from JSON YouTube input or multipart media input.

    Send JSON with `youtube_url` and `language`, or multipart
    form data with `file` and `language`.
    """
    content_type = request.headers.get("content-type", "")

    try:
        if content_type.startswith("application/json"):
            payload = TranscriptUrlRequest.model_validate(await request.json())
            transcript, detected_language = await run_in_threadpool(fetch_youtube_transcript, str(payload.youtube_url))
            source_type = "youtube_url"
        elif content_type.startswith("multipart/form-data"):
            form = await request.form()
            file = form.get("file")
            if not hasattr(file, "read"):
                raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Provide a media file in the 'file' field.")
            transcript, detected_language = await _save_uploaded_transcript(file)
            source_type = "media_upload"
            await file.close()
        else:
            raise HTTPException(
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                detail="Use application/json for a YouTube URL or multipart/form-data for an uploaded file.",
            )
            
        is_english = detected_language.lower() in {"en", "en-us", "en-gb", "en-au"}
        translation = transcript if is_english else await run_in_threadpool(translate_transcript, transcript, "English")
    except HTTPException:
        raise
    except Exception as exc:
        raise _pipeline_error(exc) from exc

    content_id = store.add_content(ContentRecord(transcript=transcript, source_type=source_type, translation=translation))

    logger.info("Created transcript content %s", content_id)

    return TranscriptResponse(
        content_id=content_id,
        source_type=source_type,
        original_transcript=transcript,
        english_translation=translation,
        language=detected_language,
    )


@app.post("/summary", tags=["Learning workflow"])
async def create_summary(request: ContentRequest) -> dict[str, str]:
    """Generate a detailed, structured summary for previously transcribed content."""

    record = _content_or_404(request.content_id)

    try:
        summary = await run_in_threadpool(generate_detailed_summary, record.transcript, request.model)
    except Exception as exc:
        raise _pipeline_error(exc) from exc

    record.summary = summary
    store.update_content(request.content_id, record)

    return {"content_id": request.content_id, "summary": summary}


@app.post("/chat", tags=["Learning workflow"])
async def chat(request: ChatRequest) -> dict[str, str | list[str]]:
    """Answer a question using retrieved context from the original transcript only."""

    record = _content_or_404(request.content_id)

    try:
        answer, context = await run_in_threadpool(answer_from_transcript, record.transcript, request.question, request.previous_feedback, request.content_id, request.model)
    except Exception as exc:
        raise _pipeline_error(exc) from exc
    return {"content_id": request.content_id, "answer": answer, "retrieved_context": context}


@app.post("/general_chat", tags=["Learning workflow"])
async def general_chat(request: GeneralChatRequest) -> dict[str, str]:
    """Answer a general knowledge question using the LLM with optional DuckDuckGo web search."""
    from web_search import answer_general_question
    try:
        answer = await run_in_threadpool(answer_general_question, request.question, request.model)
    except Exception as exc:
        raise _pipeline_error(exc) from exc
    return {"answer": answer}


@app.post("/quiz", tags=["Learning workflow"])
async def create_quiz(request: QuizRequest) -> dict[str, object]:
    """Generate transcript-grounded MCQs; correct answers are kept server-side."""

    record = _content_or_404(request.content_id)

    try:
        generated_questions = await run_in_threadpool(generate_quiz_questions, record.transcript, request.count, request.model)
    except Exception as exc:
        raise _pipeline_error(exc) from exc

    questions = []

    for index, question in enumerate(generated_questions, start=1):
        question["question_id"] = f"q{index}"
        questions.append(question)

    quiz_id = store.add_quiz(request.content_id, questions)

    public_questions = [
        {key: value for key, value in question.items() if key in {"question_id", "question", "options", "concept", "correct_answer", "explanation"}}
        for question in questions
    ]

    return {"quiz_id": quiz_id, "content_id": request.content_id, "questions": public_questions}


@app.post("/notes", tags=["Learning workflow"])
async def create_notes(request: ContentRequest) -> dict[str, str]:
    """Generate English study notes from the original transcript."""
    record = _content_or_404(request.content_id)
    try:
        notes = await run_in_threadpool(generate_notes, record.transcript, request.model)
    except Exception as exc:
        raise _pipeline_error(exc) from exc
    return {"content_id": request.content_id, "notes": notes}


@app.post("/flashcards", tags=["Learning workflow"])
async def create_flashcards(request: FlashcardRequest) -> dict[str, object]:
    """Generate English flashcards from the original transcript."""
    record = _content_or_404(request.content_id)
    try:
        flashcards = await run_in_threadpool(generate_flashcards, record.transcript, request.count, request.model)
    except Exception as exc:
        raise _pipeline_error(exc) from exc
    return {"content_id": request.content_id, "flashcards": flashcards}


@app.post("/evaluate", tags=["Learning workflow"])
async def evaluate_quiz(request: EvaluateRequest) -> dict[str, object]:
    """Evaluate submitted quiz answers and return performance-based grasping estimates."""

    quiz = store.get_quiz(request.quiz_id)

    if not quiz:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quiz was not found or has expired.")

    submitted = {answer.question_id: answer.answer.strip().casefold() for answer in request.answers}

    concept_scores: dict[str, list[bool]] = {}

    results = []

    for question in quiz.questions:
        is_correct = submitted.get(question["question_id"], "") == question["correct_answer"].strip().casefold()
        concept_scores.setdefault(question["concept"], []).append(is_correct)
        results.append({"question_id": question["question_id"], "correct": is_correct, "concept": question["concept"], "explanation": question["explanation"]})

    correct_count = sum(result["correct"] for result in results)

    accuracy = round((correct_count / len(quiz.questions)) * 100, 2)

    concept_accuracy = {concept: round((sum(scores) / len(scores)) * 100, 2) for concept, scores in concept_scores.items()}

    weak_areas = [concept for concept, score in concept_accuracy.items() if score < 70]

    suggestions = (
        [f"Review the transcript sections covering: {', '.join(weak_areas)}, then attempt another focused quiz."]
        if weak_areas else ["Strong performance across assessed concepts. Revisit the summary and try a more difficult quiz."]
    )

    return {
        "quiz_id": request.quiz_id,
        "content_id": quiz.content_id,
        "accuracy_percent": accuracy,
        "estimated_grasping_level": "strong" if accuracy >= 80 else "developing" if accuracy >= 50 else "needs_revision",
        "concept_accuracy": concept_accuracy,
        "weak_areas": weak_areas,
        "improvement_suggestions": suggestions,
        "results": results,
        "disclaimer": "This is an estimated grasping level based on quiz performance, not a measure of cognitive ability.",
    }


async def _build_response(transcript: str, question: str, input_type: str, request_id: str) -> ProcessResponse:
    answer, context = await run_in_threadpool(answer_from_transcript, transcript, question)
    content_id = store.add_content(ContentRecord(transcript=transcript, source_type=input_type))

    return ProcessResponse(
        request_id=request_id,
        content_id=content_id,
        input_type=input_type,
        transcript=transcript,
        answer=answer,
        retrieved_context=context,
    )


@app.post("/api/v1/process/youtube", response_model=ProcessResponse, tags=["Processing"])
async def process_youtube(request: YouTubeProcessRequest) -> ProcessResponse:
    """Fetch a YouTube caption transcript and answer a grounded question about it."""
    request_id = str(uuid4())
    try:
        transcript, detected_language = await run_in_threadpool(fetch_youtube_transcript, str(request.url))
        response = await _build_response(transcript, request.question, "youtube_url", request_id)
    except Exception as exc:
        raise _pipeline_error(exc) from exc

    logger.info("Processed YouTube request %s", request_id)

    return response


@app.post("/api/v1/process/media", response_model=ProcessResponse, tags=["Processing"])
async def process_media(
    file: UploadFile = File(..., description="Audio or video file no longer than 30 minutes."),
    language: str = Form(default="en-US", min_length=2, max_length=10),
    question: str = Form(default=DEFAULT_QUESTION, min_length=3, max_length=2000),
) -> ProcessResponse:
    """Transcribe uploaded audio/video and answer a grounded question about it."""

    filename = file.filename or "upload"

    extension = Path(filename).suffix.lower()

    if extension not in ALLOWED_MEDIA_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"Unsupported media type. Supported extensions: {', '.join(sorted(ALLOWED_MEDIA_EXTENSIONS))}.",
        )

    request_id = str(uuid4())

    try:
        with TemporaryDirectory(prefix="knowlearn-") as directory:
            media_path = Path(directory) / f"upload{extension}"
            size = 0
            with media_path.open("wb") as destination:
                while chunk := await file.read(1024 * 1024):
                    size += len(chunk)
                    if size > MAX_UPLOAD_BYTES:
                        raise HTTPException(
                            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                            detail="Upload exceeds the 200 MB MVP limit.",
                        )
                    destination.write(chunk)
            transcript, detected_language = await run_in_threadpool(transcribe_media, media_path)
            response = await _build_response(transcript, question, "media_upload", request_id)
    except HTTPException:
        raise
    except Exception as exc:
        raise _pipeline_error(exc) from exc
    finally:
        await file.close()

    logger.info("Processed media request %s", request_id)

    return response

def _cleanup_paths(*paths):
    for p in paths:
        if p:
            try:
                if os.path.exists(p):
                    os.remove(p)
            except Exception:
                pass

@app.post("/document/translate")
async def handle_document_translate(file: UploadFile = File(...), target_language: str = Form(...), model: str = Form("openai/gpt-5.6-luna")):
    """Accepts PPTX/DOCX files and returns translated version."""
    import importlib
    import tempfile
    ext = Path(file.filename or "upload.pptx").suffix.lower()
    if ext not in [".pptx", ".docx"]:
        raise HTTPException(415, "Only .pptx and .docx files are supported.")

    temp_path = None
    out_path = None
    try:
        content = await file.read()
        # Save input file to temp
        fd, temp_path = tempfile.mkstemp(suffix=ext)
        with os.fdopen(fd, 'wb') as f:
            f.write(content)
            
        # Create output path
        out_fd, out_path = tempfile.mkstemp(suffix=ext)
        os.close(out_fd)
        
        # Translate
        if ext == ".pptx":
            pptx_translator = importlib.import_module("pptx_translator")
            await run_in_threadpool(pptx_translator.extract_and_translate_pptx, temp_path, out_path, target_language, model)
        elif ext == ".docx":
            docx_translator = importlib.import_module("docx_translator")
            await run_in_threadpool(docx_translator.extract_and_translate_docx, temp_path, out_path, target_language, model)
        
        return FileResponse(out_path, filename=f"Translated_{file.filename}", background=BackgroundTask(_cleanup_paths, temp_path, out_path))
    except Exception as e:
        _cleanup_paths(temp_path, out_path)
        logging.exception("Document translation failed.")
        raise HTTPException(500, f"Translation failed: {str(e)}")

@app.post('/translate')
async def translate_content(request: TranslateRequest) -> TranslateResponse:
    try:
        # logger.info(f"Received target_language: {request.target_language}")
        translation = await run_in_threadpool(translate_transcript, request.transcript, request.target_language, request.model)
        return TranslateResponse(translation=translation)
    except ProcessingError as e:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(e))
    except Exception as exc:
        logger.error('Failed to translate content: %s', exc)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail='An unexpected error occurred.')


