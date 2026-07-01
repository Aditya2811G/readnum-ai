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
3.  **Document Ingestion Engine:** Extracts raw texts, executes recursive chunking, generates embeddings with Gemini `text-embedding-004`, and indexes them in ChromaDB.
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

## 🚀 Tech Stack

-   **Backend:** FastAPI, Pydantic, SQLAlchemy, Python-Jose
-   **Database:** PostgreSQL, ChromaDB (Vector Database)
-   **AI Model Integration:** Google GenAI SDK (Gemini 1.5 Flash, text-embedding-004)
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
