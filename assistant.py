"""OptiBot Assistant CLI & Local Web Playground backed by Gemini File Search Store."""

import argparse
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
import sys
from typing import Any, Dict, List

from google import genai
from google.genai import types

from src.config import load_settings
from src.uploader import GeminiFileSearchUploader

SYSTEM_PROMPT = """You are OptiBot, the customer-support bot for OptiSigns.com.
• Tone: helpful, factual, concise.
• Only answer using the uploaded docs.
• Max 5 bullet points; else link to the doc.
• Cite up to 3 "Article URL:" lines per reply."""

DEFAULT_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")


class OptiBotClient:
    """Thin wrapper querying Gemini with the API-populated File Search Store."""

    def __init__(self, model: str = DEFAULT_MODEL) -> None:
        settings = load_settings()
        if not settings.api_key:
            raise RuntimeError("Missing API_KEY in environment / .env.")

        uploader = GeminiFileSearchUploader(
            api_key=settings.api_key,
            store_name=settings.vector_store_id,
        )
        self.store_name = uploader.store_name
        self.model = model
        self.client = genai.Client(api_key=settings.api_key)

    def ask(self, question: str) -> Dict[str, Any]:
        """Query the File Search Store and return answer text + grounded sources."""
        response = self.client.models.generate_content(
            model=self.model,
            contents=question,
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_PROMPT,
                tools=[
                    types.Tool(
                        file_search=types.FileSearch(
                            file_search_store_names=[self.store_name]
                        )
                    )
                ],
            ),
        )

        sources: List[str] = []
        candidates = getattr(response, "candidates", None) or []
        if candidates:
            gm = getattr(candidates[0], "grounding_metadata", None)
            chunks = getattr(gm, "grounding_chunks", None) or []
            for chunk in chunks:
                ctx = getattr(chunk, "retrieved_context", None)
                title = getattr(ctx, "title", None) if ctx else None
                if title and title not in sources:
                    sources.append(title)

        return {
            "question": question,
            "answer": (response.text or "").strip(),
            "sources": sources,
            "model": self.model,
            "store_name": self.store_name,
        }


HTML_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>OptiBot Mini-Clone — Gemini File Search Playground</title>
  <style>
    :root {
      --bg: #f6f8fa;
      --card: #ffffff;
      --border: #d8dee4;
      --text: #1f2328;
      --muted: #656d76;
      --accent: #1a73e8;
      --accent-soft: #e8f0fe;
      --bot-bg: #f0f7ff;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      background: var(--bg);
      color: var(--text);
      display: flex;
      justify-content: center;
      padding: 24px 16px;
    }
    .app {
      width: 100%;
      max-width: 860px;
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 0;
      box-shadow: none;
      overflow: hidden;
    }
    header {
      padding: 18px 24px;
      border-bottom: 1px solid var(--border);
      display: flex;
      justify-content: space-between;
      align-items: center;
      flex-wrap: wrap;
      gap: 10px;
    }
    header h1 {
      margin: 0;
      font-size: 18px;
      display: flex;
      align-items: center;
      gap: 8px;
    }
    .badge {
      font-size: 12px;
      background: var(--accent-soft);
      color: var(--accent);
      padding: 4px 10px;
      border-radius: 0;
      font-weight: 600;
    }
    .meta {
      padding: 12px 24px;
      background: #fafbfc;
      border-bottom: 1px solid var(--border);
      font-size: 12.5px;
      color: var(--muted);
      display: flex;
      flex-wrap: wrap;
      gap: 16px;
    }
    .meta code {
      color: var(--text);
      background: #eaeef2;
      padding: 2px 6px;
      border-radius: 0;
    }
    .prompt-box {
      padding: 12px 24px;
      background: #fffdf5;
      border-bottom: 1px solid var(--border);
      font-size: 12.5px;
      color: #574c25;
      white-space: pre-wrap;
    }
    .chat {
      padding: 20px 24px;
      min-height: 280px;
      max-height: 460px;
      overflow-y: auto;
      display: flex;
      flex-direction: column;
      gap: 16px;
    }
    .msg {
      padding: 14px 16px;
      border-radius: 0;
      line-height: 1.55;
      font-size: 14.5px;
      max-width: 92%;
    }
    .msg.user {
      align-self: flex-end;
      background: var(--accent);
      color: #fff;
    }
    .msg.bot {
      align-self: flex-start;
      background: var(--bot-bg);
      border: 1px solid #cce0ff;
    }
    .msg.bot ul { margin: 8px 0; padding-left: 20px; }
    .msg.bot li { margin-bottom: 6px; }
    .msg.bot a { color: var(--accent); word-break: break-all; }
    .sources {
      margin-top: 10px;
      padding-top: 8px;
      border-top: 1px dashed #b6d4fe;
      font-size: 12px;
      color: var(--muted);
    }
    form {
      display: flex;
      gap: 10px;
      padding: 16px 24px;
      border-top: 1px solid var(--border);
      background: #fff;
    }
    input[type="text"] {
      flex: 1;
      padding: 11px 14px;
      border: 1px solid var(--border);
      border-radius: 0;
      font-size: 14px;
    }
    button {
      padding: 11px 18px;
      background: var(--accent);
      color: #fff;
      border: none;
      border-radius: 0;
      font-weight: 600;
      cursor: pointer;
    }
    button:disabled { opacity: 0.6; cursor: not-allowed; }
  </style>
