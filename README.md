# CV & Job Description Extraction API

Modular **FastAPI** backend serving as the ingestion and extraction foundation of the CV–JD Graduation Project. It provides two core capabilities through clean, typed REST endpoints:

1. **Job Description Extraction (LinkedIn & Hiring Platforms):** Normalizes and scrapes public job postings from LinkedIn (including `search-results/?currentJobId=...` and `/jobs/view/...` URLs), Greenhouse, Lever, Ashby, Workable, Indeed, Wuzzuf, and generic company career portals (via Schema.org `JobPosting` JSON-LD and semantic DOM selectors), or parses copied job text / HTML into a validated JSON contract.
2. **Document Text & CV Extraction with Automatic OCR Fallback:** Extracts native text from **PDF (`.pdf`)** and **Word (`.docx`, `.doc`)** documents in reading order, automatically detecting non-native / scanned / image-embedded pages and running ONNX-based OCR (`rapidocr-onnxruntime` + `pypdfium2`) out of the box—with **zero external Poppler or Tesseract OS installation required**.

---

## Project Architecture

```text
CV-JD-Graduation-project/
├── app/
│   ├── main.py                  # FastAPI app factory, pooled HTTPX lifespan, body limits
│   ├── config.py                # Typed Pydantic Settings (.env / environment variables)
│   ├── dependencies.py          # Annotated Depends() factories & concurrency limits
│   ├── exceptions.py            # Domain exceptions & structured JSON error handlers
│   ├── api/
│   │   └── v1/
│   │       ├── health.py        # GET  /api/v1/health
│   │       ├── documents.py     # POST /api/v1/documents/extract-text
│   │       ├── cv.py            # POST /api/v1/cv/extract
│   │       ├── jd.py            # POST /api/v1/jd/extract & /api/v1/jd/extract-file
│   │       └── pipeline.py      # POST /api/v1/extractions/cv-jd
│   ├── schemas/                 # Pydantic v2 request/response & JSON contract models
│   │   ├── common.py
│   │   ├── document.py
│   │   ├── cv.py
│   │   └── jd.py
│   └── services/                # Modular, low-complexity business logic
│       ├── ocr.py               # RapidOCR (default) + optional Tesseract backend
│       ├── document_parser.py   # PDF & DOCX/DOC native parser + per-page/image OCR fallback
│       ├── job_scraper.py       # Async HTTPX job scraper, URL normalizer & SSRF guard
│       ├── taxonomy.py          # Skill/section taxonomy & optional O*NET CSV loader
│       ├── cv_extractor.py      # Structured CV extractor (CV_json_contract.json)
│       └── jd_extractor.py      # Structured JD extractor (JD_json_contract.json)
├── samples/
│   └── linkedin_python_engineer_jd.txt
├── schemas/
│   ├── CV_json_contract.json
│   └── JD_json_contract.json
├── notebooks/
│   └── Onet_DP.ipynb
├── tests/
│   ├── conftest.py
│   ├── test_document_parser.py
│   ├── test_job_scraper.py
│   ├── test_extractors.py
│   └── test_api.py
├── pyproject.toml               # uv, FastAPI CLI entrypoint, Ruff & Pytest config
└── requirements.txt             # Minimal direct runtime dependencies
```

---

## Quickstart

### 1. Install Dependencies

