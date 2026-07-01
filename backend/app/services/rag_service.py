import logging
from typing import List, Dict, Any, Generator
import google.generativeai as genai
from rank_bm25 import BM25Okapi
from app.config import settings
from app.services.embedding_service import EmbeddingService

logger = logging.getLogger("readnum.rag")


class RAGService:
    def __init__(self, embedding_service: EmbeddingService):
        self.embedding_service = embedding_service
        self.chroma_client = embedding_service.chroma_client
        # Use gemini-1.5-flash as the primary fast, citation-aware model
        self.llm_model = genai.GenerativeModel("gemini-1.5-flash")

    def retrieve_sparse_chunks(
        self, workspace_id: int, query: str, top_k: int = 5
    ) -> List[Dict[str, Any]]:
        """
        Builds an in-memory BM25 index over all documents in the workspace
        and retrieves the top keyword-matching chunks.
        """
        collection_name = self.embedding_service._get_collection_name(workspace_id)
        try:
            collection = self.chroma_client.get_collection(name=collection_name)
            all_chunks = collection.get(include=["documents", "metadatas"])
        except Exception:
            # Collection or documents do not exist yet
            return []

        if not all_chunks or not all_chunks["documents"]:
            return []

        documents = all_chunks["documents"]
        metadatas = all_chunks["metadatas"]

        # Tokenize corpus for BM25
        tokenized_corpus = [doc.lower().split() for doc in documents]
        bm25 = BM25Okapi(tokenized_corpus)

        # Score query against corpus
        tokenized_query = query.lower().split()
        scores = bm25.get_scores(tokenized_query)

        # Pair documents with their metadata and scores
        results = []
        for i in range(len(documents)):
            results.append(
                {
                    "text": documents[i],
                    "metadata": metadatas[i],
                    "score": float(scores[i]),
                }
            )

        # Sort by BM25 score descending
        results = sorted(results, key=lambda x: x["score"], reverse=True)
        return results[:top_k]

    def reciprocal_rank_fusion(
        self,
        dense_results: List[Dict[str, Any]],
        sparse_results: List[Dict[str, Any]],
        k: int = 60,
        top_n: int = 5,
    ) -> List[Dict[str, Any]]:
        """
        Merges dense (semantic) and sparse (keyword) search results
        using the Reciprocal Rank Fusion (RRF) algorithm.
        """
        rrf_scores = {}

        def get_chunk_key(item: Dict[str, Any]) -> str:
            meta = item["metadata"]
            # Deduplicate key using doc_name, page, and a prefix of the text
            return f"{meta.get('doc_name')}_p{meta.get('page')}_{item['text'][:50]}"

        # Apply RRF formula: RRF(d) = sum(1.0 / (k + rank))
        for rank, item in enumerate(dense_results):
            key = get_chunk_key(item)
            if key not in rrf_scores:
                rrf_scores[key] = {"item": item, "score": 0.0}
            rrf_scores[key]["score"] += 1.0 / (k + (rank + 1))

        for rank, item in enumerate(sparse_results):
            key = get_chunk_key(item)
            if key not in rrf_scores:
                rrf_scores[key] = {"item": item, "score": 0.0}
            rrf_scores[key]["score"] += 1.0 / (k + (rank + 1))

        # Sort by fused score descending
        sorted_rrf = sorted(rrf_scores.values(), key=lambda x: x["score"], reverse=True)
        return [x["item"] for x in sorted_rrf[:top_n]]

    def retrieve_hybrid_context(
        self, workspace_id: int, query: str, top_n: int = 5
    ) -> List[Dict[str, Any]]:
        """
        Performs Hybrid Search (Dense + BM25) and merges the results via RRF.
        """
        # Retrieve twice the target top_n from each algorithm to allow fusion diversity
        dense_results = self.embedding_service.search_similar_chunks(
            workspace_id, query, top_k=top_n * 2
        )
        sparse_results = self.retrieve_sparse_chunks(
            workspace_id, query, top_k=top_n * 2
        )

        if not dense_results and not sparse_results:
            return []

        fused_results = self.reciprocal_rank_fusion(
            dense_results, sparse_results, top_n=top_n
        )
        return fused_results

    def generate_chat_response_stream(
        self,
        workspace_id: int,
        query: str,
        chat_history: List[
            Dict[str, str]
        ],  # [{"role": "user"/"assistant", "content": "..."}]
        top_n: int = 5,
    ) -> Generator[str, None, None]:
        """
        Generates streaming chat responses grounding them in retrieved workspace context
        and maintaining conversational history.
        Streams back custom SSE events representing citations first, and then text tokens.
        """
        # 1. Retrieve hybrid context
        context_chunks = self.retrieve_hybrid_context(workspace_id, query, top_n=top_n)

        # 2. Extract citations to send immediately
        citations = []
        context_str = ""
        for idx, chunk in enumerate(context_chunks):
            meta = chunk["metadata"]
            citations.append(
                {
                    "id": idx + 1,
                    "doc_name": meta.get("doc_name"),
                    "page": meta.get("page"),
                    "snippet": chunk["text"][:120] + "...",
                }
            )
            context_str += f"\n[Document {idx + 1}] Source: {meta.get('doc_name')}, Page: {meta.get('page')}\nContent: {chunk['text']}\n"

        # Send citations first as a custom SSE JSON event
        import json

        yield f"event: citations\ndata: {json.dumps(citations)}\n\n"

        # 3. Assemble prompt with history & grounding context
        system_instruction = (
            "You are a helpful, expert knowledge assistant for the ReadNum AI Workspace. "
            "Your objective is to answer the user's question using only the provided context passages below. "
            "If the context does not contain the answer, say: 'I cannot find the answer in the uploaded workspace documents.' "
            "Do not make up facts or use outside knowledge.\n\n"
            "CRITICAL CITATION RULES:\n"
            "- You must refer to document sources using citation brackets, e.g. [Document 1] or [Document 2].\n"
            "- Cite the source document at the end of the sentence or clause containing the cited fact.\n"
            "- Example: 'The revenue grew by 15% in Q3 [Document 1].'\n"
            "- Only refer to documents by their bracket number corresponding to the provided context list.\n"
        )

        # Build conversation format
        messages = [
            {
                "role": "user",
                "parts": [
                    f"System Instructions:\n{system_instruction}\n\nGrounding Context:\n{context_str}\n\nUser Question: {query}"
                ],
            }
        ]

        # Append sliding window of history (last 4 messages)
        # Convert user/assistant roles to Gemini SDK's model/user structure
        history_parts = []
        for msg in chat_history[-4:]:
            role = "model" if msg["role"] == "assistant" else "user"
            history_parts.append({"role": role, "parts": [msg["content"]]})

        # Combine instructions + context + history
        # We put context in the final user message to ensure high model attention (recency bias)
        full_conversation = history_parts + messages

        try:
            # Call streaming API
            response = self.llm_model.generate_content(full_conversation, stream=True)

            for chunk in response:
                if chunk.text:
                    # Stream tokens in SSE standard format
                    yield f"event: token\ndata: {json.dumps(chunk.text)}\n\n"

            yield "event: done\ndata: {}\n\n"

        except Exception as e:
            logger.error(f"Error generating streaming chat response: {str(e)}")
            yield f"event: error\ndata: {json.dumps({'error': str(e)})}\n\n"
