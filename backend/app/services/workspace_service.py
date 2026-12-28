import logging
import json
from typing import List, Dict, Any
from pydantic import BaseModel, Field
import google.generativeai as genai
from app.config import settings
from app.services.embedding_service import EmbeddingService

logger = logging.getLogger("readnum.workspace")


# Define Pydantic structures for Gemini's response_schema
class QuizQuestion(BaseModel):
    question: str = Field(..., description="The multiple choice question text.")
    options: List[str] = Field(
        ..., description="Exactly four options for the question."
    )
    answer: str = Field(
        ..., description="The exact correct option string matching one of the options."
    )
    explanation: str = Field(
        ..., description="Explanation of why this option is correct."
    )


class QuizResponse(BaseModel):
    title: str = Field(..., description="Brief, descriptive title for the quiz.")
    questions: List[QuizQuestion] = Field(
        ..., description="List of 5 to 10 multiple choice questions."
    )


class FlashcardItem(BaseModel):
    front: str = Field(
        ..., description="Key term, concept, or question on the front side."
    )
    back: str = Field(
        ..., description="Definition, formula, explanation, or answer on the back side."
    )


class FlashcardsResponse(BaseModel):
    flashcards: List[FlashcardItem] = Field(
        ..., description="List of 5 to 12 study flashcards."
    )


class WorkspaceService:
    def __init__(self, embedding_service: EmbeddingService):
        self.embedding_service = embedding_service
        self.chroma_client = embedding_service.chroma_client
        self.model = genai.GenerativeModel(settings.GEMINI_CHAT_MODEL)

    def _get_workspace_text_corpus(self, workspace_id: int) -> str:
        """
        Gathers all text chunks indexed in the workspace from ChromaDB.
        Leverages Gemini's large context window (1M+ tokens) to process the entire corpus.
        """
        collection_name = self.embedding_service._get_collection_name(workspace_id)
        try:
            collection = self.chroma_client.get_collection(name=collection_name)
            data = collection.get(include=["documents"])
            if data and data["documents"]:
                return "\n\n".join(data["documents"])
        except Exception as e:
            logger.warning(
                f"Could not load text corpus for workspace {workspace_id}: {str(e)}"
            )
        return ""

    def generate_notes(self, workspace_id: int) -> Dict[str, Any]:
        """
        Generates a comprehensive study guide/summary of all documents in the workspace in Markdown.
        """
        corpus = self._get_workspace_text_corpus(workspace_id)
        if not corpus:
            return {
                "title": "Empty Workspace",
                "content": "No document content found in the workspace.",
            }

        prompt = (
            "You are an expert study helper. Below is the complete text extracted from the user's study materials "
            "in this workspace. Read through it and generate a comprehensive, highly structured study guide/notes "
            "document in clean GitHub-Flavored Markdown. Include key definitions, formulas, major concepts, bullet points, "
            "and summaries. Break it down using appropriate headings (#, ##, ###).\n\n"
            f"Study Material Corpus:\n{corpus}\n\n"
            "Study Guide Content:"
        )

        try:
            response = self.model.generate_content(prompt)
            title = "Study Notes & Summary"
            # Attempt to extract a title from the first heading if exists
            first_line = response.text.split("\n")[0]
            if first_line.startswith("# "):
                title = first_line.replace("# ", "").strip()

            return {"title": title, "content": response.text}
        except Exception as e:
            logger.error(f"Error generating study notes: {str(e)}")
            raise

    def generate_quiz(self, workspace_id: int) -> Dict[str, Any]:
        """
        Generates a multiple-choice quiz based on the workspace corpus.
        Enforces a strict JSON output matching QuizResponse Pydantic schema.
        """
        corpus = self._get_workspace_text_corpus(workspace_id)
        if not corpus:
            return {"title": "Empty Quiz", "questions": []}

        prompt = (
            "Analyze the following study material and generate a high-quality quiz with multiple choice questions. "
            "Create questions that test understanding of core concepts, facts, and definitions. "
            "Ensure options are realistic, and provide clear explanations.\n\n"
            f"Study Material Corpus:\n{corpus}"
        )

        try:
            response = self.model.generate_content(
                prompt,
                generation_config=genai.GenerationConfig(
                    response_mime_type="application/json", response_schema=QuizResponse
                ),
            )
            # Parse verified JSON
            quiz_data = json.loads(response.text)
            return quiz_data
        except Exception as e:
            logger.error(f"Error generating quiz: {str(e)}")
            raise

    def generate_flashcards(self, workspace_id: int) -> List[Dict[str, str]]:
        """
        Generates flippable study flashcards based on the workspace corpus.
        Enforces a strict JSON output matching FlashcardsResponse Pydantic schema.
        """
        corpus = self._get_workspace_text_corpus(workspace_id)
        if not corpus:
            return []

        prompt = (
            "Analyze the following study material and generate flashcards. "
            "Each flashcard must contain a clear, concise question, term, or concept on the front, "
            "and its definition, answer, or explanation on the back.\n\n"
            f"Study Material Corpus:\n{corpus}"
        )

        try:
            response = self.model.generate_content(
                prompt,
                generation_config=genai.GenerationConfig(
                    response_mime_type="application/json",
                    response_schema=FlashcardsResponse,
                ),
            )
            flashcard_data = json.loads(response.text)
            return flashcard_data.get("flashcards", [])
        except Exception as e:
            logger.error(f"Error generating flashcards: {str(e)}")
            raise
