"""Unit and safety tests for genuine image-based visual evidence assessment."""

from __future__ import annotations

import hashlib
import io
import json
import sqlite3
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
import requests
from PIL import Image

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src import reports, vision
from src.vision import (
    VisionAssessmentClient,
    VisionAssessmentResult,
    _prepare_image_base64,
    format_narrative_summary,
)


def create_test_image_bytes(width: int = 100, height: int = 100, format: str = "JPEG") -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), color="blue").save(buffer, format=format)
    return buffer.getvalue()


@pytest.fixture(autouse=True)
def isolated_reports_runtime(tmp_path, monkeypatch):
    monkeypatch.setattr(reports, "REPORTS_DB_PATH", tmp_path / "reports.db")
    monkeypatch.setattr(reports, "UPLOADS_DIR", tmp_path / "uploads")
    reports.init_reports_db()


def test_prepare_image_base64_resizes_oversized_image():
    large_bytes = create_test_image_bytes(width=2000, height=1500, format="JPEG")
    encoded = _prepare_image_base64(large_bytes)
    assert isinstance(encoded, str)
    assert len(encoded) > 0

    # Verify decoded image dimensions are clamped to MAX_VISION_DIMENSION (1024)
    import base64
    decoded_bytes = base64.b64decode(encoded)
    with Image.open(io.BytesIO(decoded_bytes)) as img:
        assert max(img.size) <= vision.MAX_VISION_DIMENSION


def test_format_narrative_summary_handles_all_categories():
    s1 = format_narrative_summary(
        "possible_breeding_evidence",
        "High",
        ["standing water in discarded tire", "open bucket"],
        "medium",
        ["larvae not visible"],
    )
    assert "Possible mosquito breeding evidence identified" in s1
    assert "Visible Features: standing water in discarded tire, open bucket" in s1
    assert "Assessed Visual Risk: High" in s1
    assert "field verification" in s1

    s2 = format_narrative_summary(
        "indeterminate",
        "Indeterminate",
        [],
        "low",
        [],
    )
    assert "Visual assessment is indeterminate or inconclusive" in s2


def test_valid_model_response_parsing():
    client = VisionAssessmentClient(base_url="http://localhost:11434")
    mock_json_response = json.dumps({
        "assessment": "possible_breeding_evidence",
        "risk": "High",
        "evidence": ["open puddle", "discarded plastic container with water"],
        "confidence": "high",
        "limitations": ["larvae not clearly resolved at this distance"],
    })

    with patch("src.vision.requests.post") as mock_post:
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"response": mock_json_response}
        mock_post.return_value = mock_resp

        img_bytes = create_test_image_bytes()
        result = client.assess_image(img_bytes, user_notes="Open puddle on street")

        assert result.success is True
        assert result.assessment == "possible_breeding_evidence"
        assert result.risk == "High"
        assert len(result.evidence) == 2
        assert result.confidence == "high"
        assert "Possible mosquito breeding evidence identified" in result.narrative_summary


def test_markdown_wrapped_json_parsing():
    client = VisionAssessmentClient(base_url="http://localhost:11434")
    raw_markdown = (
        "Here is the visual analysis in JSON:\n```json\n"
        '{\n  "assessment": "potential_breeding_environment",\n  "risk": "Medium",\n'
        '  "evidence": ["clogged storm drain"],\n  "confidence": "medium",\n'
        '  "limitations": ["dim lighting"]\n}\n```'
    )

    with patch("src.vision.requests.post") as mock_post:
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"response": raw_markdown}
        mock_post.return_value = mock_resp

        result = client.assess_image(create_test_image_bytes())
        assert result.success is True
        assert result.assessment == "potential_breeding_environment"
        assert result.risk == "Medium"
        assert result.evidence == ["clogged storm drain"]


def test_malformed_json_falls_back_to_indeterminate():
    client = VisionAssessmentClient(base_url="http://localhost:11434")

    with patch("src.vision.requests.post") as mock_post:
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"response": "This is plain text with no valid json at all."}
        mock_post.return_value = mock_resp

        result = client.assess_image(create_test_image_bytes())
        assert result.success is False
        assert result.assessment == "indeterminate"
        assert result.risk == "Indeterminate"
        assert "inconclusive" in result.narrative_summary


def test_unknown_assessment_and_risk_enums_are_sanitized():
    client = VisionAssessmentClient(base_url="http://localhost:11434")
    raw_invalid_enums = json.dumps({
        "assessment": "arbitrary_custom_category",
        "risk": "EXTREME_DANGER",
        "evidence": ["unknown object"],
        "confidence": "super_high",
        "limitations": [],
    })

    with patch("src.vision.requests.post") as mock_post:
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"response": raw_invalid_enums}
        mock_post.return_value = mock_resp

        result = client.assess_image(create_test_image_bytes())
        assert result.assessment == "indeterminate"
        assert result.risk == "Indeterminate"
        assert result.confidence == "low"


