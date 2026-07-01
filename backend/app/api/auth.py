from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session
from app.database.connection import get_db
from app.database import models
from app.core.security import get_current_user

router = APIRouter()

@router.post("/sync", status_code=status.HTTP_200_OK)
def sync_user(
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Syncs authenticated Firebase user with the local PostgreSQL database.
    If the user does not exist locally, they will be registered.
    """
    uid = current_user["uid"]
    email = current_user["email"]
    name = current_user["name"]
    
    # Check if user exists
    db_user = db.query(models.User).filter(models.User.id == uid).first()
    
    if not db_user:
        # Create user
        db_user = models.User(
            id=uid,
            email=email,
            display_name=name
        )
        db.add(db_user)
        db.commit()
        db.refresh(db_user)
        
    return {
        "id": db_user.id,
        "email": db_user.email,
        "display_name": db_user.display_name,
        "created_at": db_user.created_at
    }
