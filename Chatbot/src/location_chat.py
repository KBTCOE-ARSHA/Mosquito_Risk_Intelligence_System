"""Deterministic, authorization-preserving location path for /ask.

Browser coordinates are query criteria only. They never select identity, zone,
provider, or evidence authority. The active SQLite demo has no hotspot points.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass
from enum import Enum
from functools import lru_cache

from src.auth import DataClassification, UserContext
from src.hotspot_provider import (
    HotspotProvider, HotspotQuery, HotspotState, ProximityCriteria,
    SQLiteHotspotProvider, query_hotspots,
)
from src.query_normalizer import normalize_query


class LocationState(str, Enum):
    AVAILABLE = "available"
    EMPTY = "empty"
    LOCATION_REQUIRED = "location_required"
    CONTEXT_REQUIRED = "context_required"
    LOCATION_UNAVAILABLE = "location_unavailable"
    STALE = "stale"
    UNAVAILABLE = "unavailable"
    UNAUTHORIZED = "unauthorized"
    ERROR = "error"


@dataclass(frozen=True)
class NearbyMatch:
    record_id: str | None
    ward_name: str | None
    zone: str | None
    risk_level: str | None
    distance_km: float


@dataclass(frozen=True)
class LocationResult:
    state: LocationState
    matches: tuple[NearbyMatch, ...] = ()
    provenance: dict[str, str] | None = None
    source_id: str | None = None


_NEAR = re.compile(
    r"(?i)\b(?:near\s+me|near\s+my\s+location|nearest|closest|nearby|around\s+me|"
    r"my\s+location|within\s+\d+(?:\.\d+)?\s*(?:km|kilomet(?:er|re)s?))\b|"
    r"माझ्या\s+जवळ|जवळपास|सर्वात\s+जवळ|माझ्या\s+ठिकाण|"
    r"मेरे\s+पास|मेरे\s+आसपास|सबसे\s+पास|नज़दीक|नजदीक|मेरी\s+लोकेशन|"
    r"\d+(?:\.\d+)?\s*(?:किमी|किलोमीटर)\s*(?:के\s+भीतर|च्या\s+आत|अंदर|आत)"
)
_REFERENCE = re.compile(r"(?i)\b(?:which\s+(?:of\s+those|one)|those)\b|यापैकी|इनमें")
_DOMAIN = re.compile(r"(?i)\b(?:mosquito|hotspots?|risks?|dengue|malaria|larval|vector)\b|डास|मच्छर|जोखिम|धोका|हॉटस्पॉट")
_OPEN_REFERENCE = re.compile(r"(?i)\bwhat\s+is\s+(?:the\s+)?closest\b")
_OFFICIAL = re.compile(
    r"(?i)\b(?:official|current|right\s+now|live|nmc)\b|"
    r"आधिकारिक|अधिकृत|सध्याचे|वर्तमान|महानगरपालिका"
)
_RADIUS = re.compile(
    r"(?i)\bwithin\s+(\d+(?:\.\d+)?)\s*(?:km|kilomet(?:er|re)s?)\b|"
    r"(\d+(?:\.\d+)?)\s*(?:किमी|किलोमीटर)\s*(?:के\s+भीतर|च्या\s+आत|अंदर|आत)"
)


def is_location_intent(question: str) -> bool:
    return bool(_NEAR.search(question) and
                (_DOMAIN.search(question) or _REFERENCE.search(question) or
                 _OPEN_REFERENCE.search(question)))


def is_reference_followup(question: str) -> bool:
    return bool(_REFERENCE.search(question) and _NEAR.search(question))


def asks_current_official(question: str) -> bool:
    return bool(_OFFICIAL.search(question))


def radius_from_question(question: str) -> float | None:
    match = _RADIUS.search(question)
    if match is None:
        return None
    radius = float(match.group(1) or match.group(2))
    if not 0 < radius <= 50:
        raise ValueError("Radius must be greater than zero and at most 50 km")
    return radius


def haversine_km(latitude: float, longitude: float, other_latitude: float,
                 other_longitude: float) -> float:
    """Great-circle distance on a mean-radius Earth; no model arithmetic."""
    lat1, lon1, lat2, lon2 = map(math.radians,
                                 (latitude, longitude, other_latitude, other_longitude))
    delta_lat = lat2 - lat1
    delta_lon = lon2 - lon1
    a = math.sin(delta_lat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(delta_lon / 2) ** 2
    return 6371.0088 * 2 * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1 - a)))


@lru_cache(maxsize=1)
def default_location_provider() -> HotspotProvider:
    return SQLiteHotspotProvider()


def query_nearby(provider: HotspotProvider, question: str, criteria: ProximityCriteria,
                 *, user: UserContext) -> LocationResult:
    query = HotspotQuery(normalize_query(question), question, location=criteria)
    result = query_hotspots(provider, query, user=user)
    states = {
        HotspotState.EMPTY: LocationState.EMPTY,
        HotspotState.STALE: LocationState.STALE,
        HotspotState.UNAVAILABLE: LocationState.UNAVAILABLE,
        HotspotState.LOCATION_UNAVAILABLE: LocationState.LOCATION_UNAVAILABLE,
        HotspotState.AUTH_DENIED: LocationState.UNAUTHORIZED,
        HotspotState.UNSUPPORTED_SCOPE: LocationState.LOCATION_UNAVAILABLE,
        HotspotState.ERROR: LocationState.ERROR,
        HotspotState.INVALID_REQUEST: LocationState.ERROR,
    }
    if result.state is HotspotState.EMPTY:
        if result.classification is not DataClassification.PUBLIC:
            return LocationResult(LocationState.UNAUTHORIZED)
        provenance = result.provenance or {}
        if provenance.get("source_type") != "synthetic_demo" or provenance.get("trust") != "synthetic":
            return LocationResult(LocationState.LOCATION_UNAVAILABLE)
    if result.state is not HotspotState.SUCCESS:
        return LocationResult(states.get(result.state, LocationState.ERROR),
                              provenance=result.provenance, source_id=result.source_id)
    # Until a published official point contract exists, rank only explicitly
    # public synthetic records. Unknown/protected data cannot be downgraded.
    provenance = result.provenance or {}
    if (result.classification is not DataClassification.PUBLIC or
            provenance.get("source_type") != "synthetic_demo" or
            provenance.get("trust") != "synthetic"):
        return LocationResult(LocationState.LOCATION_UNAVAILABLE)
    ranked = []
    for record in result.normalized_records:
        lat, lon = record.latitude, record.longitude
        if (isinstance(lat, bool) or isinstance(lon, bool) or
                not isinstance(lat, (int, float)) or not isinstance(lon, (int, float)) or
                not math.isfinite(lat) or not math.isfinite(lon) or
                not -90 <= lat <= 90 or not -180 <= lon <= 180):
            return LocationResult(LocationState.LOCATION_UNAVAILABLE,
                                  provenance=provenance, source_id=result.source_id)
        distance = haversine_km(criteria.latitude, criteria.longitude, lat, lon)
        if distance <= criteria.radius_km:
            ranked.append((distance, record))
    ranked.sort(key=lambda item: (item[0], item[1].record_id or ""))
    matches = tuple(NearbyMatch(record.record_id, record.ward_name, record.zone,
                                record.risk_level, round(distance, 1))
                    for distance, record in ranked[:5])
    return LocationResult(LocationState.AVAILABLE if ranked else LocationState.EMPTY,
                          matches=matches, provenance=provenance,
                          source_id=result.source_id)


_MESSAGES = {
    LocationState.LOCATION_REQUIRED: {
        "en": "Share a location through a compatible client, or name a ward or zone. I cannot infer your location from this chat.",
        "hi": "किसी समर्थित क्लाइंट से स्थान साझा करें या वार्ड/क्षेत्र बताएं। इस चैट से आपका स्थान अनुमानित नहीं किया जा सकता।",
        "mr": "समर्थित क्लायंटमधून स्थान शेअर करा किंवा वॉर्ड/भाग सांगा. या चॅटवरून तुमचे स्थान ओळखता येत नाही.",
    },
    LocationState.CONTEXT_REQUIRED: {
        "en": "Which hotspot results do you mean? Please ask for nearby demo risks first, then I can check the closest one using a location supplied on that turn.",
        "hi": "आप किन हॉटस्पॉट परिणामों की बात कर रहे हैं? पहले आसपास के डेमो जोखिम पूछें, फिर उस प्रश्न के साथ दिए गए स्थान से निकटतम रिकॉर्ड जाँचा जा सकता है।",
        "mr": "तुम्ही कोणत्या हॉटस्पॉट निकालांबद्दल विचारत आहात? आधी जवळचे डेमो धोके विचारा; त्या वेळी दिलेल्या स्थानावरून सर्वात जवळची नोंद तपासता येईल.",
    },
    LocationState.LOCATION_UNAVAILABLE: {
        "en": "Location-based hotspot ranking is unavailable: the current demo hotspot records have no usable coordinates. No official NMC proximity claim can be made.",
        "hi": "स्थान के आधार पर हॉटस्पॉट क्रम उपलब्ध नहीं है: वर्तमान डेमो रिकॉर्ड में उपयोगी निर्देशांक नहीं हैं। इसे आधिकारिक NMC निकटता जानकारी न मानें।",
        "mr": "स्थानावर आधारित हॉटस्पॉट क्रम उपलब्ध नाही: सध्याच्या डेमो नोंदींमध्ये वापरण्याजोगे निर्देशांक नाहीत. ही अधिकृत NMC जवळीक माहिती नाही.",
    },
    LocationState.EMPTY: {
        "en": "No matching records were found within the radius in the currently available synthetic demo dataset. This does not mean the area is safe.",
        "hi": "उपलब्ध सिंथेटिक डेमो डेटासेट में इस दूरी के भीतर कोई मेल खाती प्रविष्टि नहीं मिली। इसका अर्थ यह नहीं है कि क्षेत्र सुरक्षित है।",
        "mr": "उपलब्ध कृत्रिम डेमो डेटासेटमध्ये या अंतरात जुळणारी नोंद सापडली नाही. याचा अर्थ हा भाग सुरक्षित आहे असा नाही.",
    },
    LocationState.STALE: {
        "en": "The hotspot provider data is stale, so I cannot give a current nearby ranking.",
        "hi": "हॉटस्पॉट सेवा का डेटा पुराना है, इसलिए वर्तमान निकटता क्रम नहीं दिया जा सकता।",
        "mr": "हॉटस्पॉट सेवेची माहिती जुनी आहे, त्यामुळे सध्याचा जवळीक क्रम देता येत नाही.",
    },
    LocationState.UNAVAILABLE: {
        "en": "The hotspot data provider is unavailable; nearby risks cannot be checked now.",
        "hi": "हॉटस्पॉट डेटा सेवा उपलब्ध नहीं है; अभी आसपास का जोखिम जाँचा नहीं जा सकता।",
        "mr": "हॉटस्पॉट माहिती सेवा उपलब्ध नाही; सध्या जवळचा धोका तपासता येत नाही.",
    },
    LocationState.UNAUTHORIZED: {
        "en": "You are not authorized to access the requested hotspot data.",
        "hi": "आपको माँगे गए हॉटस्पॉट डेटा तक पहुँचने की अनुमति नहीं है।",
        "mr": "मागितलेली हॉटस्पॉट माहिती पाहण्याची तुम्हाला परवानगी नाही.",
    },
    LocationState.ERROR: {
        "en": "The nearby hotspot check failed. Please try again later.",
        "hi": "आसपास के हॉटस्पॉट की जाँच विफल हुई। कृपया बाद में फिर प्रयास करें।",
        "mr": "जवळच्या हॉटस्पॉटची तपासणी अयशस्वी झाली. कृपया नंतर पुन्हा प्रयत्न करा.",
    },
}


def location_response(result: LocationResult, *, language: str, radius_km: float | None,
                      request_id: str, official_requested: bool = False) -> dict:
    lang = language if language in {"en", "hi", "mr"} else "en"
    metadata = {"request_id": request_id, "route": "structured", "language": lang,
                "location_state": result.state.value}
    if radius_km is not None:
        metadata["radius_km"] = radius_km
    if result.provenance and result.state in {LocationState.AVAILABLE, LocationState.EMPTY}:
        metadata["data_provenance"] = result.provenance.get("origin")
        metadata["source_kind"] = result.provenance.get("source_type")
    evidence = []
    if result.state is LocationState.AVAILABLE:
        intro = {
            "en": "Synthetic/demo hotspot records within the selected radius (nearest first; approximate distances):",
            "hi": "चुनी गई दूरी के भीतर सिंथेटिक/डेमो हॉटस्पॉट रिकॉर्ड (निकटतम पहले; अनुमानित दूरी):",
            "mr": "निवडलेल्या अंतरातील कृत्रिम/डेमो हॉटस्पॉट नोंदी (सर्वात जवळची आधी; अंदाजे अंतर):",
        }[lang]
        lines = [intro]
        for match in result.matches:
            label = match.ward_name or match.zone or f"record {match.record_id or '?'}"
            risk = match.risk_level or "unclassified"
            lines.append(f"{label}: {match.distance_km:.1f} km; {risk} demo risk")
        metadata["proximity_matches"] = [
            {"record_id": match.record_id, "zone": match.zone,
             "distance_km": match.distance_km, "risk_level": match.risk_level}
            for match in result.matches
        ]
        from src.evidence import Evidence
        evidence = [Evidence.for_structured_query(
            source_id=result.source_id or "hotspot_provider",
            summary="Synthetic/demo coordinate proximity query",
            record_count=len(result.matches),
        ).to_dict()]
        answer = "\n".join(lines)
    else:
        if official_requested and result.state is LocationState.LOCATION_UNAVAILABLE:
            answer = {
                "en": "Current official NMC hotspot proximity data is unavailable. I cannot present synthetic demo records as official or current.",
                "hi": "वर्तमान आधिकारिक NMC हॉटस्पॉट निकटता डेटा उपलब्ध नहीं है। सिंथेटिक डेमो रिकॉर्ड को आधिकारिक या वर्तमान नहीं बताया जा सकता।",
                "mr": "सध्याची अधिकृत NMC हॉटस्पॉट जवळीक माहिती उपलब्ध नाही. कृत्रिम डेमो नोंदी अधिकृत किंवा वर्तमान म्हणून दाखवता येत नाहीत.",
            }[lang]
        else:
            answer = _MESSAGES[result.state][lang]
    return {"answer": answer, "sources": [], "metadata": metadata,
            "capability": "STRUCTURED_SQL", "evidence": evidence}
