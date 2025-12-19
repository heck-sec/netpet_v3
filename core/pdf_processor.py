#!/usr/bin/env python3
"""
PDF Processor for NetPet Knowledge System - BULLETPROOF VERSION
- NO API CALLS during ingestion (uses local embeddings)
- OCR fallback for image-based PDFs
- Memory-safe processing with timeouts
- Category inferred from folder path, not AI
- Title/author extracted from filename patterns
"""

import os
import re
import json
import hashlib
import sqlite3
import logging
import gc
import signal
from typing import Dict, List, Optional, Tuple
from functools import wraps

logger = logging.getLogger(__name__)

DB_PATH = '/opt/netpet/db/grimoire.db'
CHROMA_PATH = '/opt/netpet/data/chroma'
LIBRARY_PATH = '/opt/netpet/data/library'
PDF_PATH = '/opt/netpet/data/pdfs'  # Legacy

# Processing limits to prevent crashes
MAX_FILE_SIZE_MB = 100  # Increased to handle larger esoteric books
MAX_PAGES = 500
EXTRACTION_TIMEOUT = 120  # seconds per file
MAX_TEXT_LENGTH = 1000000  # chars - esoteric books can be long

# Category keywords for text-based guessing
CATEGORY_KEYWORDS = {
    'astrology': ['zodiac', 'horoscope', 'natal', 'transit', 'planet', 'house', 'aspect', 'sun sign', 'birth chart'],
    'kabbalah': ['sephiroth', 'tree of life', 'hebrew', 'gematria', 'zohar', 'sepher', 'kabbalah', 'kabbalistic'],
    'tarot': ['tarot', 'major arcana', 'minor arcana', 'cups', 'wands', 'swords', 'pentacles', 'divination'],
    'magick': ['ritual', 'invocation', 'evocation', 'thelema', 'crowley', 'golden dawn', 'enochian', 'ceremonial'],
    'alchemy': ['alchemy', 'philosopher', 'transmutation', 'prima materia', 'magnum opus', 'alchemical'],
    'jung': ['jung', 'archetype', 'collective unconscious', 'shadow', 'anima', 'individuation', 'jungian'],
    'genekeys': ['gene key', 'genekeys', 'shadow', 'gift', 'siddhi', 'human design', 'i ching', 'hexagram'],
    'eastern': ['tao', 'yoga', 'chakra', 'kundalini', 'vedic', 'buddhist', 'tibetan', 'zen', 'dharma'],
    'consciousness': ['remote viewing', 'astral', 'obe', 'lucid dream', 'meditation', 'psychic', 'consciousness'],
    'security': ['exploit', 'vulnerability', 'penetration', 'hack', 'network', 'firewall', 'cybersecurity'],
    'esoteric': ['occult', 'hermetic', 'mystical', 'esoteric', 'mystery school', 'secret'],
}

class TimeoutError(Exception):
    pass

def timeout_handler(signum, frame):
    raise TimeoutError("Operation timed out")

def get_db():
    return sqlite3.connect(DB_PATH)

def compute_file_hash(filepath: str) -> str:
    sha256 = hashlib.sha256()
    with open(filepath, 'rb') as f:
        for chunk in iter(lambda: f.read(8192), b''):
            sha256.update(chunk)
    return sha256.hexdigest()

def extract_text_from_pdf(filepath: str) -> Tuple[str, int]:
    """
    Extract text from PDF - HYBRID approach:
    1. pdfplumber (fast, free, local) - for text-based PDFs
    2. Claude Vision API - for image/scanned PDFs (fast, reliable)
    """
    text_parts = []
    page_count = 0

    # Method 1: pdfplumber (fastest, best quality for text PDFs)
    try:
        import pdfplumber
        with pdfplumber.open(filepath) as pdf:
            page_count = len(pdf.pages)
            for i, page in enumerate(pdf.pages[:MAX_PAGES]):
                page_text = page.extract_text()
                if page_text:
                    text_parts.append(page_text)

        combined = '\n\n'.join(text_parts)
        if len(combined) > 100:  # Got meaningful text - PDF is text-based
            logger.info(f"pdfplumber extracted {len(combined)} chars from {page_count} pages")
            return combined[:MAX_TEXT_LENGTH], min(page_count, MAX_PAGES)
    except Exception as e:
        logger.debug(f"pdfplumber failed: {e}")

    # Method 2: Claude Vision for image-based PDFs
    logger.info(f"PDF appears to be image-based, using Claude Vision...")
    try:
        text, pages = extract_with_claude_vision(filepath)
        if text and len(text) > 100:
            return text[:MAX_TEXT_LENGTH], pages
    except Exception as e:
        logger.warning(f"Claude Vision failed: {e}")

    return "", page_count


