# Deterministic query-domain boundary

`CapabilityRouter` chooses a capability from normalized text before retrieval or
answer generation. This is a routing decision, never an authorization decision.
`UserContext`, document access policy, HotspotProvider scope, and the verifier
continue to apply on every request. No model classifies domains.

## Precedence

1. Injection and workflow mutation requests are refused in chat. Explanations
   of the ARSHA workflow can use governed application-help RAG; asking the
   assistant to create or change a record cannot.
2. Explicit ARSHA capabilities use the existing model-free `SYSTEM_INFO` path.
   Product behavior questions (chat location, reports, review, visibility)
   retrieve only `application_help` documents.
3. Vision and operational/GIS paths retain their existing boundaries. Current
   and official surveillance lookups use the existing structured/provider path;
   a knowledge clause can use the existing hybrid path. Location intent and
   synthetic classification remain provider-controlled.
4. Mosquito and vector-control guidance, including documentary NMC control
   practices, retrieves governed `public_health` evidence. Published-source
   questions stay evidence-based.
5. Clear unrelated, stable general-knowledge questions can use `GENERAL`.
   Current values and unrelated local Nashik facts without a trusted source
   are refused before retrieval or model-only generation. A mixed product-help
   and live price/weather question is refused.

The boundary uses limited deterministic EN/HI/MR phrases and existing
normalization. It is intentionally conservative for ambiguous current/local
requests. Conversation hints may rewrite only supported references; the new
effective question is routed and authorized again. Browser history is not an
authority for domain selection.

## Retrieval isolation and migration

Application-help chunks carry `corpus_domain=application_help`. Governed health
ingestion now assigns `corpus_domain=public_health` explicitly while preserving
source, document ID, version, classification, roles, and provenance metadata.
For a fully tagged index, both domains are filtered in the vector backend
before dense top-K, and BM25/fusion and post-expansion filtering retain the
same boundary. A mixed old index with untagged health chunks retains its
legacy unfiltered dense query plus post-filtering until reingestion; this can
still reduce health dense recall but does not authorize help evidence as health.
Hybrid prompt construction now re-filters expanded chunks to public health.

The local Chroma index was rebuilt from the governed sources for this change.
Other process/deployment indexes need their own governed reingestion before
symmetric health pre-top-K filtering is active. No source text or manifest
classification was changed.

## Limits

These deterministic patterns cover tested intent families, not every possible
paraphrase. An unsupported current/local request receives a refusal rather
than a guessed value. Public synthetic hotspot data remains explicitly labelled
and cannot establish current official NMC facts. The boundary adds no external
live-data source or application workflow capability.
