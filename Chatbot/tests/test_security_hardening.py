"""Deterministic reproductions for the security review; no model/network calls."""
import io
import json
from unittest.mock import Mock

import pytest
import requests
from PIL import Image
from pydantic import ValidationError

from src import api, main, reports, request_timing, vision
from src.llm import OllamaLLM


def drive(coro):
    try:
        coro.send(None)
    except StopIteration as done:
        return done.value
    raise AssertionError("Unexpected suspension")


@pytest.mark.parametrize("field,size", [("question", 4001), ("language", 17), ("request_id", 129)])
def test_ask_rejects_oversized_fields(field, size):
    with pytest.raises(ValidationError):
        api.AskRequest.model_validate({"question": "hello", field: "x" * size})


def test_pipeline_log_omits_sensitive_content(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "LOG_DIR", tmp_path)
    monkeypatch.setattr(main, "LOG_FILE", tmp_path / "pipeline.jsonl")
    main.write_log({"request_id": "secret-token", "route": "rag", "question": "19.9975123",
                    "prompt": "restricted chunk", "raw_llm_response": "staff hotspot",
                    "final_response": {"answer": "private"}, "tokens": {"total_tokens": 12}})
    saved = (tmp_path / "pipeline.jsonl").read_text()
    for secret in ("secret-token", "19.9975123", "restricted chunk", "staff hotspot", "private"):
        assert secret not in saved
    assert json.loads(saved)["tokens"]["total_tokens"] == 12
    assert json.loads(saved)["route"] == "rag"


def test_timing_does_not_persist_arbitrary_client_identifier(tmp_path, monkeypatch):
    monkeypatch.setattr(request_timing, "_LOG", tmp_path / "timing.jsonl")
    request_timing.write(request_timing.RequestTiming("Bearer private-token 19.9975123"))
    assert "private-token" not in (tmp_path / "timing.jsonl").read_text()


def test_persisted_image_strips_exif_and_preserves_orientation_and_explicit_gps(tmp_path, monkeypatch):
    monkeypatch.setattr(reports, "REPORTS_DB_PATH", tmp_path / "reports.db")
    monkeypatch.setattr(reports, "UPLOADS_DIR", tmp_path / "uploads")
    monkeypatch.setattr(reports, "assess_visual_evidence", lambda *a, **k: ("advisory", "Low", None))
    exif = Image.Exif()
    exif[274] = 6  # visible orientation is 90 degrees clockwise
    exif[315] = "private camera owner"
    exif[34853] = {1: "N", 2: (19.0, 59.0, 51.0), 3: "E", 4: (73.0, 47.0, 23.0)}
    buf = io.BytesIO()
    Image.new("RGB", (12, 8), "red").save(buf, "JPEG", exif=exif)
    with Image.open(io.BytesIO(buf.getvalue())) as original:
        assert original.getexif().get_ifd(34853)[1] == "N"
    result = reports.save_report(image_bytes=buf.getvalue(), image_extension=".jpg",
                                 latitude=19.9975, longitude=73.7898)
    with Image.open(reports.UPLOADS_DIR / result["image_filename"]) as saved:
        saved.load()
        assert not saved.getexif()
        assert saved.size == (8, 12)
    assert result["latitude"] == 19.9975 and result["longitude"] == 73.7898


@pytest.mark.parametrize("failure", ["exception", "http", "connection"])
def test_vision_errors_do_not_log_or_persist_dependency_content(monkeypatch, caplog, failure):
    monkeypatch.setattr(vision, "_prepare_image_base64", lambda _: "image")
    response = Mock(status_code=500, text="private upstream body")
    post = Mock(return_value=response)
    if failure == "exception":
        post.side_effect = ValueError("private request bytes")
    elif failure == "connection":
        post.side_effect = requests.ConnectionError("private query credential")
    monkeypatch.setattr(vision.requests, "post", post)
    client = vision.VisionAssessmentClient(base_url="http://private:secret@localhost/?token=private")
    with caplog.at_level("INFO"):
        result = client.assess_image(b"image")
    assert "private" not in caplog.text + str(result.error)
    assert not result.success


