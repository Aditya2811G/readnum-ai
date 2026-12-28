import logging
import google.generativeai as genai
import chromadb
from typing import List, Dict, Any
from app.config import settings

logger = logging.getLogger("readnum.embeddings")

# Configure Gemini API
genai.configure(api_key=settings.GEMINI_API_KEY)


class EmbeddingService:
    def __init__(self):
        # Initialize ChromaDB Client
        if settings.CHROMA_HOST:
            logger.info(
                f"Connecting to remote ChromaDB client at {settings.CHROMA_HOST}:{settings.CHROMA_PORT}"
            )
            self.chroma_client = chromadb.HttpClient(
                host=settings.CHROMA_HOST, port=settings.CHROMA_PORT
            )
        else:
            logger.info(
                f"Initializing local persistent ChromaDB client at {settings.CHROMA_PERSIST_DIR}"
            )
            self.chroma_client = chromadb.PersistentClient(
                path=settings.CHROMA_PERSIST_DIR
            )

    def _get_collection_name(self, workspace_id: int) -> str:
        """
        Helper to return a valid ChromaDB collection name for a workspace.
        Chroma naming rules: 3-63 chars, alphanumeric, starts/ends with alphanumeric.
        """
        return f"workspace-{workspace_id}"

    def get_text_embeddings(
        self, texts: List[str], is_query: bool = False
    ) -> List[List[float]]:
        """
        Generate dense vector embeddings using the configured Gemini model.
        Applies task_type='retrieval_query' for query vectors and
        task_type='retrieval_document' for document vectors (asymmetric search).
        """
        try:
            task_type = "retrieval_query" if is_query else "retrieval_document"

            # API expects content list (singular in SDK)
            response = genai.embed_content(
                model=settings.GEMINI_EMBEDDING_MODEL,
                content=texts,
                task_type=task_type,
            )

            # response["embedding"] contains list of embedding vectors
            embeddings = response.get("embedding", [])
            # Handle single vs list response format
            if len(texts) == 1 and not isinstance(embeddings[0], list):
                return [embeddings]
            return embeddings
        except Exception as e:
            logger.error(f"Error generating Gemini embeddings: {str(e)}")
            raise

    def add_document_chunks(
        self, workspace_id: int, chunks: List[Dict[str, Any]]
    ) -> None:
        """
        Indexes chunks into the workspace-specific ChromaDB collection.
        """
        if not chunks:
            return

        collection_name = self._get_collection_name(workspace_id)
        # Chroma's default search_ef (10) skips many true nearest neighbours and
        # makes results vary between index builds. 200 is close to exact search.
        collection = self.chroma_client.get_or_create_collection(
            name=collection_name, metadata={"hnsw:search_ef": 200}
        )

        texts = [chunk["text"] for chunk in chunks]
        embeddings = self.get_text_embeddings(texts, is_query=False)

        ids = []
        metadatas = []
        documents = []

        for idx, chunk in enumerate(chunks):
            # Create a unique chunk identifier
            chunk_id = f"{chunk['doc_name']}_p{chunk['page']}_c{idx}"
            ids.append(chunk_id)
            documents.append(chunk["text"])
            metadatas.append(
                {
                    "doc_name": chunk["doc_name"],
                    "page": int(chunk["page"]),
                    "workspace_id": int(workspace_id),
                }
            )

        collection.add(
            ids=ids, embeddings=embeddings, metadatas=metadatas, documents=documents
        )
        logger.info(f"Indexed {len(chunks)} chunks into collection: {collection_name}")

    def search_similar_chunks(
        self, workspace_id: int, query: str, top_k: int = 5
    ) -> List[Dict[str, Any]]:
        """
        Performs semantic dense vector search over the workspace collection.
        """
        collection_name = self._get_collection_name(workspace_id)
        try:
            collection = self.chroma_client.get_collection(name=collection_name)
        except Exception:
            # Collection doesn't exist yet, return empty
            return []

        query_embedding = self.get_text_embeddings([query], is_query=True)[0]

        results = collection.query(
            query_embeddings=[query_embedding],
            n_results=top_k,
            include=["documents", "metadatas", "distances"],
        )

        formatted_results = []
        if results and "documents" in results and results["documents"]:
            # results lists are nested since they support multiple queries
            docs = results["documents"][0]
            metas = results["metadatas"][0]
            dists = results["distances"][0]

            for idx in range(len(docs)):
                formatted_results.append(
                    {
                        "text": docs[idx],
                        "metadata": metas[idx],
                        "score": dists[
                            idx
                        ],  # Distance (cosine/L2 depending on Chroma setup)
                    }
                )

        return formatted_results

    def delete_document_chunks(self, workspace_id: int, doc_name: str) -> None:
        """
        Deletes all chunks belonging to a specific document from Chroma DB.
        """
        collection_name = self._get_collection_name(workspace_id)
        try:
            collection = self.chroma_client.get_collection(name=collection_name)
            collection.delete(where={"doc_name": doc_name})
            logger.info(
                f"Deleted chunks for {doc_name} from Chroma collection: {collection_name}"
            )
        except Exception as e:
            logger.error(f"Error deleting chunks for {doc_name} from Chroma: {str(e)}")

    def delete_workspace_collection(self, workspace_id: int) -> None:
        """
        Deletes the workspace collection from Chroma DB when workspace is deleted.
        """
        collection_name = self._get_collection_name(workspace_id)
        try:
            self.chroma_client.delete_collection(name=collection_name)
            logger.info(f"Deleted Chroma collection: {collection_name}")
        except Exception:
            pass