Using **[uv](https://docs.astral.sh/uv/)** (recommended):

```bash
uv sync --dev
```

Or using standard `pip`:

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Run the FastAPI Server

Development mode (with auto-reload):

```bash
uv run fastapi dev
```

Production mode:

```bash
uv run fastapi run
```

Once running, open:
- **Interactive Web Workbench (HTML/CSS/JS):** http://127.0.0.1:8000/
- **Swagger UI:** http://127.0.0.1:8000/docs
- **ReDoc:** http://127.0.0.1:8000/redoc

---

## API Endpoints

### 1. Health & OCR Readiness — `GET /api/v1/health`

Returns API version, supported document formats, and active OCR engine (`rapidocr`).

### 2. Extract Text from PDF / Word (Native + OCR Fallback) — `POST /api/v1/documents/extract-text`

Extracts text from `.pdf`, `.docx`, or `.doc`.
- **Native PDFs / DOCX:** Extracted directly at high speed (`is_native_text: true`, `ocr_applied: false`).
- **Scanned PDFs / Image-based DOCX:** Automatically rasterized per non-native page/image and processed through OCR (`is_native_text: false`, `ocr_applied: true`, `ocr_engine: "rapidocr"`).
- Optional query parameter `?force_ocr=true` forces OCR across all pages.

```bash
curl -X POST "http://127.0.0.1:8000/api/v1/documents/extract-text" \
  -F "file=@candidate_resume.pdf"
```

### 3. Extract Job Description (LinkedIn or Any Hiring Platform) — `POST /api/v1/jd/extract`

Accepts a JSON body containing `url`, `text`, and/or `html`:
- Normalizes LinkedIn search URLs (e.g., `https://www.linkedin.com/jobs/search-results/?currentJobId=4492927711&...` → `https://www.linkedin.com/jobs/view/4492927711`), Greenhouse URLs, Lever, Ashby, Workable, Indeed, Wuzzuf, and generic job pages.
- Parses Schema.org `JobPosting` JSON-LD, platform-specific DOM blocks, or OpenGraph metadata.
- If a platform enforces an authentication wall or rate-limit (HTTP `401`/`403`/`429`/`999`) and fallback `text` is also supplied, seamlessly extracts from `text` while preserving URL metadata (`platform`, `external_job_id`, `canonical_url`).

```bash
curl -X POST "http://127.0.0.1:8000/api/v1/jd/extract" \
  -H "Content-Type: application/json" \
  -d '{
    "url": "https://www.linkedin.com/jobs/search-results/?currentJobId=4492927711&keywords=Python%20Developer",
    "text": "About the job\nAbout the Role:\nExciting Python Application Engineer opportunity..."
  }'
```

You can also upload a PDF/Word job description file directly via `POST /api/v1/jd/extract-file`.

### 4. Structured CV Extraction — `POST /api/v1/cv/extract`

Uploads a candidate CV (`.pdf`, `.docx`, `.doc`), runs native or OCR text extraction, and returns both `raw_text` and `structured_cv` conforming strictly to `schemas/CV_json_contract.json`.

```bash
curl -X POST "http://127.0.0.1:8000/api/v1/cv/extract" \
  -F "file=@candidate_resume.pdf"
```

### 5. Combined CV + JD Pipeline — `POST /api/v1/extractions/cv-jd`

Multipart endpoint accepting `cv_file` alongside `jd_url` and/or `jd_text` to extract both contract-validated payloads in a single call.

---

## Configuration (`.env`)

All settings in `app/config.py` have sensible defaults and can be overridden via environment variables or `.env`:

| Variable | Default | Description |
| :--- | :--- | :--- |
| `MAX_UPLOAD_SIZE_BYTES` | `20971520` (20 MiB) | Maximum allowed uploaded document size |
| `MIN_NATIVE_CHARS_PER_PAGE` | `25` | Threshold below which image-bearing pages trigger OCR |
| `PDF_OCR_RENDER_SCALE` | `2.5` | Rasterization scale (~180 DPI) for non-native PDF pages |
| `OCR_BACKEND` | `auto` | `auto`, `rapidocr`, or `tesseract` |
| `TESSERACT_CMD` | `None` | Optional path to `tesseract` binary if using `tesseract` backend |
| `HTTP_TIMEOUT_SECONDS` | `15.0` | Timeout for outbound job-platform HTTP requests |

---

## Testing & Code Quality

Run the test suite (unit, contract conformance, real OCR on scanned PDFs & Word docs, job scraper, and FastAPI endpoints):

```bash
uv run pytest -v
```

Run Ruff linting (including FastAPI `FAST` rules and McCabe complexity checks):

```bash
uv run ruff check .
```
