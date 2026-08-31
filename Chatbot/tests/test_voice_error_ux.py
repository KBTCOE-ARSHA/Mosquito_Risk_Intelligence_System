"""
Regression tests for visible voice-input error handling (Phase 5.8).
Mosquito RAG Nashik

Verifies:
  - static/app.js maps Web Speech API error codes to citizen-readable explanations
  - A denied microphone permission produces a visible instruction, not console.warn only
  - The user-initiated "aborted" stop is not surfaced as an error
  - A failed recognizer start() is surfaced instead of being silently swallowed
"""

import json
import re
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
APP_JS_PATH = PROJECT_ROOT / "static" / "app.js"


def voice_error_message(error_code) -> str:
    """Execute the exact voiceErrorMessage function from static/app.js via Node.js."""
    js_code = APP_JS_PATH.read_text(encoding="utf-8")
    func_match = re.search(
        r"function voiceErrorMessage\(errorCode\)\s*\{[\s\S]*?\n  \}", js_code
    )
    assert func_match is not None, "voiceErrorMessage function not found in static/app.js"

    script = f"""
{func_match.group(0)}
process.stdout.write(voiceErrorMessage({json.dumps(error_code)}));
"""
    result = subprocess.run(
        ["node", "-e", script],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    return result.stdout


# ── 1. Error codes map to actionable citizen guidance ──

def test_denied_microphone_permission_explains_how_to_fix_it():
    message = voice_error_message("not-allowed")
    assert "Microphone access was denied" in message
    assert "browser settings" in message


def test_blocked_service_permission_uses_the_same_guidance():
    assert voice_error_message("service-not-allowed") == voice_error_message("not-allowed")


def test_missing_microphone_hardware_is_distinguished_from_denied_permission():
    message = voice_error_message("audio-capture")
    assert "No microphone was found" in message
    assert message != voice_error_message("not-allowed")


def test_every_speech_api_error_code_yields_a_non_empty_message():
    codes = [
        "no-speech",
        "aborted",
        "audio-capture",
        "network",
        "not-allowed",
        "service-not-allowed",
        "bad-grammar",
        "language-not-supported",
        "",
        "InvalidStateError",
    ]
    for code in codes:
        message = voice_error_message(code)
        assert message.strip(), f"empty message for error code {code!r}"
        assert message.endswith("."), f"message for {code!r} is not a complete sentence"


# ── 2. Structural checks: the message actually reaches the citizen ──

def test_onerror_surfaces_a_visible_warning_rather_than_only_logging():
    js_code = APP_JS_PATH.read_text(encoding="utf-8")
    handler = re.search(
        r"speechRecognizer\.onerror = \(event\) => \{[\s\S]*?\n    \};", js_code
    )
    assert handler is not None, "speechRecognizer.onerror not found in static/app.js"
    body = handler.group(0)
    assert "appendAssistantWarning(voiceErrorMessage(event.error))" in body, (
        "onerror must surface a visible message, not console.warn only"
    )


def test_user_initiated_abort_is_not_reported_as_an_error():
    js_code = APP_JS_PATH.read_text(encoding="utf-8")
    handler = re.search(
        r"speechRecognizer\.onerror = \(event\) => \{[\s\S]*?\n    \};", js_code
    )
    assert handler is not None
    assert 'event.error !== "aborted"' in handler.group(0)


def test_failed_recognizer_start_is_not_silently_swallowed():
    js_code = APP_JS_PATH.read_text(encoding="utf-8")
    start_fn = re.search(
        r"function startVoiceRecording\(\)\s*\{[\s\S]*?\n  \}", js_code
    )
    assert start_fn is not None, "startVoiceRecording not found in static/app.js"
    body = start_fn.group(0)
    assert "speechRecognizer.start();" in body
    assert "appendAssistantWarning(voiceErrorMessage(" in body, (
        "a start() failure must explain itself to the citizen"
    )


def test_unsupported_browser_path_is_unchanged():
    """The existing unsupported-browser handling must keep working."""
    js_code = APP_JS_PATH.read_text(encoding="utf-8")
    assert "Voice input is supported in Chrome and Edge browsers" in js_code
    assert "window.SpeechRecognition || window.webkitSpeechRecognition" in js_code