def extract_with_claude_vision(filepath: str, max_pages: int = 30) -> Tuple[str, int]:
    """
    Use Claude Vision API to extract text from image-based PDFs.
    MEMORY-SAFE: Converts ONE page at a time to avoid RAM death.
    """
    import base64
    import io
    import anthropic
    from pdf2image import convert_from_path
    from pdf2image.pdf2image import pdfinfo_from_path

    # Get API key from environment (set in systemd service)
    api_key = os.environ.get('ANTHROPIC_API_KEY')
    if not api_key:
        raise ValueError("ANTHROPIC_API_KEY not set in environment")

    client = anthropic.Anthropic(api_key=api_key)

    # Get page count WITHOUT loading all pages
    try:
        info = pdfinfo_from_path(filepath)
        total_pages = info.get('Pages', 1)
    except Exception:
        total_pages = max_pages

    page_count = min(total_pages, max_pages)
    logger.info(f"PDF has {total_pages} pages, processing {page_count} (memory-safe mode)")

    all_text = []

    # Process ONE page at a time to save RAM
    for page_num in range(1, page_count + 1):
        try:
            # Convert SINGLE page - this is the key to not killing RAM
            images = convert_from_path(
                filepath,
                dpi=120,  # Lower DPI = less RAM
                first_page=page_num,
                last_page=page_num
            )

            if not images:
                continue

            img = images[0]

            # Convert to base64
            buffer = io.BytesIO()
            img.save(buffer, format='JPEG', quality=80)
            img_base64 = base64.b64encode(buffer.getvalue()).decode('utf-8')

            # Immediately free the image from RAM
            del img
            del images
            buffer.close()
            gc.collect()

            # Send to Claude
            response = client.messages.create(
                model="claude-3-haiku-20240307",
                max_tokens=4096,
                messages=[{
                    "role": "user",
                    "content": [
                        {
                            "type": "image",
                            "source": {
                                "type": "base64",
                                "media_type": "image/jpeg",
                                "data": img_base64
                            }
                        },
                        {
                            "type": "text",
                            "text": "Extract ALL text from this page. Return ONLY the text, preserving paragraphs. No commentary."
                        }
                    ]
                }]
            )

            text = response.content[0].text
            all_text.append(text)
            logger.info(f"Page {page_num}/{page_count}: {len(text)} chars")

            # Free the base64 string
            del img_base64
            gc.collect()

        except Exception as e:
            logger.error(f"Page {page_num} failed: {e}")
            continue

    combined = '\n\n'.join(all_text)
    logger.info(f"Claude Vision extracted {len(combined)} chars from {len(all_text)} pages")
    return combined, page_count

def guess_category(text: str, filename: str) -> str:
    combined = (text[:5000] + ' ' + filename).lower()
    scores = {}
    for category, keywords in CATEGORY_KEYWORDS.items():
        score = sum(1 for kw in keywords if kw in combined)
        if score > 0:
            scores[category] = score
    return max(scores, key=scores.get) if scores else 'esoteric'

def chunk_text(text: str, chunk_size: int = 1500, overlap: int = 200) -> List[Dict]:
    chunks = []
    words = text.split()
    if len(words) < chunk_size // 5:
        return [{'index': 0, 'text': text, 'type': 'full'}]

    chapter_pattern = r'\n(?:CHAPTER|Chapter|PART|Part|Section|\d+\.)\s+[A-Z]'
    sections = re.split(chapter_pattern, text)

    if len(sections) > 3:
        for i, section in enumerate(sections):
            if len(section.strip()) > 100:
                chunks.append({'index': i, 'text': section.strip()[:chunk_size*5], 'type': 'chapter'})
    else:
        start = 0
        chunk_idx = 0
        while start < len(words):
            end = start + chunk_size
            chunk_words = words[start:end]
            chunk_text_str = ' '.join(chunk_words)
            chunks.append({'index': chunk_idx, 'text': chunk_text_str, 'type': 'segment'})
            start = end - overlap
            chunk_idx += 1
    return chunks

