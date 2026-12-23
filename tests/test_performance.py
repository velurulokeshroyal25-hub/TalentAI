"""Performance & latency benchmarks for the TalentAI event-driven pipeline."""

from __future__ import annotations

import shutil
import time
from pathlib import Path

from models.database import list_activity_logs
from services.pipeline import process_resume_upload


def test_pipeline_latency_across_all_formats(app, seeded_users, sample_resume_dir: Path, tmp_path: Path):
    db_path = app.config["DATABASE_PATH"]
    alice = seeded_users["alice"]
    samples = [
        ("maya_lin_senior_backend.txt", "txt"),
        ("arjun_mehta_ml_engineer.docx", "docx"),
        ("claire_dupont_fullstack.pdf", "pdf"),
    ]

    timings_ms: list[float] = []
    for iteration in range(3):
        for fname, ext in samples:
            src = sample_resume_dir / fname
            copy_name = f"bench_{iteration}_{fname}"
            dst = tmp_path / copy_name
            shutil.copy2(src, dst)

            t0 = time.perf_counter()
            record = process_resume_upload(
                db_path=db_path,
                file_path=dst,
                original_filename=fname,
                stored_filename=copy_name,
                file_type=ext,
                file_size_bytes=dst.stat().st_size,
                owner_id=alice["id"],
                owner_email=alice["email"],
            )
            elapsed_ms = (time.perf_counter() - t0) * 1000
            timings_ms.append(elapsed_ms)
            assert record["status"] == "processed"

    avg_ms = sum(timings_ms) / len(timings_ms)
    max_ms = max(timings_ms)
    # Real-time target: well under 500 ms average and 1500 ms worst-case per resume
    assert avg_ms < 500.0, f"Average processing latency too high: {avg_ms:.2f} ms"
    assert max_ms < 1500.0, f"Max processing latency too high: {max_ms:.2f} ms"

    # Confirm all 5 pipeline events fired per resume (9 * 5 = 45 events)
    logs = list_activity_logs(db_path, limit=100)
    assert len(logs) == 45
