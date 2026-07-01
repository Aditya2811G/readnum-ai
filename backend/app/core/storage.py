import os
import logging
import shutil
from fastapi import UploadFile
from app.config import settings

logger = logging.getLogger("readnum.storage")

# Create local storage directory fallback
LOCAL_STORAGE_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "storage"
)
os.makedirs(LOCAL_STORAGE_DIR, exist_ok=True)

firebase_initialized = False
bucket = None

try:
    import firebase_admin
    from firebase_admin import credentials, storage

    # Check if Firebase Admin is already initialized by app startup, or initialize it
    try:
        app = firebase_admin.get_app()
        firebase_initialized = True
    except ValueError:
        # If GOOGLE_APPLICATION_CREDENTIALS env var is present, Firebase SDK auto-loads it
        if os.environ.get("GOOGLE_APPLICATION_CREDENTIALS") or os.path.exists(
            "firebase-key.json"
        ):
            key_path = (
                os.environ.get("GOOGLE_APPLICATION_CREDENTIALS") or "firebase-key.json"
            )
            cred = credentials.Certificate(key_path)
            firebase_admin.initialize_app(
                cred,
                {
                    "storageBucket": f"{settings.FIREBASE_PROJECT_ID}.firebasestorage.app"
                },
            )
            firebase_initialized = True
            logger.info(
                "Firebase Admin Storage initialized successfully using certificate."
            )

    if firebase_initialized:
        bucket = storage.bucket()
except Exception as e:
    logger.warning(
        f"Firebase Storage SDK could not be initialized (falling back to local file storage): {str(e)}"
    )


class StorageManager:
    @staticmethod
    def upload_file(upload_file: UploadFile, workspace_id: int) -> str:
        """
        Saves uploaded file to Firebase Storage if initialized;
        otherwise saves to local backend/storage directory.
        Returns the saved file path/reference.
        """
        filename = upload_file.filename
        safe_filename = f"ws_{workspace_id}_{filename}"

        if firebase_initialized and bucket:
            try:
                # Upload to Firebase Storage
                blob = bucket.blob(f"documents/{workspace_id}/{filename}")
                # Stream content directly to Firebase
                blob.upload_from_file(
                    upload_file.file, content_type=upload_file.content_type
                )
                # Make public or fetch URL (we will just store the path reference)
                storage_path = f"gs://{settings.FIREBASE_PROJECT_ID}.firebasestorage.app/documents/{workspace_id}/{filename}"
                logger.info(
                    f"Uploaded file {filename} to Firebase Storage: {storage_path}"
                )
                return storage_path
            except Exception as e:
                logger.error(
                    f"Error uploading to Firebase Storage: {str(e)}. Falling back to local storage."
                )

        # Fallback Local Storage
        local_path = os.path.join(LOCAL_STORAGE_DIR, safe_filename)
        # Reset file cursor just in case
        upload_file.file.seek(0)
        with open(local_path, "wb") as f:
            shutil.copyfileobj(upload_file.file, f)

        logger.info(f"Saved file {filename} to local storage fallback: {local_path}")
        return local_path

    @staticmethod
    def get_local_path(storage_path: str) -> str:
        """
        If the file is stored locally, returns the local path.
        If it's on Firebase, downloads it to a temp local file and returns the path
        so we can run extractors on it.
        """
        if storage_path.startswith("gs://") and firebase_initialized and bucket:
            try:
                # Extract filename and workspace
                # Path format: gs://readnum-ai.firebasestorage.app/documents/{workspace_id}/{filename}
                parts = storage_path.replace(
                    f"gs://{settings.FIREBASE_PROJECT_ID}.firebasestorage.app/", ""
                ).split("/")
                blob_path = "/".join(parts)  # documents/{workspace_id}/{filename}
                filename = parts[-1]
                workspace_id = parts[-2]

                temp_filename = f"temp_ws_{workspace_id}_{filename}"
                temp_path = os.path.join(LOCAL_STORAGE_DIR, temp_filename)

                # Download blob
                blob = bucket.blob(blob_path)
                blob.download_to_filename(temp_path)
                return temp_path
            except Exception as e:
                logger.error(f"Error downloading from Firebase Storage: {str(e)}")
                raise

        # If it's already a local path
        if os.path.exists(storage_path):
            return storage_path

        raise FileNotFoundError(f"Document file not found at: {storage_path}")

    @staticmethod
    def delete_file(storage_path: str) -> None:
        """
        Deletes the file from storage.
        """
        if storage_path.startswith("gs://") and firebase_initialized and bucket:
            try:
                parts = storage_path.replace(
                    f"gs://{settings.FIREBASE_PROJECT_ID}.firebasestorage.app/", ""
                ).split("/")
                blob_path = "/".join(parts)
                blob = bucket.blob(blob_path)
                blob.delete()
                logger.info(f"Deleted Firebase blob: {blob_path}")
                return
            except Exception as e:
                logger.error(f"Error deleting Firebase blob: {str(e)}")

        # Local fallback deletion
        if os.path.exists(storage_path):
            try:
                os.remove(storage_path)
                logger.info(f"Deleted local file: {storage_path}")
            except Exception as e:
                logger.error(f"Error deleting local file: {str(e)}")