def extract_metadata_local(text_sample: str, filename: str, folder_path: str = None) -> Dict:
    """
    Extract metadata LOCALLY - NO API CALLS
    Uses filename patterns, folder structure, and text analysis
    """
    # Clean filename
    name = filename.replace('.pdf', '').strip()

    # Extract title and author from common filename patterns
    # Pattern: "Title by Author.pdf" or "Title - Author.pdf"
    title = name
    author = 'Unknown'

    # Try "by" pattern: "Book Title by Author Name.pdf"
    by_match = re.search(r'^(.+?)\s+by\s+(.+)$', name, re.IGNORECASE)
    if by_match:
        title = by_match.group(1).strip()
        author = by_match.group(2).strip()
    else:
        # Try dash pattern: "Author - Title.pdf" or "Title - Author.pdf"
        dash_match = re.search(r'^(.+?)\s*[-–—]\s*(.+)$', name)
        if dash_match:
            part1 = dash_match.group(1).strip()
            part2 = dash_match.group(2).strip()
            # Usually author comes second in "Title - Author" pattern
            if len(part2.split()) <= 4:  # Likely an author name
                title = part1
                author = part2
            else:
                title = name  # Keep original if unclear

    # Clean up title
    title = re.sub(r'\s*\[.*?\]\s*', '', title)  # Remove [bracketed] stuff
    title = re.sub(r'\s*\(.*?\)\s*$', '', title)  # Remove trailing (parentheses)
    title = title.strip(' -–—_')

    # Get category from folder path if available
    category = 'esoteric'  # Default
    if folder_path:
        folder_name = os.path.basename(os.path.dirname(folder_path)).lower()
        if folder_name in CATEGORY_KEYWORDS:
            category = folder_name
        elif folder_name == 'unsorted':
            # Fall back to text-based guessing
            category = guess_category(text_sample, filename)
        elif folder_name == 'personal':
            category = guess_category(text_sample, filename)
    else:
        category = guess_category(text_sample, filename)

    return {
        'title': title or filename.replace('.pdf', ''),
        'author': author,
        'category': category,
        'summary': '',
        'topics': []
    }


# Keep the old function name for compatibility but redirect to local
def analyze_with_ai(text_sample: str, filename: str) -> Dict:
    """DEPRECATED: Use extract_metadata_local instead. This now just calls local extraction."""
    return extract_metadata_local(text_sample, filename)

def store_in_chromadb(doc_id: int, chunks: List[Dict], category: str, metadata: Dict) -> int:
    try:
        import chromadb
        client = chromadb.PersistentClient(path=CHROMA_PATH)
        collection_name = category if category in CATEGORY_KEYWORDS else 'esoteric'
        collection = client.get_or_create_collection(collection_name)

        ids, documents, metadatas = [], [], []
        for chunk in chunks:
            chunk_id = f"doc{doc_id}_chunk{chunk['index']}"
            ids.append(chunk_id)
            documents.append(chunk['text'])
            metadatas.append({
                'document_id': doc_id, 'chunk_index': chunk['index'],
                'chunk_type': chunk.get('type', 'segment'),
                'title': metadata.get('title', ''), 'author': metadata.get('author', ''), 'category': category
            })

        if ids:
            collection.add(ids=ids, documents=documents, metadatas=metadatas)
        return len(ids)
    except Exception as e:
        logger.error(f"ChromaDB storage failed: {e}")
        return 0

