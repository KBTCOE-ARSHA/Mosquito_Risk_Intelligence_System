"""
Vision Assessment Engine for Mosquito RAG Nashik (Phase 4).

Inspects citizen-submitted photo evidence for visible mosquito breeding risks
using local Ollama multimodal vision models.

Public Health Invariant:
    AI visual assessment != official municipal hotspot.
    Observations are strictly unverified citizen evidence awaiting staff inspection.
    This module never modifies `data/structured/hotspots.db` or official surveillance data.
"""

from __future__ import annotations

import base64
import io
import json
import logging
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

import requests
from src import inference_capacity
from PIL import Image
from dotenv import load_dotenv

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")

from src.llm import _env_int

_DEFAULT_LOCAL_OLLAMA_URL = "http://127.0.0.1:11434"


def _resolve_ollama_base_url() -> str:
    raw = os.getenv("OLLAMA_BASE_URL")
    if raw is None or not raw.strip():
        return _DEFAULT_LOCAL_OLLAMA_URL
    return raw.strip().rstrip("/")


def _resolve_vision_timeout() -> int:
    return _env_int("VISION_TIMEOUT", 15)


OLLAMA_BASE_URL = _resolve_ollama_base_url()
# Default to a lightweight, highly accurate vision model or configurable via env
OLLAMA_VISION_MODEL = os.getenv("OLLAMA_VISION_MODEL", "qwen2.5-vl:3b").strip() or "qwen2.5-vl:3b"
VISION_TIMEOUT = _resolve_vision_timeout()

ALLOWED_ASSESSMENTS = {
    "possible_breeding_evidence",
    "potential_breeding_environment",
    "no_breeding_evidence",
    "indeterminate",
}

ALLOWED_RISK_SCORES = {
    "High",
    "Medium",
    "Low",
    "Indeterminate",
}

ALLOWED_CONFIDENCE_LEVELS = {"low", "medium", "high"}

MAX_VISION_DIMENSION = 1024

VISION_SYSTEM_PROMPT = """You are a specialized public health visual evidence assistant for the Nashik Municipal Corporation Vector Control Department.
Your task is to inspect citizen-submitted photographs to identify visible physical evidence relevant to mosquito breeding habitats.

STRICT OBSERVATIONAL RULES:
1. Inspect ONLY visible physical features in the image pixels (e.g. standing water, open buckets, discarded tires, water coolers, plastic containers, puddles, blocked storm drains, overhead tanks).
2. DO NOT diagnose diseases (e.g., dengue, malaria, chikungunya).
3. DO NOT identify mosquito species with certainty from site photos.
4. DO NOT declare or claim that this location is an official municipal hotspot.
5. DO NOT invent location names, ward numbers, or epidemiological statistics.
6. Keep observations strictly factual and concise.

You MUST reply with ONLY a single valid JSON object adhering to this schema:
{
  "assessment": "possible_breeding_evidence" | "potential_breeding_environment" | "no_breeding_evidence" | "indeterminate",
  "risk": "High" | "Medium" | "Low" | "Indeterminate",
  "evidence": ["list of specific visible physical items observed"],
  "confidence": "low" | "medium" | "high",
  "limitations": ["list of visible limitations, e.g. lighting, distance, angle, cannot confirm larvae"]
}
"""


@dataclass
class VisionAssessmentResult:
    """Validated, structured result of visual evidence assessment."""

    assessment: str
    risk: str
    evidence: List[str] = field(default_factory=list)
    confidence: str = "low"
    limitations: List[str] = field(default_factory=list)
    narrative_summary: str = ""
    success: bool = True
    error: Optional[str] = None
    attempted: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "assessment": self.assessment,
            "risk": self.risk,
            "evidence": self.evidence,
            "confidence": self.confidence,
            "limitations": self.limitations,
            "narrative_summary": self.narrative_summary,
            "success": self.success,
            "error": self.error,
        }


