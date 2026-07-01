import os
import shutil
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, status
from sqlalchemy.orm import Session
from app.database.connection import get_db
from app.database import models
from app.core.security import get_current_user
from app.core.storage import StorageManager
from app.repositories.document_repository import DocumentRepository
from app.repositories.workspace_repository import WorkspaceRepository
from app.services.document_processor import process_document
from app.services.embedding_service import EmbeddingService

router = APIRouter()
embedding_service = EmbeddingService()


@router.post("/upload", status_code=status.HTTP_201_CREATED)
async def upload_document(
    file: UploadFile = File(...),
    workspace_id: int = Form(...),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    """
    Uploads a document (PDF, DOCX, TXT) to the workspace, processes and chunks it,
    indexes it in ChromaDB, and registers the file in PostgreSQL.
    """
    uid = current_user["uid"]

    # 1. Verify workspace exists and belongs to the current user
    workspace = WorkspaceRepository.get_workspace(db, workspace_id)
    if not workspace:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found."
        )
    if workspace.user_id != uid:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to modify this workspace.",
        )

    # 2. Check file format
    filename = file.filename
    ext = os.path.splitext(filename)[1].lower()
    if ext not in [".pdf", ".docx", ".txt", ".md"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file format: {ext}. We support PDF, DOCX, TXT and MD.",
        )

    # 3. Save raw file to Storage Manager (Firebase Storage / Local fallback)
    try:
        storage_path = StorageManager.upload_file(file, workspace_id)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to store file: {str(e)}",
        )

    local_temp_path = None
    try:
        # 4. Access local copy to parse
        local_temp_path = StorageManager.get_local_path(storage_path)

        # 5. Extract and chunk text
        chunks = process_document(local_temp_path, filename)

        if not chunks:
            # Clean up storage if processing yielded no text
            StorageManager.delete_file(storage_path)
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No readable text found in document.",
            )

        # 6. Index chunks in ChromaDB
        embedding_service.add_document_chunks(workspace_id, chunks)

        # 7. Record document metadata in PostgreSQL
        db_doc = DocumentRepository.create_document(
            db, filename, storage_path, workspace_id
        )

        return {
            "id": db_doc.id,
            "name": db_doc.name,
            "storage_path": db_doc.storage_path,
            "workspace_id": db_doc.workspace_id,
            "chunks_count": len(chunks),
            "created_at": db_doc.created_at,
        }

    except Exception as e:
        # Rollback storage upload if database registration or indexing fails
        StorageManager.delete_file(storage_path)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to index document: {str(e)}",
        )
    finally:
        # 8. Clean up temporary downloaded file if it is separate from local storage path
        if (
            local_temp_path
            and local_temp_path != storage_path
            and os.path.exists(local_temp_path)
        ):
            try:
                os.remove(local_temp_path)
            except Exception:
                pass


@router.get("/workspace/{workspace_id}", status_code=status.HTTP_200_OK)
def list_documents(
    workspace_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    """
    Returns a list of all documents uploaded to a workspace.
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

    docs = DocumentRepository.get_workspace_documents(db, workspace_id)
    return [
        {
            "id": doc.id,
            "name": doc.name,
            "storage_path": doc.storage_path,
            "created_at": doc.created_at,
        }
        for doc in docs
    ]


@router.delete("/{doc_id}", status_code=status.HTTP_200_OK)
def delete_document(
    doc_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    """
    Deletes a document from the database, removes its vector chunks from ChromaDB,
    and purges its file from Storage.
    """
    uid = current_user["uid"]
    doc = DocumentRepository.get_document(db, doc_id)
    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Document not found."
        )

    # Verify workspace ownership
    workspace = WorkspaceRepository.get_workspace(db, doc.workspace_id)
    if workspace.user_id != uid:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Action forbidden."
        )

    # 1. Delete chunks from ChromaDB
    embedding_service.delete_document_chunks(doc.workspace_id, doc.name)

    # 2. Delete raw file from Storage
    StorageManager.delete_file(doc.storage_path)

    # 3. Delete record from PostgreSQL
    DocumentRepository.delete_document(db, doc_id)

    return {"detail": f"Document '{doc.name}' deleted successfully."}
