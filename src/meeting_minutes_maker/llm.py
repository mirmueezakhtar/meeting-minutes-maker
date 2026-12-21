"""Optional: ask a local model (Ollama, LM Studio, llama.cpp) for a better summary.

Off by default. Only the summary is replaced; decisions and action items stay
rule-based so they can be checked against the transcript.
"""

from __future__ import annotations

import json
import urllib.request


def llm_summary(transcript: str, url: str, model: str, timeout: float = 120) -> list[str]:
    prompt = ("Summarize this meeting in 3 to 5 short bullet points. Only use facts from the transcript. "
              "Reply with one bullet per line starting with '- '.\n\n" + transcript[:24000])
    body = json.dumps({"model": model, "temperature": 0.2,
                       "messages": [{"role": "user", "content": prompt}]}).encode()
    req = urllib.request.Request(url.rstrip("/") + "/chat/completions", data=body,
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        text = json.loads(r.read())["choices"][0]["message"]["content"]
    return [l.lstrip("-* ").strip() for l in text.splitlines() if l.strip().startswith(("-", "*"))]