def test_report_exception_does_not_persist_notes(monkeypatch, caplog):
    monkeypatch.setattr(vision.VisionAssessmentClient, "assess_image", Mock(side_effect=ValueError("private report notes")))
    _, _, snapshot = reports.assess_visual_evidence(True, image_bytes=b"image")
    assert "private report notes" not in caplog.text + json.dumps(snapshot)


@pytest.mark.parametrize("failure", ["exception", "http", "connection"])
def test_text_model_errors_omit_dependency_content(monkeypatch, failure):
    post = Mock(return_value=Mock(status_code=500, text="private evidence"))
    if failure == "exception":
        post.side_effect = ValueError("private prompt")
    elif failure == "connection":
        post.side_effect = requests.ConnectionError()
    monkeypatch.setattr(requests, "post", post)
    result = OllamaLLM(base_url="http://private:secret@localhost").generate("hello")
    assert "private" not in result["error"]


def test_silent_model_timeout_is_finite_and_not_retried(monkeypatch):
    def stalled(*args, **kwargs):
        connect, read = kwargs["timeout"]
        assert 0 < connect <= 3
        assert connect <= read <= 50
        raise requests.Timeout()
    post = Mock(side_effect=stalled)
    monkeypatch.setattr(requests, "post", post)
    result = OllamaLLM(timeout=50).generate("hello")
    assert not result["success"] and "timed out" in result["error"]
    assert post.call_count == 1


@pytest.mark.parametrize("declared", [False, True])
def test_body_limit_before_json_or_multipart_parser(monkeypatch, declared):
    # Drive ASGI receive/send directly: tests framing without Windows loop startup.
    from starlette.responses import Response
    from starlette.requests import Request
    calls = []

    async def parser(scope, receive, send):
        body = await Request(scope, receive).body()
        calls.append(len(body))
        await Response(status_code=200)(scope, receive, send)

    app = parser
    for middleware in api.app.user_middleware:
        if middleware.cls.__name__ == "RequestBoundsMiddleware":
            app = middleware.cls(parser, **middleware.kwargs)
    data = b"x" * (6 * 1024 * 1024 + 1)
    messages = iter([{"type": "http.request", "body": data[:100], "more_body": True},
                     {"type": "http.request", "body": data[100:], "more_body": False}])
    sent = []

    async def receive():
        return next(messages)

    async def send(message):
        sent.append(message)

    scope = {"type": "http", "method": "POST", "path": "/reports", "headers":
             [(b"content-length", str(len(data)).encode())] if declared else []}
    drive(app(scope, receive, send))
    assert sent[0]["status"] == 413
    assert calls == []


@pytest.mark.parametrize("path,limit", [("/ask", 64 * 1024), ("/reports", 6 * 1024 * 1024)])
def test_body_limit_accepts_exact_boundary_and_ignores_understated_length(path, limit):
    from src.request_bounds import RequestBoundsMiddleware
    received = []

    async def application(scope, receive, send):
        received.append((await receive())["body"])

    async def send(message):
        received.append(message)

    for size in (limit, limit + 1):
        received.clear()

        async def receive():
            return {"type": "http.request", "body": b"a" * size}

        drive(RequestBoundsMiddleware(application)({"type": "http", "method": "POST",
              "path": path, "headers": [(b"content-length", b"1")]}, receive, send))
        if size == limit:
            assert received == [b"a" * size]
        else:
            assert received[0]["status"] == 413


