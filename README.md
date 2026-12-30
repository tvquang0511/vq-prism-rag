# vq-prism-rag

Automated daily knowledge-base ingestion pipeline: fetches Help Center articles via Zendesk API, normalizes HTML into clean Markdown, detects deltas statelessly, and syncs updates to a **Google Gemini File Search Store** powering a customer-support AI assistant.

## 1. Setup

1. Clone the repository and create your environment file from `.env.sample`:
   ```bash
   cp .env.sample .env
   ```
2. Set your Gemini `API_KEY` (and optional `VECTOR_STORE_ID`; auto-created if omitted) in `.env`.
3. Install dependencies (Python 3.11+):
   ```bash
   python -m venv .venv
   # Windows: .venv\Scripts\activate  |  macOS/Linux: source .venv/bin/activate
   pip install -r requirements.txt
   ```

| Variable | Description | Default |
| :--- | :--- | :--- |
| `API_KEY` | Google Gemini API key | *(required)* |
| `VECTOR_STORE_ID` | Target Gemini File Search Store ID | *(auto-created)* |
| `ARTICLES_LIMIT` | Number of Help Center articles to fetch (`>= 30`) | `40` |
| `EXTRA_SEARCH_QUERIES` | Extra Zendesk search keywords (comma-separated) | `youtube` |
| `MAX_CHUNK_TOKENS` / `CHUNK_OVERLAP_TOKENS` | Gemini `white_space_config` chunking parameters | `512` / `128` |

## 2. How to Run Locally

```bash
# Full pipeline: scrape -> clean Markdown -> atomic delta sync to Gemini File Search Store
python main.py

# Scrape & normalize Markdown only (writes <slug>.md locally, no API upload)
python main.py --scrape-only --output-dir data/articles

# Run unit test suite (cleaner, delta, atomic uploader)
pytest -v

# Query OptiBot via CLI or launch the local Web Playground UI (http://127.0.0.1:8000)
python assistant.py "How do I add a YouTube video?"
python assistant.py --web
```

### Run via Docker
```bash
docker build -t vq-prism-rag .
docker run --rm -e API_KEY="your_gemini_api_key" -e VECTOR_STORE_ID="your_store_id" vq-prism-rag main.py
```
The container runs once, logs `added`, `updated`, `skipped`, and total files/chunks embedded, then exits with code `0`.

## 3. Normalization, Chunking & Delta Strategy

- **HTML Normalization & Chunking:** Strips nav/ads/anchor TOCs/trailing `Related Articles`, resolves relative links to absolute URLs, preserves fenced code languages, converts 1-column callout tables to blockquotes, and chunks via Gemini `WhiteSpaceConfig` (`max_tokens_per_chunk = 512`, `max_overlap_tokens = 128`, 25% overlap). Long articles receive section-level `Article URL:` anchors at upload time so every retrieved chunk retains its canonical citation URL.
- **Stateless Atomic Delta Sync:** Cleaned Markdown files are hashed with SHA-256 and tracked remotely via `<article_id>__<hash>__<slug>.md` (no local database required). Updates upload the new version **before** deleting the outdated document, with exponential backoff retries and automatic duplicate pruning.

## 4. Daily Job Deployment & Logs

- **Schedule:** Runs daily at `00:00 UTC` via Docker container in `.github/workflows/daily-sync.yml`
- **Daily Job Logs & Artifact:** [GitHub Actions Run #1 (Success)](https://github.com/tvquang0511/vq-prism-rag/actions/runs/52682362813) · [All Daily Sync Runs](https://github.com/tvquang0511/vq-prism-rag/actions/workflows/daily-sync.yml)

## 5. Assistant Sanity Check

Prompt tested against the API-populated Gemini File Search Store with verbatim system prompt (`python assistant.py --web`): **"How do I add a YouTube video?"**

![Assistant Screenshot](./docs/assistant_screenshot.png)
