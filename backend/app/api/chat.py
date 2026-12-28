import uuid
import json
from fastapi import APIRouter, Depends, HTTPException, status, File, UploadFile
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional, List
from app.database.connection import get_db
from app.config import settings
from app.core.security import get_current_user
from app.repositories.workspace_repository import WorkspaceRepository
from app.services.embedding_service import EmbeddingService
from app.services.rag_service import RAGService

router = APIRouter()
embedding_service = EmbeddingService()
rag_service = RAGService(embedding_service)


class CreateSessionRequest(BaseModel):
    title: Optional[str] = "New Chat Session"
    workspace_id: int


class AskRequest(BaseModel):
    query: str


@router.post("/sessions", status_code=status.HTTP_201_CREATED)
def create_session(
    req: CreateSessionRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    """
    Creates a new conversational chat session inside a workspace.
    """
    uid = current_user["uid"]
    workspace = WorkspaceRepository.get_workspace(db, req.workspace_id)
    if not workspace:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found."
        )
    if workspace.user_id != uid:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Access denied."
        )

    session_id = str(uuid.uuid4())
    db_session = WorkspaceRepository.create_chat_session(
        db=db,
        session_id=session_id,
        title=req.title,
        workspace_id=req.workspace_id,
        user_id=uid,
    )
    return {
        "id": db_session.id,
        "title": db_session.title,
        "workspace_id": db_session.workspace_id,
        "created_at": db_session.created_at,
    }


@router.get("/workspace/{workspace_id}", status_code=status.HTTP_200_OK)
def list_sessions(
    workspace_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    """
    Lists all chat sessions associated with a workspace.
    """
    uid = current_user["uid"]
    workspace = WorkspaceRepository.get_workspace(db, workspace_id)
    if not workspace:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found."
        )
    if workspace.user_id != uid:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Access denied."
        )

    sessions = WorkspaceRepository.get_workspace_chat_sessions(db, workspace_id)
    return [
        {"id": s.id, "title": s.title, "created_at": s.created_at} for s in sessions
    ]


@router.get("/sessions/{session_id}/history", status_code=status.HTTP_200_OK)
def get_session_history(
    session_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    """
    Retrieves the chronological message transcript of a chat session.
    """
    uid = current_user["uid"]
    session = WorkspaceRepository.get_chat_session(db, session_id)
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Session not found."
        )
    if session.user_id != uid:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Access denied."
        )

    history = WorkspaceRepository.get_chat_history(db, session_id)
    return [
        {
            "id": msg.id,
            "sender": msg.sender,
            "content": msg.content,
            "citations": msg.citations,
            "created_at": msg.created_at,
        }
        for msg in history
    ]


@router.post("/sessions/{session_id}/ask", status_code=status.HTTP_200_OK)
def ask_question(
    session_id: str,
    req: AskRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    """
    Streams a citation-grounded RAG response to the user via Server-Sent Events (SSE).
    Saves both the user query and complete model answer in the database.
    """
    uid = current_user["uid"]
    session = WorkspaceRepository.get_chat_session(db, session_id)
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Session not found."
        )
    if session.user_id != uid:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Access denied."
        )

    query = req.query.strip()
    if not query:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Query cannot be empty."
        )

    # 1. Save user message to PostgreSQL
    WorkspaceRepository.create_chat_message(db, session_id, "user", query)

    # 2. Fetch history for context window
    db_history = WorkspaceRepository.get_chat_history(db, session_id)
    chat_history = []
    # Exclude the last user message we just saved so the RAG service receives it as the active query
    for msg in db_history[:-1]:
        chat_history.append({"role": msg.sender, "content": msg.content})

    # 3. Create wrapper generator to capture final output and write to DB
    def sse_generator():
        full_ai_response = ""
        citations = []

        # Call RAG generator
        for event in rag_service.generate_chat_response_stream(
            workspace_id=session.workspace_id, query=query, chat_history=chat_history
        ):
            # Parse events to compile the final model response for storage
            if event.startswith("event: token\n"):
                try:
                    data_part = event.split("data: ")[1].strip()
                    token = json.loads(data_part)
                    full_ai_response += token
                except Exception:
                    pass
            elif event.startswith("event: citations\n"):
                try:
                    data_part = event.split("data: ")[1].strip()
                    citations = json.loads(data_part)
                except Exception:
                    pass
            yield event

        # Write completed response back to database
        if full_ai_response:
            WorkspaceRepository.create_chat_message(
                db=db,
                session_id=session_id,
                sender="assistant",
                content=full_ai_response,
                citations=citations,
            )

    return StreamingResponse(
        sse_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/digit", status_code=status.HTTP_200_OK)
async def recognize_digit(
    file: UploadFile = File(...), current_user: dict = Depends(get_current_user)
):
    """
    Securely recognize a handwritten digit from an uploaded image using Gemini multimodal capability.
    Removes the need for client-side API keys.
    """
    import google.generativeai as genai

    model = genai.GenerativeModel(settings.GEMINI_CHAT_MODEL)

    try:
        content = await file.read()
        payload = [
            "Identify the single handwritten digit or number in this image. Return ONLY the number. No extra text.",
            {"mime_type": file.content_type, "data": content},
        ]

        response = model.generate_content(payload)
        result = response.text.strip() if response.text else "?"
        return {"result": result}
    except Exception as e:
        import traceback

        print("DIGIT RECOGNITION CRASH LOG:")
        traceback.print_exc()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Multimodal recognition failed: {str(e)}",
        )