def test_existing_image_and_notes_guards_before_vision(tmp_path, monkeypatch):
    monkeypatch.setattr(reports, "REPORTS_DB_PATH", tmp_path / "reports.db")
    monkeypatch.setattr(reports, "UPLOADS_DIR", tmp_path / "uploads")
    assess = Mock()
    monkeypatch.setattr(reports, "assess_visual_evidence", assess)
    with pytest.raises(reports.ReportValidationError):
        reports.save_report(user_query="x" * 2001)
    with pytest.raises(reports.ReportValidationError):
        reports.validate_image_bytes(b"x" * (reports.MAX_IMAGE_BYTES + 1), ".jpg")
    buffer = io.BytesIO()
    Image.new("RGB", (20, 20)).save(buffer, "PNG")
    # Lower the same Pillow threshold to exercise both bomb branches safely.
    for maximum in (300, 100):
        monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", maximum)
        with pytest.raises(reports.ReportValidationError):
            reports.validate_image_bytes(buffer.getvalue(), ".png")
    assess.assert_not_called()


def test_pipeline_handler_logging_is_content_free(tmp_path, monkeypatch):
    from tests.test_pipeline_routes import build_fake_pipeline
    monkeypatch.setattr(main, "LOG_DIR", tmp_path)
    monkeypatch.setattr(main, "LOG_FILE", tmp_path / "pipeline.jsonl")
    build_fake_pipeline().answer("What can ARSHA do? private-marker 19.9975123", language="en")
    saved = (tmp_path / "pipeline.jsonl").read_text()
    assert "private-marker" not in saved and "19.9975123" not in saved
    assert "route" in saved


@pytest.mark.parametrize("fmt,extension", [("PNG", ".png"), ("WEBP", ".webp")])
def test_other_persisted_formats_strip_metadata(tmp_path, monkeypatch, fmt, extension):
    monkeypatch.setattr(reports, "REPORTS_DB_PATH", tmp_path / "reports.db")
    monkeypatch.setattr(reports, "UPLOADS_DIR", tmp_path / "uploads")
    monkeypatch.setattr(reports, "assess_visual_evidence", lambda *a, **k: ("advisory", "Low", None))
    exif = Image.Exif()
    exif[315] = "private owner"
    buf = io.BytesIO()
    Image.new("RGBA", (8, 12), (255, 0, 0, 100)).save(buf, fmt, exif=exif)
    result = reports.save_report(image_bytes=buf.getvalue(), image_extension=extension)
    with Image.open(reports.UPLOADS_DIR / result["image_filename"]) as saved:
        assert not saved.getexif()
        assert saved.size == (8, 12) and saved.getpixel((0, 0))[3] == 100


def test_pipeline_startup_does_not_print_provider_credentials(monkeypatch, capsys):
    for name in ("StructuredDataEngine", "get_vectorstore", "HybridRetriever",
                 "CrossEncoderReranker", "ParentChildRetriever"):
        monkeypatch.setattr(main, name, Mock())
    llm = Mock(base_url="http://private:password@localhost/?key=private")
    llm.is_available.return_value = False
    main.RAGPipeline(text_generator=llm)
    assert "private" not in capsys.readouterr().out


def test_http_oversized_inputs_rejected_before_expensive_work(monkeypatch):
    from fastapi.testclient import TestClient
    from src.rate_limit import build_public_rate_limiter
    monkeypatch.setattr(api.app.state, "public_rate_limiter", build_public_rate_limiter())
    answer, photo, save = Mock(), Mock(), Mock()
    monkeypatch.setattr(api, "_answer_with_pipeline", answer)
    monkeypatch.setattr(api, "_read_validated_photo", photo)
    monkeypatch.setattr(api, "save_report", save)
    with TestClient(api.app) as client:
        assert client.post("/ask", json={"question": "x" * 4001}).status_code == 422
        assert client.post("/ask", json={"question": "hello", "extra": "x" * 65536}).status_code == 413
        assert client.post("/reports", data={"user_query": "x" * 2001},
                           files={"photo": ("photo.jpg", b"not decoded", "image/jpeg")}).status_code == 422
        assert client.post("/reports", files={"photo": ("photo.jpg", b"x" * (6 * 1024 * 1024),
                                                       "image/jpeg")}).status_code == 413
    answer.assert_not_called()
    photo.assert_not_called()
    save.assert_not_called()
