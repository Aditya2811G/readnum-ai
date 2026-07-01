from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional, List
from app.database.connection import get_db
from app.core.security import get_current_user
from app.repositories.workspace_repository import WorkspaceRepository
from app.services.embedding_service import EmbeddingService
from app.services.workspace_service import WorkspaceService

router = APIRouter()
embedding_service = EmbeddingService()
workspace_service = WorkspaceService(embedding_service)


class CreateWorkspaceRequest(BaseModel):
    name: str


@router.post("/", status_code=status.HTTP_201_CREATED)
def create_workspace(
    req: CreateWorkspaceRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    """
    Creates a new workspace folder for grouping study documents.
    """
    uid = current_user["uid"]
    name = req.name.strip()
    if not name:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Workspace name cannot be empty.",
        )

    db_ws = WorkspaceRepository.create_workspace(db, name, uid)
    return {"id": db_ws.id, "name": db_ws.name, "created_at": db_ws.created_at}


@router.get("/", status_code=status.HTTP_200_OK)
def list_workspaces(
    db: Session = Depends(get_db), current_user: dict = Depends(get_current_user)
):
    """
    Lists all workspaces belonging to the authenticated user.
    """
    uid = current_user["uid"]
    workspaces = WorkspaceRepository.get_user_workspaces(db, uid)
    return [
        {"id": ws.id, "name": ws.name, "created_at": ws.created_at} for ws in workspaces
    ]


@router.delete("/{workspace_id}", status_code=status.HTTP_200_OK)
def delete_workspace(
    workspace_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    """
    Deletes a workspace, its associated documents/notes/chats from PostgreSQL,
    and purges its vector index from ChromaDB.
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

    # 1. Delete ChromaDB collection
    embedding_service.delete_workspace_collection(workspace_id)

    # 2. Delete PostgreSQL records (cascade delete takes care of docs, chats, study materials)
    WorkspaceRepository.delete_workspace(db, workspace_id)

    return {"detail": f"Workspace '{workspace.name}' and all associated data deleted."}


# --- STUDY STUDIO GENERATORS ---


@router.post("/{workspace_id}/notes", status_code=status.HTTP_200_OK)
def generate_study_notes(
    workspace_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    """
    Triggers Gemini to analyze all documents in the workspace and generate markdown notes.
    Saves the notes to PostgreSQL.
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

    try:
        notes_data = workspace_service.generate_notes(workspace_id)
        db_note = WorkspaceRepository.save_note(
            db=db,
            title=notes_data["title"],
            content=notes_data["content"],
            workspace_id=workspace_id,
        )
        return {
            "id": db_note.id,
            "title": db_note.title,
            "content": db_note.content,
            "updated_at": db_note.created_at,
        }
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e)
        )


@router.get("/{workspace_id}/notes", status_code=status.HTTP_200_OK)
def get_study_notes(
    workspace_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    """
    Retrieves the generated markdown notes for a workspace.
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

    note = WorkspaceRepository.get_note(db, workspace_id)
    if not note:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Notes not yet generated for this workspace.",
        )

    return {"id": note.id, "title": note.title, "content": note.content}


@router.post("/{workspace_id}/quiz", status_code=status.HTTP_200_OK)
def generate_study_quiz(
    workspace_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    """
    Triggers Gemini to analyze workspace documents and generate multiple-choice questions.
    Saves the quiz to PostgreSQL.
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

    try:
        quiz_data = workspace_service.generate_quiz(workspace_id)
        db_quiz = WorkspaceRepository.save_quiz(
            db=db,
            title=quiz_data.get("title", "Study Quiz"),
            questions=quiz_data.get("questions", []),
            workspace_id=workspace_id,
        )
        return {
            "id": db_quiz.id,
            "title": db_quiz.title,
            "questions": db_quiz.questions,
        }
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e)
        )


@router.get("/{workspace_id}/quiz", status_code=status.HTTP_200_OK)
def get_study_quiz(
    workspace_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    """
    Retrieves the generated quiz for a workspace.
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

    quiz = WorkspaceRepository.get_quiz(db, workspace_id)
    if not quiz:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Quiz not yet generated for this workspace.",
        )

    return {"id": quiz.id, "title": quiz.title, "questions": quiz.questions}


@router.post("/{workspace_id}/flashcards", status_code=status.HTTP_200_OK)
def generate_study_flashcards(
    workspace_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    """
    Triggers Gemini to analyze workspace documents and generate flippable term flashcards.
    Saves flashcards to PostgreSQL.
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

    try:
        flashcards_list = workspace_service.generate_flashcards(workspace_id)
        db_flashcards = WorkspaceRepository.save_flashcards(
            db=db, flashcards=flashcards_list, workspace_id=workspace_id
        )
        return [
            {"id": card.id, "front": card.front, "back": card.back}
            for card in db_flashcards
        ]
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e)
        )


@router.get("/{workspace_id}/flashcards", status_code=status.HTTP_200_OK)
def get_study_flashcards(
    workspace_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    """
    Retrieves the generated flashcards list for a workspace.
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

    cards = WorkspaceRepository.get_flashcards(db, workspace_id)
    if not cards:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Flashcards not yet generated.",
        )

    return [{"id": card.id, "front": card.front, "back": card.back} for card in cards]
