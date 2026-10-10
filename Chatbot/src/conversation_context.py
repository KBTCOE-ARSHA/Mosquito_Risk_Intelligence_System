"""Small process-local hints for deterministic /ask follow-ups.

No answer text, evidence chunks, records, credentials, or browser history enter
this store. Every lookup is preceded by current request authentication in api.py.
"""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import time
from collections import OrderedDict, deque
from dataclasses import dataclass, field
from datetime import datetime, timezone
from threading import RLock
from typing import Callable

from src.auth import UserContext


MAX_CONVERSATIONS = 256
MAX_TURNS = 4
TTL_SECONDS = 15 * 60
MAX_HINT_CHARS = 160
_BINDING_SECRET = secrets.token_bytes(32)


@dataclass(frozen=True)
class StructuredReference:
    scope: str
    provenance: str


@dataclass(frozen=True)
class TurnHint:
    capability: str
    language: str
    topic: str | None = None
    structured: StructuredReference | None = None
    proximity: bool = False


@dataclass
class _Entry:
    binding: str
    expires_at: float
    turns: deque[TurnHint] = field(default_factory=lambda: deque(maxlen=MAX_TURNS))


@dataclass(frozen=True)
class ConversationView:
    conversation_id: str
    reset: bool
    binding: str
    topic: str | None
    structured: StructuredReference | None
    proximity: bool = False


def _binding(user: UserContext, authorization: str | None, legacy_token: str | None) -> str:
    if not user.authenticated:
        return "public"
    scope = "*" if user.scope_zones is None else "\x1e".join(sorted(user.scope_zones))
    parts = (
        user.user_id, user.role.value, scope, user.actor_type,
        user.session_id or "", user.expires_at.isoformat() if user.expires_at else "",
        authorization or "", legacy_token or "",
    )
    message = "\x1f".join(parts).encode("utf-8")
    return hmac.new(_BINDING_SECRET, message, hashlib.sha256).hexdigest()


def _ttl(user: UserContext) -> float:
    if user.expires_at is None:
        return TTL_SECONDS
    remaining = (user.expires_at - datetime.now(timezone.utc)).total_seconds()
    return max(0.0, min(TTL_SECONDS, remaining))


class ConversationStore:
    """Locked TTL/LRU store. Eviction and expiry never restore old entries."""

    def __init__(self, capacity: int = MAX_CONVERSATIONS, ttl_seconds: int = TTL_SECONDS,
                 max_turns: int = MAX_TURNS, clock: Callable[[], float] = time.monotonic):
        if capacity < 1 or ttl_seconds < 1 or max_turns < 1:
            raise ValueError("Conversation bounds must be positive")
        self.capacity = capacity
        self.ttl_seconds = ttl_seconds
        self.max_turns = max_turns
        self.clock = clock
        self._entries: OrderedDict[str, _Entry] = OrderedDict()
        self._lock = RLock()

    def _cleanup(self, now: float) -> None:
        for key in tuple(self._entries):
            if self._entries[key].expires_at <= now:
                del self._entries[key]

    def open(self, user: UserContext, authorization: str | None,
             legacy_token: str | None, conversation_id: str | None) -> ConversationView:
        binding = _binding(user, authorization, legacy_token)
        with self._lock:
            now = self.clock()
            self._cleanup(now)
            requested = conversation_id if isinstance(conversation_id, str) and len(conversation_id) <= 128 else None
            entry = self._entries.get(requested) if requested else None
            if entry is None or not hmac.compare_digest(entry.binding, binding):
                new_id = secrets.token_urlsafe(24)
                while new_id in self._entries:
                    new_id = secrets.token_urlsafe(24)
                if len(self._entries) >= self.capacity:
                    self._entries.popitem(last=False)
                entry = _Entry(binding=binding, expires_at=now + min(self.ttl_seconds, _ttl(user)),
                               turns=deque(maxlen=self.max_turns))
                self._entries[new_id] = entry
                requested = new_id
                reset = conversation_id is not None
            else:
                entry.expires_at = now + min(self.ttl_seconds, _ttl(user))
                self._entries.move_to_end(requested)
                reset = False
            # Only the immediately preceding completed turn can supply a hint.
            # An unrelated intervening question must not revive older context.
            latest = entry.turns[-1] if entry.turns else None
            topic = latest.topic if latest else None
            structured = latest.structured if latest else None
            return ConversationView(requested, reset, binding, topic, structured,
                                    bool(latest and latest.proximity))

    def record(self, view: ConversationView, user: UserContext, question: str,
               result: dict, language: str) -> None:
        hint = _make_hint(question, result, language)
        with self._lock:
            now = self.clock()
            self._cleanup(now)
            entry = self._entries.get(view.conversation_id)
            if entry is None or not hmac.compare_digest(entry.binding, view.binding):
                return
            entry.turns.append(hint)
            entry.expires_at = now + min(self.ttl_seconds, _ttl(user))
            self._entries.move_to_end(view.conversation_id)

    def turn_count(self, conversation_id: str) -> int:
        """Inspection hook for bounded-store tests; not exposed over HTTP."""
        with self._lock:
            return len(self._entries[conversation_id].turns)


