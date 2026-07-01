from sqlalchemy.orm import Session
from typing import List, Optional, Dict, Any
from app.database import models


class WorkspaceRepository:
    # --- WORKSPACE CRUD ---
    @staticmethod
    def create_workspace(db: Session, name: str, user_id: str) -> models.Workspace:
        db_ws = models.Workspace(name=name, user_id=user_id)
        db.add(db_ws)
        db.commit()
        db.refresh(db_ws)
        return db_ws

    @staticmethod
    def get_workspace(db: Session, workspace_id: int) -> Optional[models.Workspace]:
        return (
            db.query(models.Workspace)
            .filter(models.Workspace.id == workspace_id)
            .first()
        )

    @staticmethod
    def get_user_workspaces(db: Session, user_id: str) -> List[models.Workspace]:
        return (
            db.query(models.Workspace)
            .filter(models.Workspace.user_id == user_id)
            .order_by(models.Workspace.created_at.desc())
            .all()
        )

    @staticmethod
    def delete_workspace(db: Session, workspace_id: int) -> bool:
        db_ws = (
            db.query(models.Workspace)
            .filter(models.Workspace.id == workspace_id)
            .first()
        )
        if db_ws:
            db.delete(db_ws)
            db.commit()
            return True
        return False

    # --- CHAT SESSION CRUD ---
    @staticmethod
    def create_chat_session(
        db: Session, session_id: str, title: str, workspace_id: int, user_id: str
    ) -> models.ChatSession:
        db_session = models.ChatSession(
            id=session_id, title=title, workspace_id=workspace_id, user_id=user_id
        )
        db.add(db_session)
        db.commit()
        db.refresh(db_session)
        return db_session

    @staticmethod
    def get_chat_session(db: Session, session_id: str) -> Optional[models.ChatSession]:
        return (
            db.query(models.ChatSession)
            .filter(models.ChatSession.id == session_id)
            .first()
        )

    @staticmethod
    def get_workspace_chat_sessions(
        db: Session, workspace_id: int
    ) -> List[models.ChatSession]:
        return (
            db.query(models.ChatSession)
            .filter(models.ChatSession.workspace_id == workspace_id)
            .order_by(models.ChatSession.created_at.desc())
            .all()
        )

    @staticmethod
    def create_chat_message(
        db: Session,
        session_id: str,
        sender: str,
        content: str,
        citations: Optional[List[Dict[str, Any]]] = None,
    ) -> models.ChatMessage:
        db_msg = models.ChatMessage(
            session_id=session_id, sender=sender, content=content, citations=citations
        )
        db.add(db_msg)
        db.commit()
        db.refresh(db_msg)
        return db_msg

    @staticmethod
    def get_chat_history(db: Session, session_id: str) -> List[models.ChatMessage]:
        return (
            db.query(models.ChatMessage)
            .filter(models.ChatMessage.session_id == session_id)
            .order_by(models.ChatMessage.created_at.asc())
            .all()
        )

    # --- NOTES ---
    @staticmethod
    def save_note(
        db: Session, title: str, content: str, workspace_id: int
    ) -> models.Note:
        # Check if note already exists for this workspace (we keep one main summary note or update it)
        db_note = (
            db.query(models.Note)
            .filter(models.Note.workspace_id == workspace_id)
            .first()
        )
        if db_note:
            db_note.title = title
            db_note.content = content
        else:
            db_note = models.Note(
                title=title, content=content, workspace_id=workspace_id
            )
            db.add(db_note)
        db.commit()
        db.refresh(db_note)
        return db_note

    @staticmethod
    def get_note(db: Session, workspace_id: int) -> Optional[models.Note]:
        return (
            db.query(models.Note)
            .filter(models.Note.workspace_id == workspace_id)
            .first()
        )

    # --- QUIZ ---
    @staticmethod
    def save_quiz(
        db: Session, title: str, questions: List[Dict[str, Any]], workspace_id: int
    ) -> models.Quiz:
        db_quiz = (
            db.query(models.Quiz)
            .filter(models.Quiz.workspace_id == workspace_id)
            .first()
        )
        if db_quiz:
            db_quiz.title = title
            db_quiz.questions = questions
        else:
            db_quiz = models.Quiz(
                title=title, questions=questions, workspace_id=workspace_id
            )
            db.add(db_quiz)
        db.commit()
        db.refresh(db_quiz)
        return db_quiz

    @staticmethod
    def get_quiz(db: Session, workspace_id: int) -> Optional[models.Quiz]:
        return (
            db.query(models.Quiz)
            .filter(models.Quiz.workspace_id == workspace_id)
            .first()
        )

    # --- FLASHCARDS ---
    @staticmethod
    def save_flashcards(
        db: Session, flashcards: List[Dict[str, str]], workspace_id: int
    ) -> List[models.Flashcard]:
        # Delete old flashcards for clean rebuild
        db.query(models.Flashcard).filter(
            models.Flashcard.workspace_id == workspace_id
        ).delete()

        db_flashcards = []
        for card in flashcards:
            db_card = models.Flashcard(
                front=card["front"], back=card["back"], workspace_id=workspace_id
            )
            db.add(db_card)
            db_flashcards.append(db_card)

        db.commit()
        return db_flashcards

    @staticmethod
    def get_flashcards(db: Session, workspace_id: int) -> List[models.Flashcard]:
        return (
            db.query(models.Flashcard)
            .filter(models.Flashcard.workspace_id == workspace_id)
            .all()
        )
