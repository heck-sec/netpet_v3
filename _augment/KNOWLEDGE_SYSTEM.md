# NetPet Knowledge System Architecture

## Overview
Multi-domain RAG system for AI-powered knowledge retrieval across esoteric, security, and technical domains.

## Command Distinction

| Command | Purpose | Storage | Use Case |
|---------|---------|---------|----------|
| `/ingest` | Process documents (PDF, URL) | documents table + ChromaDB chunks | Large documents, books, articles |
| `/learn` | Quick facts/memories | ChromaDB only | Tips, rules, quick knowledge |
| `/q` | Query all knowledge | Searches ChromaDB + context | Ask questions |

## Folder Structure on Potato

```
/opt/netpet/data/
├── knowledge/
│   ├── esoteric/     # Astrology, tarot, magick, kabbalah
│   ├── security/     # Network security, hardening
│   ├── pentest/      # Exploitation, tools
│   └── personal/     # User's personal documents
├── pdfs/             # Original PDF files
├── chroma/           # Vector database
└── ingest/           # Drop folder for quick ingestion
```

## Database Tables

### documents
Metadata for all ingested documents (PDFs, articles, etc.)
- Links to ChromaDB chunks via `document_chunks` table
- Categories: esoteric, astrology, kabbalah, jung, magick, security, pentest, etc.

### document_chunks  
Individual text chunks from documents stored in ChromaDB
- Links back to source document
- Tracks chapter/section for context

### natal_charts
Structured astrological data (see ASTRO_COMMAND_SPEC.md)

### gene_keys_profiles
Gene Keys/Human Design data (see ASTRO_COMMAND_SPEC.md)

## User's PDF Library
Location: `/Users/gravydesignco/netpet/pdfs/` (135 books)

### Already Registered (Personal):
1. `Andrew - Natal Chart Report.pdf` → documents.id = 1
2. `Andrew Richard - Gene Keys Profile.pdf` → documents.id = 2

### Categories in Library:
- **Jung/Psychology**: Red Book, Archetypes, Synchronicity, Answer to Job
- **Magick**: Golden Dawn, Crowley (Book of Thoth, Magick, Goetia), Regardie
- **Kabbalah**: Sepher Yetzirah, Gnostic Jung, Q.B.L.
- **Astrology**: Tetrabiblos, Sabian Symbols, Saturn by Liz Greene
- **Eastern**: Tao Te Ching, I Ching, Tibetan Book of the Dead, Yoga Sutras
- **Consciousness**: Remote Viewing, Astral Projection, Kundalini
- **Reference**: Egyptian Hieroglyphics, Dictionary of Angels, Alchemical Symbols

## AI Context Flow

```
User Query → /q "what does my saturn return mean?"
    ↓
1. Get user profile (phenomenaut, Capricorn)
2. Get natal chart data (Saturn position, house)
3. Search ChromaDB for "saturn return" in esoteric category
4. Build context with personal data + retrieved docs
5. Send to Anthropic with mystical system prompt
    ↓
Personalized response using natal chart + book knowledge
```

## ChromaDB Collections

Defined in `core/knowledge_manager.py`:
- `identifications` - Device fingerprints, OUI
- `security` - Network security
- `pentest` - Exploitation techniques
- `esoteric` - Astrology, tarot, alchemy
- `research` - Bug bounty, investigations
- `general` - Everything else

## Next Steps

1. **Parse Personal PDFs** (another agent - ASTRO_COMMAND_SPEC.md)
   - Extract natal chart data → natal_charts table
   - Extract Gene Keys → gene_keys_profiles table

2. **Bulk PDF Ingestion** (future)
   - Process 135 PDFs in batches
   - AI extracts title, author, summary
   - Chunk intelligently by chapter
   - Store in ChromaDB with document_id metadata

3. **Smart Retrieval**
   - Query routing by category
   - Document quality scoring
   - "Don't search forever" - limit to top 3-5 docs per query

## Sync Workflow (Manual for now)

```bash
# From Mac, copy PDFs to Potato:
scp ~/netpet/pdfs/*.pdf root@100.72.32.3:/opt/netpet/data/pdfs/

# Then in Telegram:
/ingest dir    # Process all PDFs in /data/pdfs/
```

## Future: CLI Tool
Eventually build `netpet sync` CLI for seamless Mac→Potato sync.