def _topic(question: str) -> str | None:
    lower = question.casefold()
    mosquito_control = bool(re.search(
        r"mosquito.{0,25}control|vector.{0,25}control|डास.{0,25}नियंत्रण|मच्छर.{0,25}नियंत्रण",
        lower,
    ))
    if not mosquito_control:
        return None
    nmc = bool(re.search(r"\bnmc\b|nashik municipal|नाशिक महानगरपालिका|नासिक नगर निगम", lower))
    return "nmc_mosquito_control" if nmc else "mosquito_control"


def _structured_reference(question: str, metadata: dict) -> StructuredReference | None:
    if len(question) > 400 or metadata.get("data_outcome") != "success_with_data":
        return None
    try:
        from src.main import extract_structured_intent
        intent = extract_structured_intent(question)
    except (ImportError, ValueError, TypeError):
        return None
    # "Those" can refer to a complete scoped listing. A ranking, subset,
    # comparison, or filtered risk class would require saved result IDs; never
    # widen that prior set into a broader zone query.
    if (intent.operation != "raw" or intent.risk_level or intent.limit or
            not re.search(r"\b(?:hotspots?|risk)\b", intent.normalized_query)):
        return None
    scopes = [f"ward {ward_id}" for ward_id in intent.ward_ids]
    scopes.extend(f"{zone} zone" for zone in intent.zones)
    if not scopes:
        return None
    qualifiers = []
    if intent.month:
        qualifiers.append(intent.month)
    if intent.year:
        qualifiers.append(str(intent.year))
    scope = ", ".join(scopes + qualifiers)[:MAX_HINT_CHARS]
    provenance = str(metadata.get("data_provenance") or "")[:MAX_HINT_CHARS]
    return StructuredReference(scope, provenance)


def _make_hint(question: str, result: dict, language: str) -> TurnHint:
    metadata = result.get("metadata") if isinstance(result.get("metadata"), dict) else {}
    capability = str(result.get("capability") or "")[:40]
    structured = None
    if capability == "STRUCTURED_SQL":
        structured = _structured_reference(question, metadata)
    proximity = (capability == "STRUCTURED_SQL" and
                 metadata.get("location_state") == "available" and
                 metadata.get("source_kind") == "synthetic_demo")
    return TurnHint(capability=capability, language=language[:8],
                    topic=_topic(question[:MAX_HINT_CHARS]), structured=structured,
                    proximity=proximity)


_STRUCTURED_FOLLOWUP = re.compile(
    r"(?i)(?:\b(?:which|among)\b.{0,60}\b(?:those|one|highest|most)\b|"
    r"\b(?:highest|most)\b.{0,60}\b(?:risk|one)\b|"
    r"इनमें.{0,50}सबसे|यापैकी.{0,50}सर्वाधिक)"
)
_RAG_FOLLOWUP = re.compile(r"(?i)(?:\b(?:that|it|this)\b|यात|त्यात|इसमें|उसमें)")
_FOGGING = re.compile(r"(?i)fogging|फॉगिंग|धूरफवारणी")


def resolve_followup(question: str, view: ConversationView, language: str) -> tuple[str, bool, bool]:
    """Return (effective question, context used, needs clarification)."""
    if len(question) > 400:
        return question, False, False
    if _STRUCTURED_FOLLOWUP.search(question) and len(question.split()) <= 12:
        if view.structured is None:
            return question, False, True
        return f"Which hotspot in {view.structured.scope} has the highest risk?", True, False
    if _RAG_FOLLOWUP.search(question) and _FOGGING.search(question) and len(question.split()) <= 14:
        if view.topic not in {"nmc_mosquito_control", "mosquito_control"}:
            return question, False, True
        nmc = view.topic == "nmc_mosquito_control"
        if language == "mr":
            return ("नाशिक महानगरपालिकेच्या डास नियंत्रणात फॉगिंगचा समावेश आहे का?" if nmc else
                    "डास नियंत्रणात फॉगिंगचा समावेश आहे का?"), True, False
        if language == "hi":
            return ("क्या नाशिक नगर निगम के मच्छर नियंत्रण में फॉगिंग शामिल है?" if nmc else
                    "क्या मच्छर नियंत्रण में फॉगिंग शामिल है?"), True, False
        return ("Does NMC mosquito control include fogging?" if nmc else
                "Does mosquito control include fogging?"), True, False
    return question, False, False


CONVERSATIONS = ConversationStore()
