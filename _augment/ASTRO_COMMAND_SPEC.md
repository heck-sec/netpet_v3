# /astro Command Specification

## Overview
Build a `/astro` command for NetPet that manages astrological data (natal charts) and Gene Keys profiles.
The database schema is already created in `db/migrations/019_esoteric_knowledge_system.sql`.

## Database Tables (ALREADY EXIST)
- `natal_charts` - Full natal chart with all planets, houses, aspects
- `gene_keys_profiles` - Gene Keys activation/venus/pearl sequences + Human Design
- `documents` - For storing parsed PDF metadata
- `document_chunks` - For RAG retrieval

## User's Personal Files
Located at `/Users/gravydesignco/netpet/pdfs/`:
- `Andrew - Natal Chart Report.pdf` - User's natal chart to parse
- `Andrew Richard - Gene Keys Profile.pdf` - User's Gene Keys to parse

## Command Structure

```
/astro                     → Show user's chart summary
/astro chart               → Full natal chart display
/astro transit             → Current transits to natal
/astro today               → Daily horoscope based on transits
/astro moon                → Current moon phase + natal moon
/astro genekeys            → Gene Keys profile summary
/astro genekeys <gate>     → Info about specific gate
/astro set <field> <value> → Manually set chart data
/astro import              → Parse PDF and populate tables
```

## Implementation Steps

### 1. PDF Parser
Create `core/astro_parser.py`:
- Extract text from natal chart PDF
- Use regex/AI to identify: birth date, time, location
- Parse planet positions (Sun in Capricorn at 2°15', etc.)
- Parse house cusps
- Parse aspects
- Store in `natal_charts` table

### 2. Gene Keys Parser
- Parse Gene Keys PDF for gates/lines
- Extract shadow/gift/siddhi for each gate
- Extract Human Design elements if present
- Store in `gene_keys_profiles` table

### 3. Transit Calculator
Use `flatlib` or `skyfield` Python libraries:
```python
# Example
from flatlib.datetime import Datetime
from flatlib.geopos import GeoPos
from flatlib.chart import Chart
```

### 4. Display Formatting
Use occult symbols from `symbols` table:
- ☉ Sun, ☽ Moon, ☿ Mercury, ♀ Venus, ♂ Mars
- ♃ Jupiter, ♄ Saturn, ⛢ Uranus, ♆ Neptune, ♇ Pluto
- ♈♉♊♋♌♍♎♏♐♑♒♓ Zodiac signs

## User Profile Link
- User is `phenomenaut` (user_profile_id = 2)
- Birth: December 23 (Capricorn)
- Natal chart should link to this profile

## AI Integration
The `/q` command should be able to:
- Access natal chart data for personalized readings
- Reference Gene Keys for life purpose questions
- Combine transit data with natal for daily guidance

## Testing
```
/astro import              # Parse PDFs first
/astro chart               # Verify data
/astro today               # Check transit calculation
/q what does my saturn return mean?  # AI should use natal data
```

## Dependencies to Install on Potato
```bash
pip install flatlib skyfield PyPDF2 pdfplumber
```

## File Locations
- Command: `scripts/astro_command.py`
- Parser: `core/astro_parser.py`
- Add to telegram_bot.py dispatch

## Notes
- User's actual birth data is in the PDF, need to extract carefully
- Gene Keys uses I Ching gates (1-64) - The Gene Keys book is also in the PDF folder
- House system preference: check PDF for which system was used

