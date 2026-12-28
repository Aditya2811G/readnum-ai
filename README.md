# ReadNum AI — Production-Grade AI Knowledge Workspace & RAG Pipeline

ReadNum AI is a production-grade, state-of-the-art **AI Knowledge Workspace** (similar to NotebookLM and ChatPDF) that ingests PDFs, DOCX, and TXT files, builds a hybrid dense-sparse vector index, and enables citation-grounded conversational search, automated study guides, quizzes, flippable flashcards, and handwritten digit recognition.

---

## 🛠️ System Architecture

The project utilizes **Clean Architecture** patterns adhering to **SOLID** principles, ensuring clear boundaries between entities, business services, controllers, and database adapters.

```mermaid
graph TD
    Client[Web Browser Client] -->|API Calls / JWT| FastAPI[FastAPI Backend]
    FastAPI --> FirebaseAuth[Firebase JWT Auth Dependency]
    FirebaseAuth --> Router[API Routers]
    Router --> DocumentService[Document Service]
    Router --> ChatService[Chat Service]
    Router --> WorkspaceService[Workspace Service]
    DocumentService --> FirebaseStorage[Firebase Storage SDK]
    DocumentService --> Chunking[Recursive Chunking]
    Chunking --> EmbeddingService[Gemini Embedding API]
    EmbeddingService --> ChromaDB[(ChromaDB Vector Store)]
    ChatService --> HybridRetriever[Hybrid Search Retriever]
    HybridRetriever --> ChromaDB
    HybridRetriever --> BM25[BM25 Index]
    HybridRetriever --> Gemini[Gemini API]
    Router --> PostgreSQL[(PostgreSQL Database)]
```

### Key Architectural Layers:
1.  **FastAPI Gateway (Uvicorn):** Serves asynchronous REST endpoints, manages CORS middleware, and exposes OpenAPI Swagger documentation (`/docs`).
2.  **Firebase JWT Security Middleware:** Decodes, parses, and validates signature algorithms of client tokens using Google public Firebase certificates.
3.  **Document Ingestion Engine:** Extracts raw texts, executes recursive chunking, generates embeddings with Gemini `gemini-embedding-001`, and indexes them in ChromaDB.
4.  **Hybrid Retrieval Engine:** Combines semantic (dense) search with lexical (sparse BM25) search using **Reciprocal Rank Fusion (RRF)**.
5.  **AI Workspace Services:** Generates study notes, multiple-choice quizzes, and vocabulary flashcards using Gemini structured JSON generation.
6.  **Persistence Layers:** PostgreSQL handles relational metadata (users, workspaces, chats, flashcards) and ChromaDB handles vector storage.

---

## ✨ Features

-   **Multi-Document Ingestion:** Support for PDF, DOCX, TXT, and Markdown files.
-   **Recursive Character Chunking:** Native paragraph-to-sentence text segmentation (1000 size, 200 overlap) maintaining context.
-   **Hybrid Retrieval (Dense + BM25):** Combines conceptual similarity (embeddings) with keyword matches (names, IDs, exact matches).
-   **SSE streaming with citations:** Delivers responses in real-time using Server-Sent Events (SSE) and displays clickable source citations linking to matching document pages.
-   **AI Study Studio:** Generates structured notes, dynamic quizzes with explanations, and flippable study flashcards in structured JSON.
-   **Digit utility:** A sandboxed handwritten digit recognizer using Gemini's multimodal capabilities.
-   **Containerized Environment:** Run the entire application locally with a single command via Docker Compose.

---

## 📊 Evaluation

<!-- EVAL:START -->
| Method | Recall@1 | Recall@5 (95% CI) | MRR@5 | p50 latency | p95 latency |
|---|---|---|---|---|---|
| BM25 only | 0.350 | 0.533 (0.40-0.67) | 0.421 | 166.1 ms | 324.4 ms |
| Dense only | 0.433 | 0.583 (0.45-0.70) | 0.494 | 52.0 ms | 121.3 ms |
| Hybrid (RRF) | 0.400 | 0.667 (0.55-0.78) | 0.512 | 239.8 ms | 422.3 ms |
| Hybrid + reranker | 0.567 | 0.733 (0.62-0.85) | 0.633 | 1767.6 ms | 2943.5 ms |

60 questions, 4 documents, 660 chunks. Dense embeddings: `all-MiniLM-L6-v2`. Latency: 180 timed queries per method on a 12-core CPU. All 60 questions were reviewed by a person.

![Retrieval quality and latency by method](backend/evaluation/results/minilm/chart.png)

| Recall@5 by question style | Keyword (n=24) | Paraphrase (n=36) |
|---|---|---|
| BM25 only | 0.875 | 0.306 |
| Dense only | 0.833 | 0.417 |
| Hybrid (RRF) | 0.958 | 0.472 |
| Hybrid + reranker | 0.958 | 0.583 |

| Hybrid (RRF) compared with | Recall@5 difference (95% CI) | MRR@5 difference (95% CI) |
|---|---|---|
| BM25 only | +0.133 (+0.03 to +0.23) | +0.091 (+0.01 to +0.17) |
| Dense only | +0.083 (+0.02 to +0.17) | +0.018 (-0.04 to +0.08) |
| Hybrid + reranker | -0.067 (-0.15 to +0.00) | -0.121 (-0.19 to -0.06) |
<!-- EVAL:END -->

### Reproduce it

No API key needed. Use Python 3.10 or 3.11:

```bash
cd backend
pip install -r requirements-eval.txt
python -m evaluation.run_eval --update-readme
```

