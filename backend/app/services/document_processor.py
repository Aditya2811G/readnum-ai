import os
import re
from typing import List, Dict, Any
from pypdf import PdfReader
import docx

class RecursiveCharacterTextSplitter:
    """
    A lightweight, native Python implementation of a recursive character text splitter.
    Splits text on a list of separators recursively to keep semantically related content together.
    """
    def __init__(
        self,
        chunk_size: int = 1000,
        chunk_overlap: int = 200,
        separators: List[str] = ["\n\n", "\n", " ", ""]
    ):
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.separators = separators

    def split_text(self, text: str) -> List[str]:
        return self._split_text(text, self.separators)

    def _split_text(self, text: str, separators: List[str]) -> List[str]:
        # Split using the first separator
        if not separators:
            return [text]
            
        separator = separators[0]
        next_separators = separators[1:]
        
        # Split text on the current separator
        if separator == "":
            # Character-level split
            splits = list(text)
        else:
            splits = text.split(separator)
            
        # Combine splits into chunks
        chunks = []
        current_chunk = []
        current_len = 0
        
        for split in splits:
            split_len = len(split)
            
            # If a single split is larger than chunk_size, recursively split it with next separators
            if split_len > self.chunk_size:
                if current_chunk:
                    chunks.append(separator.join(current_chunk))
                    current_chunk = []
                    current_len = 0
                    
                recursed = self._split_text(split, next_separators)
                chunks.extend(recursed)
                continue
                
            # If adding this split exceeds chunk_size
            if current_len + split_len + (len(separator) if current_chunk else 0) > self.chunk_size:
                # Save the current chunk
                if current_chunk:
                    chunks.append(separator.join(current_chunk))
                
                # Setup overlap for the next chunk
                # Slide window back to include overlapping elements
                overlap_chunk = []
                overlap_len = 0
                for item in reversed(current_chunk):
                    item_len = len(item)
                    if overlap_len + item_len + (len(separator) if overlap_chunk else 0) <= self.chunk_overlap:
                        overlap_chunk.insert(0, item)
                        overlap_len += item_len + len(separator)
                    else:
                        break
                        
                current_chunk = overlap_chunk
                current_len = overlap_len
                
            current_chunk.append(split)
            current_len += split_len + (len(separator) if len(current_chunk) > 1 else 0)
            
        if current_chunk:
            chunks.append(separator.join(current_chunk))
            
        return chunks

def extract_text_from_pdf(file_path: str) -> List[Dict[str, Any]]:
    """
    Extracts text page-by-page from a PDF file.
    """
    pages_data = []
    try:
        reader = PdfReader(file_path)
        for page_idx, page in enumerate(reader.pages):
            text = page.extract_text() or ""
            # Clean text whitespaces
            text = re.sub(r'\s+', ' ', text).strip()
            if text:
                pages_data.append({
                    "page_number": page_idx + 1,
                    "text": text
                })
    except Exception as e:
        raise ValueError(f"Error reading PDF file: {str(e)}")
    return pages_data

def extract_text_from_docx(file_path: str) -> str:
    """
    Extracts plain text from a DOCX file.
    """
    try:
        doc = docx.Document(file_path)
        paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
        return "\n\n".join(paragraphs)
    except Exception as e:
        raise ValueError(f"Error reading DOCX file: {str(e)}")

def extract_text_from_txt(file_path: str) -> str:
    """
    Extracts text from a plain TXT file.
    """
    try:
        with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
            return f.read()
    except Exception as e:
        raise ValueError(f"Error reading TXT file: {str(e)}")

def process_document(file_path: str, filename: str) -> List[Dict[str, Any]]:
    """
    Processes an uploaded document, extracts text, chunks it recursively,
    and returns a list of chunk dictionaries with metadata.
    """
    ext = os.path.splitext(filename)[1].lower()
    splitter = RecursiveCharacterTextSplitter(chunk_size=1000, chunk_overlap=200)
    chunks_output = []
    
    if ext == ".pdf":
        # Chunk page-by-page to keep page references exact
        pages = extract_text_from_pdf(file_path)
        for page in pages:
            page_text = page["text"]
            page_num = page["page_number"]
            page_chunks = splitter.split_text(page_text)
            for chunk in page_chunks:
                if chunk.strip():
                    chunks_output.append({
                        "text": chunk.strip(),
                        "page": page_num,
                        "doc_name": filename
                    })
    elif ext == ".docx":
        full_text = extract_text_from_docx(file_path)
        chunks = splitter.split_text(full_text)
        for chunk in chunks:
            if chunk.strip():
                chunks_output.append({
                    "text": chunk.strip(),
                    "page": 1, # DOCX doesn't have reliable page markings in raw text
                    "doc_name": filename
                })
    elif ext in [".txt", ".md"]:
        full_text = extract_text_from_txt(file_path)
        chunks = splitter.split_text(full_text)
        for chunk in chunks:
            if chunk.strip():
                chunks_output.append({
                    "text": chunk.strip(),
                    "page": 1,
                    "doc_name": filename
                })
    else:
        raise ValueError(f"Unsupported file format: {ext}")
        
    return chunks_output
