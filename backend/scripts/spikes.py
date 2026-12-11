"""Development spikes S1, S3, S6 (research.md spike items). Local use only; not part of the app.

Loads ../.env into this process (no values are printed), then runs one check per spike and prints
PASS, FAIL, or SKIP with a short note. Paid model calls are kept to a handful of tiny requests.
"""

import json
import os
import time
from pathlib import Path

import httpx

ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


def load_env() -> None:
    if not ENV_FILE.exists():
        return
    for raw in ENV_FILE.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def report(spike: str, status: str, note: str) -> None:
    print(f"{spike} {status}: {note}")


def s6_voyage() -> None:
    key = os.environ.get("VOYAGE_API_KEY")
    if not key:
        return report("S6", "SKIP", "VOYAGE_API_KEY not in environment")
    try:
        import voyageai

        client = voyageai.Client(api_key=key)
        result = client.embed(["def add(a, b):\n    return a + b"], model="voyage-code-3")
        dim = len(result.embeddings[0])
        batch = client.embed(["x = 1"] * 64, model="voyage-code-3")
        report(
            "S6",
            "PASS" if dim == 1024 else "FAIL",
            f"dimension {dim}; batch of 64 ok={len(batch.embeddings) == 64}",
        )
    except Exception as exc:  # noqa: BLE001 - spike reports the error class only
        report("S6", "FAIL", f"{type(exc).__name__}")


def s3_gemma() -> None:
    key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if not key:
        return report("S3", "SKIP", "GEMINI_API_KEY not in environment")
    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=key)
        model = "gemma-4-26b-a4b-it"
        instruction = 'Reply only with JSON: {"answer": string, "citations": []}.'
        config = types.GenerateContentConfig(system_instruction=instruction)
        parsed = 0
        for _ in range(5):
            resp = None
            for attempt in range(3):  # 503 "high demand" is transient; retry before counting a failure
                try:
                    resp = client.models.generate_content(
                        model=model, contents="Say hello in the answer field.", config=config
                    )
                    break
                except Exception:  # noqa: BLE001
                    time.sleep(15 * (attempt + 1))
            if resp is None:
                continue
            try:
                json.loads((resp.text or "").strip().strip("`").removeprefix("json").strip())
                parsed += 1
            except ValueError:
                pass
        report(
            "S3",
            "PASS" if parsed == 5 else "FAIL",
            f"system instruction accepted; JSON parsed {parsed}/5",
        )
    except Exception as exc:  # noqa: BLE001
        report("S3", "FAIL", f"{type(exc).__name__} (system instruction may be unsupported)")


def s1_github() -> None:
    try:
        resp = httpx.get(
            "https://api.github.com/repos/octocat/does-not-exist-repomind-spike", timeout=20
        )
        limit = resp.headers.get("x-ratelimit-limit", "?")
        report(
            "S1", "PASS", f"missing repo status {resp.status_code}; unauthenticated limit {limit}/h"
        )
    except httpx.HTTPError as exc:
        report("S1", "FAIL", type(exc).__name__)


if __name__ == "__main__":
    load_env()
    s1_github()
    s3_gemma()
    s6_voyage()