def format_narrative_summary(
    assessment: str,
    risk: str,
    evidence: List[str],
    confidence: str,
    limitations: List[str],
) -> str:
    """Construct a clean, non-hallucinatory narrative summary for reports.db."""
    if assessment == "indeterminate" or risk == "Indeterminate":
        return (
            "Photo logged for surveillance inspection. Visual assessment is indeterminate or inconclusive; "
            "awaiting manual inspection by a Nashik vector control officer."
        )

    lines = []
    if assessment == "possible_breeding_evidence":
        lines.append("AI Visual Evidence: Possible mosquito breeding evidence identified.")
    elif assessment == "potential_breeding_environment":
        lines.append("AI Visual Evidence: Potential mosquito breeding environment detected.")
    elif assessment == "no_breeding_evidence":
        lines.append("AI Visual Evidence: No obvious standing water or breeding containers observed.")
    else:
        lines.append(f"AI Visual Evidence: {assessment.replace('_', ' ').capitalize()}.")

    if evidence:
        lines.append(f"Visible Features: {', '.join(evidence)}.")
    lines.append(f"Assessed Visual Risk: {risk} (Confidence: {confidence}).")
    if limitations:
        lines.append(f"Limitations: {', '.join(limitations)}.")
    lines.append("Note: Unverified observational AI screening; requires field verification by a vector control officer.")
    return " ".join(lines)


def _prepare_image_base64(image_bytes: bytes) -> str:
    """Downsample image if oversized and encode to Base64."""
    try:
        with Image.open(io.BytesIO(image_bytes)) as img:
            img = img.convert("RGB")
            width, height = img.size
            if max(width, height) > MAX_VISION_DIMENSION:
                img.thumbnail((MAX_VISION_DIMENSION, MAX_VISION_DIMENSION), Image.Resampling.LANCZOS)
            buffer = io.BytesIO()
            img.save(buffer, format="JPEG", quality=85)
            return base64.b64encode(buffer.getvalue()).decode("utf-8")
    except Exception as exc:
        logger.warning("Image optimization failed; using raw bytes for encoding (type=%s)", type(exc).__name__)
        return base64.b64encode(image_bytes).decode("utf-8")