This one command downloads two small pinned models, indexes the documents, runs every question through every method, and rewrites the tables and chart above. To measure the production Gemini embeddings instead, put `GEMINI_API_KEY` in `backend/.env` and add `--embedder gemini`.

### How it works

-   **Same code as the app.** Documents go through the app's own chunking, ChromaDB indexing, BM25 and RRF functions. Only the embedding call is swapped for a local model.
-   **Documents.** Four public-domain NIST Digital Identity Guidelines (three PDFs, one DOCX), stored in `backend/evaluation/corpus`.
-   **Questions.** Passages were picked by seeded random sampling, then drafted into questions with an LLM. "Keyword" questions use the document's own terms. "Paraphrase" questions use everyday words.
-   **Labels.** Each question stores its page and a word-for-word evidence quote. A retrieved chunk counts as correct only if it contains an evidence quote. After a first run, unlabelled results in the pooled top 5 of all methods were checked, and passages that also answer a question were added as correct.
-   **Recall@k.** Share of questions with a correct chunk in the top k. The app gives the LLM five chunks, so Recall@5 is the share of questions it has a chance to answer.
-   **MRR@5.** Average of 1/rank of the first correct chunk (1st = 1, 2nd = 0.5, not in the top 5 = 0).
-   **Confidence intervals.** 10,000 bootstrap resamples with a fixed seed. If a difference's interval contains 0, this test set cannot separate the two methods.

### What the evaluation changed

-   The first runs gave slightly different results each time. The cause was ChromaDB's default `hnsw:search_ef` of 10, which returned only about 88% of the true top 10 nearest chunks on this corpus. The app now uses 200, chosen by comparing against exact search and not by tuning on the question labels.

### Limitations

-   The headline numbers use `all-MiniLM-L6-v2`, not the Gemini embeddings used in production. Gemini results may differ, and its latency would include a network call.
-   The test set is small and covers one subject area, so treat small gaps as uncertain.
-   LLM-drafted questions may not match what real users ask.
-   Pooled checking can still miss a correct passage that no method returned.
-   This measures retrieval only, not whether the final answer is correct or faithful.
-   Latency depends on the machine. BM25 is rebuilt from the whole workspace on every query, so its cost grows with the number of documents.
-   DOCX files have no page numbers in the app, and text inside DOCX tables is not indexed.

---

## 🚀 Tech Stack

-   **Backend:** FastAPI, Pydantic, SQLAlchemy, Python-Jose
-   **Database:** PostgreSQL, ChromaDB (Vector Database)
-   **AI Model Integration:** Google GenAI SDK (Gemini 3.5 Flash-Lite, gemini-embedding-001)
-   **Text Parsers:** PyPDF, Python-Docx, Rank-BM25
-   **Frontend:** HTML5, CSS3 (Modern Glassmorphic design), Vanilla Javascript (ES6+, SSE Client)
-   **DevOps:** Docker, Docker Compose, GitHub Actions CI

---

## ⚙️ Installation & Local Setup

### Prerequisites
-   Docker and Docker Compose installed.
-   A Google Gemini API Key.
-   A Firebase Project setup (Auth enabled).

### Running with Docker Compose (Recommended)
1. Clone the repository.
2. In the `backend` folder, copy `.env.example` to `.env` and fill in your details:
   ```bash
   GEMINI_API_KEY="your-gemini-api-key"
   FIREBASE_PROJECT_ID="your-firebase-project-id"
   ```
3. Start the services:
   ```bash
   docker-compose up --build
   ```
4. Access the backend Swagger docs at `http://localhost:8000/docs`.

### Running Locally without Docker
1. **Setup Database:** Start a local PostgreSQL server and create a database named `readnum`.
2. **Setup Python Virtual Environment:**
   ```bash
   cd backend
   python -m venv venv
   source venv/bin/activate  # On Windows use: venv\Scripts\activate
   pip install -r requirements.txt
   ```
3. **Configure Environment Variables:** Create a `.env` file under `backend/` and set:
   ```text
   DATABASE_URL="postgresql://postgres:postgres@localhost:5432/readnum"
   GEMINI_API_KEY="your-gemini-key"
   FIREBASE_PROJECT_ID="your-firebase-project-id"
   CHROMA_PERSIST_DIR="./chroma_db"
   ```
4. **Start Backend Server:**
   ```bash
   uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
   ```
5. **Open Frontend:** Serve the `frontend/` directory using any local static server (e.g. Live Server in VS Code) on `http://localhost:5500`.

---

## 💡 Deep-Dive on Key Engineering Implementations

### 1. Hybrid Search & Reciprocal Rank Fusion (RRF)
To prevent search failures on exact keywords (e.g. searching for a product code "X-901"), semantic vectors (which cluster conceptually) are combined with BM25 keyword frequencies. Scores are fused using:

$$RRF(d) = \sum_{m \in M} \frac{1}{k + \text{rank}_m(d)}$$

Where $k = 60$ (constant balancing impact of high ranks) and $\text{rank}_m(d)$ is the position of document $d$ in search run $m$.

### 2. Secure Stateless JWT Auth
The client passes the Firebase ID token in the authorization header:
`Authorization: Bearer <ID_TOKEN>`.
The backend security middleware:
1.  Fetches Google's public certificates dynamically and caches them.
2.  Verifies the token signature using RS256 algorithm.
3.  Validates that `aud` matches `FIREBASE_PROJECT_ID` and the token is not expired.
4.  Syncs/registers user information in PostgreSQL.