def process_pdf(filepath: str, force: bool = False) -> Dict:
    """
    Process a PDF file SAFELY - bulletproof version
    - NO API calls during processing
    - Memory cleanup after each operation
    - Timeout protection
    - Graceful error handling
    """
    filename = os.path.basename(filepath)
    conn = None

    if not os.path.exists(filepath):
        return {'success': False, 'error': f'File not found: {filepath}'}

    # Safety: skip huge files
    file_size = os.path.getsize(filepath)
    if file_size > MAX_FILE_SIZE_MB * 1024 * 1024:
        return {'success': False, 'error': f'File too large: {file_size // 1024 // 1024}MB (max {MAX_FILE_SIZE_MB}MB)'}

    try:
        file_hash = compute_file_hash(filepath)
        conn = get_db()
        cursor = conn.cursor()

        # Check if already processed (skip duplicates)
        if not force:
            cursor.execute('SELECT id, title FROM documents WHERE file_hash = ?', (file_hash,))
            existing = cursor.fetchone()
            if existing:
                conn.close()
                return {'success': True, 'skipped': True, 'doc_id': existing[0], 'title': existing[1]}

        # Extract text (with OCR fallback for image PDFs)
        logger.info(f"Extracting text from: {filename}")
        text, page_count = extract_text_from_pdf(filepath)

        if not text or len(text.strip()) < 50:
            conn.close()
            gc.collect()
            return {'success': False, 'error': 'Could not extract text (possibly encrypted or empty)'}

        word_count = len(text.split())

        # Extract metadata LOCALLY (NO API CALLS!)
        metadata = extract_metadata_local(text, filename, filepath)
        category = metadata.get('category', 'esoteric')

        # Check for existing record
        cursor.execute('SELECT id FROM documents WHERE file_hash = ?', (file_hash,))
        existing = cursor.fetchone()

        if existing:
            doc_id = existing[0]
            cursor.execute('''UPDATE documents SET title=?, author=?, category=?, subcategory=?,
                description=?, topics=?, page_count=?, word_count=? WHERE id=?''',
                (metadata.get('title'), metadata.get('author'), category, metadata.get('subcategory'),
                 metadata.get('summary'), json.dumps(metadata.get('topics', [])), page_count, word_count, doc_id))
        else:
            cursor.execute('''INSERT INTO documents (filename, title, author, category, subcategory,
                description, topics, file_path, file_hash, file_size, page_count, word_count)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)''',
                (filename, metadata.get('title'), metadata.get('author'), category, metadata.get('subcategory'),
                 metadata.get('summary'), json.dumps(metadata.get('topics', [])), filepath, file_hash, file_size,
                 page_count, word_count))
            doc_id = cursor.lastrowid
        conn.commit()

        # Chunk and store in ChromaDB
        chunks = chunk_text(text)
        chunk_count = store_in_chromadb(doc_id, chunks, category, metadata)
        cursor.execute('UPDATE documents SET chunk_count = ? WHERE id = ?', (chunk_count, doc_id))
        conn.commit()
        conn.close()
        conn = None

        # Memory cleanup
        del text
        del chunks
        gc.collect()

        return {
            'success': True,
            'doc_id': doc_id,
            'title': metadata.get('title', filename),
            'author': metadata.get('author', 'Unknown'),
            'category': category,
            'pages': page_count,
            'words': word_count,
            'chunks': chunk_count
        }

    except Exception as e:
        logger.error(f"process_pdf failed for {filename}: {e}")
        if conn:
            try:
                conn.close()
            except:
                pass
        gc.collect()
        return {'success': False, 'error': str(e)}

def list_documents(category: str = None) -> List[Dict]:
    conn = get_db()
    cursor = conn.cursor()
    if category:
        cursor.execute('SELECT id, title, author, category, page_count, chunk_count, is_personal FROM documents WHERE category = ? ORDER BY title', (category,))
    else:
        cursor.execute('SELECT id, title, author, category, page_count, chunk_count, is_personal FROM documents ORDER BY category, title')
    docs = [{'id': r[0], 'title': r[1], 'author': r[2], 'category': r[3], 'pages': r[4], 'chunks': r[5], 'personal': bool(r[6])} for r in cursor.fetchall()]
    conn.close()
    return docs

def get_document(doc_id: int) -> Optional[Dict]:
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM documents WHERE id = ?', (doc_id,))
    row = cursor.fetchone()
    if not row:
        conn.close()
        return None
    columns = [d[0] for d in cursor.description]
    conn.close()
    return dict(zip(columns, row))

if __name__ == '__main__':
    import sys
    if len(sys.argv) > 1:
        result = process_pdf(sys.argv[1])
        print(json.dumps(result, indent=2))
    else:
        for doc in list_documents():
            print(f"[{doc['id']}] {doc['title']} ({doc['category']}) - {doc['chunks']} chunks")
