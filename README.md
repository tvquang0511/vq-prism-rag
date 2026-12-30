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
docker run --rm -e API_KEY=your_key -e VECTOR_STORE_ID=your_store_id vq-prism-rag main.py
```

### Tests & Local Assistant Playground
```bash
pytest -v
python assistant.py --web   # Local Playground UI wired directly to Gemini File Search Store
```

---

## 3. Chunking & Delta Strategy

- **Normalization & Chunking:** Strips nav/ads/anchor TOCs/trailing `Related Articles`, resolves relative links, preserves fenced code languages, and chunks via Gemini `WhiteSpaceConfig` (`max_tokens_per_chunk = 512`, `max_overlap_tokens = 128`, 25% overlap). Long articles receive section-level `Article URL:` anchors at upload time so every retrieved chunk retains its canonical citation URL.
- **Stateless Atomic Delta Sync:** Cleaned Markdown files are hashed with SHA-256 and compared against remote File Search Store state (`<article_id>__<hash>__<slug>.md`). Updates upload the new version **before** deleting the old document to prevent data loss, with exponential backoff retries and automatic duplicate pruning.

---

## 4. Daily Job Deployment & Logs

- **Schedule:** Once daily (`0 0 * * *`) via Docker container in `.github/workflows/daily-sync.yml`
- **Daily Job Logs & Artifact:** [GitHub Actions Run #1 (Success)](https://github.com/tvquang0511/vq-prism-rag/actions/runs/52682362813) · [All Daily Sync Runs](https://github.com/tvquang0511/vq-prism-rag/actions/workflows/daily-sync.yml)

---

## 5. Assistant Sanity Check

Prompt: *"How do I add a YouTube video?"* (queried directly against the API-populated Gemini File Search Store via `assistant.py` using the verbatim system prompt).

![Assistant Screenshot](./docs/assistant_screenshot.png)
