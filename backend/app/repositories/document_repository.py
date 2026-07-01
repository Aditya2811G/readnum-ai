from sqlalchemy.orm import Session
from typing import List, Optional
from app.database import models


class DocumentRepository:
    @staticmethod
    def create_document(
        db: Session, name: str, storage_path: str, workspace_id: int
    ) -> models.Document:
        db_doc = models.Document(
            name=name, storage_path=storage_path, workspace_id=workspace_id
        )
        db.add(db_doc)
        db.commit()
        db.refresh(db_doc)
        return db_doc

    @staticmethod
    def get_document(db: Session, doc_id: int) -> Optional[models.Document]:
        return db.query(models.Document).filter(models.Document.id == doc_id).first()

    @staticmethod
    def get_workspace_documents(
        db: Session, workspace_id: int
    ) -> List[models.Document]:
        return (
            db.query(models.Document)
            .filter(models.Document.workspace_id == workspace_id)
            .all()
        )

    @staticmethod
    def delete_document(db: Session, doc_id: int) -> bool:
        db_doc = db.query(models.Document).filter(models.Document.id == doc_id).first()
        if db_doc:
            db.delete(db_doc)
            db.commit()
            return True
        return False
