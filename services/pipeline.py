"""Event-driven resume processing pipeline with pub/sub EventBus and audit logging."""

from __future__ import annotations

import time
import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from models.database import insert_candidate, log_activity
from services.extractor import ExtractionError, extract_text
from services.parser import parse_resume
from services.scorer import score_resume


@dataclass
class PipelineEvent:
    """Typed event emitted across the TalentAI processing workflow."""

    event_type: str
    stage: str
    correlation_id: str
    user_id: int | None
    user_email: str | None
    message: str
    status: str = "success"
    duration_ms: float | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


Subscriber = Callable[[PipelineEvent], None]


class EventBus:
    """Lightweight in-process event bus mirroring AWS EventBridge / SNS pub-sub."""

    def __init__(self) -> None:
        self._subscribers: dict[str, list[Subscriber]] = defaultdict(list)

    def subscribe(self, event_type: str, handler: Subscriber) -> None:
        self._subscribers[event_type].append(handler)

    def publish(self, event: PipelineEvent) -> None:
        for handler in self._subscribers.get(event.event_type, []):
            handler(event)
        for handler in self._subscribers.get("*", []):
            handler(event)


def build_event_bus(db_path: str) -> EventBus:
    """Create an EventBus wired with persistent activity logging."""
    bus = EventBus()

    def audit_log_handler(event: PipelineEvent) -> None:
        log_activity(
            db_path=db_path,
            event_type=event.event_type,
            stage=event.stage,
            message=event.message,
            status=event.status,
            user_id=event.user_id,
            user_email=event.user_email,
            correlation_id=event.correlation_id,
            duration_ms=event.duration_ms,
            metadata=event.metadata,
        )

    bus.subscribe("*", audit_log_handler)
    return bus


def process_resume_upload(
    db_path: str,
    file_path: str | Path,
    original_filename: str,
    stored_filename: str,
    file_type: str,
    file_size_bytes: int,
    owner_id: int,
    owner_email: str,
) -> dict[str, Any]:
    """Execute the full event-driven pipeline for an uploaded resume.

    Stages:
        1. RESUME_UPLOADED  (S3 ObjectCreated equivalent)
        2. TEXT_EXTRACTED   (PyPDF2 / python-docx / UTF-8 extractor)
        3. PROFILE_PARSED   (Regex NLP engine with 24-skill vocabulary)
        4. TALENT_SCORED    (Impact, Brevity, Style, Soft Skills model)
        5. RECORD_PERSISTED (SQLite / RDS persistence)
    """
    correlation_id = uuid.uuid4().hex[:12]
    bus = build_event_bus(db_path)
    pipeline_start = time.perf_counter()

    bus.publish(
        PipelineEvent(
            event_type="RESUME_UPLOADED",
            stage="Ingest",
            correlation_id=correlation_id,
            user_id=owner_id,
            user_email=owner_email,
            message=f"Uploaded '{original_filename}' ({file_type.upper()}, {file_size_bytes} bytes).",
            metadata={"filename": original_filename, "file_type": file_type, "size_bytes": file_size_bytes},
        )
    )

    try:
        # Stage 2: Extract text
        t0 = time.perf_counter()
        raw_text, normalized_type = extract_text(file_path, file_type=file_type)
        extract_ms = round((time.perf_counter() - t0) * 1000, 2)
        bus.publish(
            PipelineEvent(
                event_type="TEXT_EXTRACTED",
                stage="Extract",
                correlation_id=correlation_id,
                user_id=owner_id,
                user_email=owner_email,
                duration_ms=extract_ms,
                message=f"Extracted {len(raw_text)} characters from {normalized_type.upper()} file.",
                metadata={"char_count": len(raw_text), "file_type": normalized_type},
            )
        )

        # Stage 3: Regex NLP parse
        t0 = time.perf_counter()
        parsed = parse_resume(raw_text, filename=original_filename)
        parse_ms = round((time.perf_counter() - t0) * 1000, 2)
        bus.publish(
            PipelineEvent(
                event_type="PROFILE_PARSED",
                stage="Parse",
                correlation_id=correlation_id,
                user_id=owner_id,
                user_email=owner_email,
                duration_ms=parse_ms,
                message=(
                    f"Parsed '{parsed['extracted_name']}' with {parsed['skill_count']}/24 technical skills."
                ),
                metadata={
                    "name": parsed["extracted_name"],
                    "email_found": bool(parsed["extracted_email"]),
                    "phone_found": bool(parsed["extracted_phone"]),
                    "skill_count": parsed["skill_count"],
                },
            )
        )

        # Stage 4: Multi-dimensional scoring
        t0 = time.perf_counter()
        scores = score_resume(raw_text, parsed)
        score_ms = round((time.perf_counter() - t0) * 1000, 2)
        bus.publish(
            PipelineEvent(
                event_type="TALENT_SCORED",
                stage="Score",
                correlation_id=correlation_id,
                user_id=owner_id,
                user_email=owner_email,
                duration_ms=score_ms,
                message=f"Scored {scores['overall_score']}/100 ({scores['tier']}).",
                metadata={
                    "overall_score": scores["overall_score"],
                    "impact": scores["impact_score"],
                    "brevity": scores["brevity_score"],
                    "style": scores["style_score"],
                    "soft_skills": scores["soft_skills_score"],
                    "tier": scores["tier"],
                },
            )
        )

        # Stage 5: Persist structured candidate profile
        total_ms = round((time.perf_counter() - pipeline_start) * 1000, 2)
        record = insert_candidate(
            db_path,
            {
                "owner_id": owner_id,
                "correlation_id": correlation_id,
                "original_filename": original_filename,
                "stored_filename": stored_filename,
                "file_type": normalized_type,
                "file_size_bytes": file_size_bytes,
                "raw_text": raw_text,
                **parsed,
                **scores,
                "processing_ms": total_ms,
                "status": "processed",
            },
        )
        bus.publish(
            PipelineEvent(
                event_type="RECORD_PERSISTED",
                stage="Persist",
                correlation_id=correlation_id,
                user_id=owner_id,
                user_email=owner_email,
                duration_ms=total_ms,
                message=f"Candidate #{record['id']} saved in {total_ms} ms.",
                metadata={"candidate_id": record["id"], "processing_ms": total_ms},
            )
        )
        return record

    except ExtractionError as exc:
        bus.publish(
            PipelineEvent(
                event_type="PIPELINE_FAILED",
                stage="Extract",
                status="error",
                correlation_id=correlation_id,
                user_id=owner_id,
                user_email=owner_email,
                message=f"Extraction failed for '{original_filename}': {exc}",
                metadata={"filename": original_filename},
            )
        )
        raise
    except Exception as exc:
        bus.publish(
            PipelineEvent(
                event_type="PIPELINE_FAILED",
                stage="Pipeline",
                status="error",
                correlation_id=correlation_id,
                user_id=owner_id,
                user_email=owner_email,
                message=f"Unexpected pipeline failure for '{original_filename}': {exc}",
                metadata={"filename": original_filename},
            )
        )
        raise
