# ADR-001: Embedding Model Selection

Decision:
Use `sentence-transformers/all-MiniLM-L6-v2` executed on CPU.

Reason:
Fits within local hardware constraints (RTX 2050 4GB VRAM). Running embeddings on CPU reserves GPU VRAM exclusively for Ollama LLM inference.

Alternatives:
- Cloud API (OpenAI / Cohere) — rejected due to offline requirement and cost.
- GPU 768-dim models — rejected to avoid VRAM contention with LLM.

Chosen:
`sentence-transformers/all-MiniLM-L6-v2` on CPU.

Revisit:
If GPU is upgraded to ≥ 8GB VRAM or local embedding speed becomes a bottleneck.
