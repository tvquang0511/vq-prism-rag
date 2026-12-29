# vq-prism-rag

Automated daily knowledge-base ingestion pipeline: fetches Help Center articles via API, normalizes HTML into clean Markdown, detects deltas, and syncs updates to a Vector Store powering a customer-support AI assistant.

---

## 1. Setup

### Prerequisites
- Python 3.11+ or Docker
- API Key for Google Gemini + a target File Search Store ID (or leave empty to auto-create)

### Environment Variables
```bash
cp .env.sample .env
```

| Variable | Description | Default |
| :--- | :--- | :--- |
| `AI_PROVIDER` | AI platform (`gemini`) | `gemini` |
| `API_KEY` | Provider API key | *(required)* |
| `VECTOR_STORE_ID` | Target Gemini File Search Store ID | *(auto-created if empty)* |
| `ARTICLES_LIMIT` | Number of articles to fetch (`>= 30`) | `40` |
| `MAX_CHUNK_TOKENS` | Max tokens per chunk | `512` |
| `CHUNK_OVERLAP_TOKENS` | Overlap tokens between adjacent chunks | `128` |

---

## 2. How to Run Locally

### Python
```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python main.py
```

### Docker
```bash
docker build -t vq-prism-rag .
docker run --rm -e API_KEY=your_key -e VECTOR_STORE_ID=your_store_id vq-prism-rag
```

### Tests
```bash
pytest -v
```

---

## 3. Chunking & Delta Strategy

- **Chunking Strategy:** `max_tokens_per_chunk = 512`, `max_overlap_tokens = 128` (25% overlap) via Gemini File Search `WhiteSpaceConfig` to preserve complete troubleshooting steps and cross-chunk context. Every document embeds `Article URL:` in its header for accurate citations.
- **Delta Detection:** Cleaned Markdown files are hashed with SHA-256 and compared against remote File Search Store state (`<article_id>__<hash>__<slug>.md`), classifying each article as `added`, `updated` (delete old + upload new), or `skipped` without relying on local persistent disk.

---

## 4. Daily Job Deployment & Logs

- **Schedule:** Once daily (`0 0 * * *`) on `<Cloud Platform>`
- **Daily Job Logs:** *(Add public log URL after deployment)*

---

## 5. Assistant Sanity Check

Prompt: *"How do I add a YouTube video?"*

*(Add screenshot at `docs/assistant_screenshot.png` after assistant setup)*