</head>
<body>
  <div class="app">
    <header>
      <h1>OptiBot Mini-Clone <span class="badge">Gemini File Search RAG</span></h1>
      <span class="badge" id="model-badge">__MODEL__</span>
    </header>
    <div class="meta">
      <div>Vector Store: <code>__STORE_NAME__</code></div>
      <div>Upload Mode: <code>Programmatic API</code></div>
    </div>
    <div class="prompt-box"><strong>System Prompt (verbatim):</strong>
__SYSTEM_PROMPT__</div>
    <div class="chat" id="chat"></div>
    <form id="form">
      <input id="question" type="text" value="How do I add a YouTube video?" placeholder="Ask OptiBot..." required />
      <button id="send-btn" type="submit">Ask OptiBot</button>
    </form>
  </div>
  <script>
    const chat = document.getElementById("chat");
    const form = document.getElementById("form");
    const input = document.getElementById("question");
    const btn = document.getElementById("send-btn");

    function formatMarkdown(text) {
      let html = text
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/\\*\\*(.+?)\\*\\*/g, "<strong>$1</strong>")
        .replace(/\\[([^\\]]+)\\]\\((https?:\\/\\/[^\\s)]+)\\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>')
        .replace(/(^|[^"'>])(https?:\\/\\/[^\\s)<]+)/g, '$1<a href="$2" target="_blank" rel="noopener">$2</a>');
      const lines = html.split("\\n");
      let out = [];
      let inList = false;
      for (const line of lines) {
        if (/^\\s*[-*•]\\s+/.test(line)) {
          if (!inList) { out.push("<ul>"); inList = true; }
          out.push("<li>" + line.replace(/^\\s*[-*•]\\s+/, "") + "</li>");
        } else {
          if (inList) { out.push("</ul>"); inList = false; }
          if (line.trim()) out.push("<p style='margin:6px 0'>" + line + "</p>");
        }
      }
      if (inList) out.push("</ul>");
      return out.join("");
    }

    function addMessage(role, html) {
      const div = document.createElement("div");
      div.className = "msg " + role;
      div.innerHTML = html;
      chat.appendChild(div);
      chat.scrollTop = chat.scrollHeight;
      return div;
    }

    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      const q = input.value.trim();
      if (!q) return;
      addMessage("user", q);
      input.value = "";
      btn.disabled = true;
      const loading = addMessage("bot", "Searching File Search Store...");
      try {
        const res = await fetch("/ask", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ question: q }),
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.error || "Request failed");
        let html = formatMarkdown(data.answer);
        if (data.sources && data.sources.length) {
          html += "<div class='sources'><strong>Retrieved Store Documents:</strong> " + data.sources.join(", ") + "</div>";
        }
        loading.innerHTML = html;
      } catch (err) {
        loading.innerHTML = "<strong>Error:</strong> " + err.message;
      } finally {
        btn.disabled = false;
      }
    });
  </script>
</body>
</html>
"""


def run_web_server(bot: OptiBotClient, host: str, port: int) -> None:
    """Serve a lightweight local Playground UI wired to the File Search Store."""
    display_store = (
        f"{bot.store_name.rsplit('-', 1)[0]}-****"
        if "-" in bot.store_name
        else bot.store_name
    )
    page_bytes = (
        HTML_PAGE.replace("__MODEL__", bot.model)
        .replace("__STORE_NAME__", display_store)
        .replace("__SYSTEM_PROMPT__", SYSTEM_PROMPT)
        .encode("utf-8")
    )

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            if self.path != "/":
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(page_bytes)

        def do_POST(self) -> None:  # noqa: N802
            if self.path != "/ask":
                self.send_error(404)
                return
            length = int(self.headers.get("Content-Length", "0"))
            body = self.rfile.read(length)
            try:
                payload = json.loads(body.decode("utf-8"))
                question = str(payload.get("question", "")).strip()
                if not question:
                    raise ValueError("Question cannot be empty.")
                result = bot.ask(question)
                resp = json.dumps(result).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.end_headers()
                self.wfile.write(resp)
            except Exception as exc:
                err = json.dumps({"error": str(exc)}).encode("utf-8")
                self.send_response(500)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.end_headers()
                self.wfile.write(err)

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

    server = HTTPServer((host, port), Handler)
    print(f"OptiBot Playground running at http://{host}:{port}")
    print(f"Connected File Search Store: {bot.store_name} (model={bot.model})")
    print("Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        server.server_close()


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Query OptiBot via Gemini File Search Store.")
    parser.add_argument("question", nargs="*", help="Question to ask in CLI mode.")
    parser.add_argument("--web", action="store_true", help="Launch local web Playground UI.")
    parser.add_argument("--host", default="127.0.0.1", help="Host for --web mode.")
    parser.add_argument("--port", type=int, default=8000, help="Port for --web mode.")
    parser.add_argument("--model", default=DEFAULT_MODEL, help="Gemini model name.")
    args = parser.parse_args(argv)

    bot = OptiBotClient(model=args.model)

    if args.web:
        run_web_server(bot, args.host, args.port)
        return 0

    question = " ".join(args.question).strip() or "How do I add a YouTube video?"
    result = bot.ask(question)
    print(f"Store: {result['store_name']} | Model: {result['model']}\n")
    print(f"Q: {result['question']}\n")
    print(result["answer"])
    if result["sources"]:
        print("\nRetrieved Store Documents:", ", ".join(result["sources"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