def test_network_connection_error_falls_back_gracefully():
    client = VisionAssessmentClient(base_url="http://localhost:11434")

    with patch("src.vision.requests.post", side_effect=requests.ConnectionError("Connection refused")):
        result = client.assess_image(create_test_image_bytes())
        assert result.success is False
        assert result.assessment == "indeterminate"
        assert result.risk == "Indeterminate"
        assert result.error == "Connection error"


def test_timeout_error_falls_back_gracefully():
    client = VisionAssessmentClient(base_url="http://localhost:11434")

    with patch("src.vision.requests.post", side_effect=requests.Timeout("Request timed out")):
        result = client.assess_image(create_test_image_bytes())
        assert result.success is False
        assert result.assessment == "indeterminate"
        assert result.risk == "Indeterminate"
        assert result.error == "Timeout"


def test_empty_image_bytes_returns_narrative_indeterminate():
    client = VisionAssessmentClient(base_url="http://localhost:11434")
    result = client.assess_image(None)
    assert result.assessment == "indeterminate"
    assert result.risk == "Indeterminate"
    assert "No photo attached" in result.narrative_summary


def test_save_report_with_vision_evidence_persists_safely():
    mock_assessment = {
        "assessment": "possible_breeding_evidence",
        "risk": "High",
        "evidence": ["standing water in discarded bucket"],
        "confidence": "high",
        "limitations": ["larvae not visible directly"],
    }

    with patch("src.vision.requests.post") as mock_post:
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"response": json.dumps(mock_assessment)}
        mock_post.return_value = mock_resp

        img_bytes = create_test_image_bytes()
        report = reports.save_report(
            user_query="Found water in bucket behind house",
            image_bytes=img_bytes,
            image_extension=".jpg",
            latitude=19.9975,
            longitude=73.7898,
        )

        assert report["report_id"].startswith("rpt_")
        assert report["status"] == "pending_verification"
        assert report["ai_risk_score"] == "High"
        assert "standing water in discarded bucket" in report["ai_visual_assessment"]


def test_public_health_invariant_hotspots_db_is_never_touched():
    hotspots_db = PROJECT_ROOT / "data" / "structured" / "hotspots.db"
    before_hash = hashlib.sha256(hotspots_db.read_bytes()).hexdigest()

    mock_assessment = {
        "assessment": "possible_breeding_evidence",
        "risk": "High",
        "evidence": ["massive stagnant water swamp with larvae"],
        "confidence": "high",
        "limitations": [],
    }

    with patch("src.vision.requests.post") as mock_post:
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"response": json.dumps(mock_assessment)}
        mock_post.return_value = mock_resp

        img_bytes = create_test_image_bytes()
        report = reports.save_report(
            user_query="High risk site",
            image_bytes=img_bytes,
            image_extension=".jpg",
        )

        assert report["status"] == "pending_verification"
        # Verify hotspots.db was NOT modified
        assert hashlib.sha256(hotspots_db.read_bytes()).hexdigest() == before_hash


def test_vision_model_cannot_mark_report_verified():
    mock_assessment = {
        "assessment": "possible_breeding_evidence",
        "risk": "High",
        "status": "verified",  # Attempted status injection from model
        "evidence": ["standing water"],
    }

    with patch("src.vision.requests.post") as mock_post:
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"response": json.dumps(mock_assessment)}
        mock_post.return_value = mock_resp

        img_bytes = create_test_image_bytes()
        report = reports.save_report(
            user_query="Urgent inspection needed",
            image_bytes=img_bytes,
            image_extension=".jpg",
        )

        # Status must always be strictly pending_verification
        assert report["status"] == "pending_verification"
        stored = reports.list_reports()[0]
        assert stored["status"] == "pending_verification"
        assert stored["verified_at"] is None
        assert stored["verified_by"] is None


def test_busy_vision_preserves_manual_review(monkeypatch):
    from threading import BoundedSemaphore
    from src import inference_capacity
    slots = BoundedSemaphore(1)
    monkeypatch.setattr(inference_capacity, "slots", slots)
    with slots, patch("src.vision.requests.post") as post:
        result = VisionAssessmentClient().assess_image(create_test_image_bytes())
        assert result.assessment == "indeterminate"
        assert result.error == "Inference capacity busy"
        post.assert_not_called()


@pytest.mark.parametrize("busy", [True, False])
def test_snapshot_distinguishes_admission_from_transport_failure(monkeypatch, busy):
    slots = MagicMock()
    slots.acquire.return_value = not busy
    monkeypatch.setattr(vision.inference_capacity, "slots", slots)
    with patch("src.vision.requests.post", side_effect=requests.Timeout) as post:
        _, _, snapshot = reports.assess_visual_evidence(True, image_bytes=create_test_image_bytes())
    assert post.call_count == int(not busy)
    assert snapshot["ai_ran"] is False
    assert snapshot["attempted"] is (not busy)
    assert snapshot["admitted"] is (not busy)
    assert not snapshot["success"]
