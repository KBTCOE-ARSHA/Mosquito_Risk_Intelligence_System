# Mosquito RAG — Chatbot Component
### Domain-Specific Public Health Intelligence & Vector Surveillance System

This directory contains the **Chatbot & RAG Intelligence** component for the **Mosquito Risk Intelligence System**.

---

## 📌 Features

1. **Unstructured Knowledge RAG**: Hybrid semantic retrieval (Pinecone / Chroma + BM25 + Cross-Encoder Reranker) over WHO, NVBDCP, and ICMR vector control protocols.
2. **Structured Analytics**: Deterministic natural-language-to-SQL engine with AST validation querying municipal larval indices (House, Breteau, Container, Pupal Index) and disease cases.
3. **Multimodal Citizen Reporting**: Public photo submission with local computer vision risk assessment (`qwen2.5-vl:3b`).
4. **Staff RBAC & Operational GIS**: Role-based access control (Citizen, Field Worker, Admin) with zone scoping and dynamic Leaflet.js mapping.
5. **Multilingual Q&A**: Native query understanding and response generation in English, Hindi (हिन्दी), and Marathi (मराठी).

---

## 🚀 Quick Start

### 1. Install Dependencies
```bash
cd Chatbot
pip install -r requirements.txt
```

### 2. Environment Configuration
Copy `.env.example` to `.env` (optional, defaults to local Chroma and local Ollama):
```bash
cp .env.example .env
```

### 3. Initialize Databases
Seed the local synthetic surveillance and report databases:
```bash
python src/seed_db.py
```

### 4. Ingest Knowledge Base
Ingest the guideline documents into the vector store:
```bash
python src/ingest.py
```

### 5. Run the Service
Start the FastAPI server:
```bash
python -m uvicorn src.api:app --host 0.0.0.0 --port 8000
```
- **Web UI & Citizen Portal**: `http://localhost:8000/ui`
- **Staff Operational Dashboard**: `http://localhost:8000/ui/dashboard.html`
- **Interactive Swagger API Docs**: `http://localhost:8000/docs`

---

## 🧪 Testing

Run the comprehensive pytest suite from the `Chatbot` directory:
```bash
python -m pytest tests/ -q --basetemp=.pytest_temp
```