class VisionAssessmentClient:
    """Ollama multimodal vision client for citizen photo evidence assessment."""

    def __init__(
        self,
        model: Optional[str] = None,
        base_url: Optional[str] = None,
        timeout: Optional[int] = None,
    ):
        self.model = model or (os.getenv("OLLAMA_VISION_MODEL", OLLAMA_VISION_MODEL).strip() or OLLAMA_VISION_MODEL)
        resolved = (base_url if base_url is not None else _resolve_ollama_base_url()) or ""
        self.base_url = resolved.strip().rstrip("/")
        self.timeout = timeout if timeout is not None else _resolve_vision_timeout()
        self.generate_url = f"{self.base_url}/api/generate" if self.base_url else ""

    def assess_image(
        self,
        image_bytes: Optional[bytes],
        user_notes: Optional[str] = None,
    ) -> VisionAssessmentResult:
        """
        Assess uploaded photo evidence with local Ollama vision AI.

        Fail-closed: Returns an Indeterminate result if Ollama is unreachable,
        the model is missing, the request times out, or output is malformed.
        """
        if not image_bytes:
            return VisionAssessmentResult(
                assessment="indeterminate",
                risk="Indeterminate",
                evidence=[],
                confidence="low",
                limitations=["No image attached"],
                narrative_summary=(
                    "No photo attached. Location report logged based on user narrative. "
                    "Field inspection recommended to inspect potential breeding containers or stagnant water."
                ),
                success=True,
            )

        from src.llm import is_external
        if self.base_url and is_external(self.base_url):
            return self._fallback_result(error="Remote photo processing disabled")
        if not self.base_url or not self.generate_url:
            logger.info("Ollama vision endpoint not configured; falling back to indeterminate assessment.")
            return self._fallback_result(error="OLLAMA_BASE_URL not configured")

        try:
            b64_img = _prepare_image_base64(image_bytes)
        except Exception as exc:
            logger.warning("Failed to prepare image for vision model (type=%s)", type(exc).__name__)
            return self._fallback_result(error="Image decoding failed")

        prompt = VISION_SYSTEM_PROMPT
        if user_notes:
            prompt += f"\nCitizen Report Notes: {user_notes[:500]}\n"
        prompt += "\nPlease analyze the attached image and return JSON:"

        payload = {
            "model": self.model,
            "prompt": prompt,
            "images": [b64_img],
            "format": "json",
            "stream": False,
            "options": {
                "temperature": 0.1,
                "top_p": 0.9,
                "num_predict": 512,
            },
        }

        slots = inference_capacity.slots
        if not slots.acquire(blocking=False):
            return self._fallback_result(error="Inference capacity busy")
        try:
            result = self._send(payload)
            result.attempted = True
            return result
        finally:
            slots.release()

    def _send(self, payload):
        try:
            resp = requests.post(
                self.generate_url, json=payload, timeout=self.timeout, allow_redirects=False,
            )
            if resp.status_code != 200:
                logger.warning(
                    "Ollama vision request returned status %s",
                    resp.status_code,
                )
                return self._fallback_result(error=f"HTTP {resp.status_code}")

            data = resp.json()
            raw_text = data.get("response", "").strip()
            return self._parse_and_validate_response(raw_text)

        except requests.ConnectionError:
            logger.info("Ollama vision service unreachable; fallback to indeterminate.")
            return self._fallback_result(error="Connection error")
        except requests.Timeout:
            logger.warning("Ollama vision request timed out after %ss; fallback to indeterminate.", self.timeout)
            return self._fallback_result(error="Timeout")
        except Exception as exc:
            logger.warning("Unexpected error in vision assessment (type=%s)", type(exc).__name__)
            return self._fallback_result(error="Vision assessment failed")

    def _parse_and_validate_response(self, raw_text: str) -> VisionAssessmentResult:
        """Parse and strictly validate the model's JSON response against allowed enums."""
        if not raw_text:
            return self._fallback_result(error="Empty model response")

        try:
            parsed = json.loads(raw_text)
            if not isinstance(parsed, dict):
                return self._fallback_result(error="Model response is not a JSON object")
        except json.JSONDecodeError:
            # Attempt to extract JSON substring if wrapped in markdown codeblocks
            try:
                start = raw_text.find("{")
                end = raw_text.rfind("}")
                if start != -1 and end != -1 and end > start:
                    parsed = json.loads(raw_text[start : end + 1])
                else:
                    return self._fallback_result(error="Unparseable JSON")
            except Exception:
                return self._fallback_result(error="Unparseable JSON")

        # Validate assessment enum
        raw_assessment = str(parsed.get("assessment", "")).strip().lower()
        if raw_assessment not in ALLOWED_ASSESSMENTS:
            assessment = "indeterminate"
        else:
            assessment = raw_assessment

        # Validate risk enum
        raw_risk = str(parsed.get("risk", "")).strip().capitalize()
        if raw_risk not in ALLOWED_RISK_SCORES:
            # Map based on assessment if model provided non-standard risk
            if assessment == "possible_breeding_evidence":
                risk = "Medium"
            elif assessment == "potential_breeding_environment":
                risk = "Low"
            elif assessment == "no_breeding_evidence":
                risk = "Low"
            else:
                risk = "Indeterminate"
        else:
            risk = raw_risk

        # Validate confidence
        raw_conf = str(parsed.get("confidence", "")).strip().lower()
        confidence = raw_conf if raw_conf in ALLOWED_CONFIDENCE_LEVELS else "low"

        # Validate evidence list
        raw_evidence = parsed.get("evidence", [])
        if isinstance(raw_evidence, list):
            evidence = [str(item).strip() for item in raw_evidence if str(item).strip()][:5]
        elif isinstance(raw_evidence, str) and raw_evidence.strip():
            evidence = [raw_evidence.strip()]
        else:
            evidence = []

        # Validate limitations list
        raw_limitations = parsed.get("limitations", [])
        if isinstance(raw_limitations, list):
            limitations = [str(item).strip() for item in raw_limitations if str(item).strip()][:5]
        elif isinstance(raw_limitations, str) and raw_limitations.strip():
            limitations = [raw_limitations.strip()]
        else:
            limitations = []

        narrative = format_narrative_summary(assessment, risk, evidence, confidence, limitations)

        return VisionAssessmentResult(
            assessment=assessment,
            risk=risk,
            evidence=evidence,
            confidence=confidence,
            limitations=limitations,
            narrative_summary=narrative,
            success=True,
            error=None,
        )

    def _fallback_result(self, error: Optional[str] = None) -> VisionAssessmentResult:
        """Safe indeterminate fallback when vision inference is unavailable."""
        return VisionAssessmentResult(
            assessment="indeterminate",
            risk="Indeterminate",
            evidence=[],
            confidence="low",
            limitations=["Vision model offline or inconclusive image evidence"],
            narrative_summary=(
                "Photo logged for surveillance inspection. AI visual assessment unavailable or inconclusive; "
                "awaiting manual inspection by a Nashik vector control officer."
            ),
            success=False,
            error=error,
        )
