"""tsconfig.json reader (T114): baseUrl and compilerOptions.paths, parsed as JSONC.

Comments and trailing commas are removed outside strings. The `extends` chain is not followed (research R12).
"""

import json
import re


def strip_jsonc(text: str) -> str:
    out: list[str] = []
    i, n = 0, len(text)
    in_string = False
    while i < n:
        ch = text[i]
        if in_string:
            out.append(ch)
            if ch == "\\" and i + 1 < n:
                out.append(text[i + 1])
                i += 2
                continue
            if ch == '"':
                in_string = False
            i += 1
            continue
        if ch == '"':
            in_string = True
            out.append(ch)
            i += 1
        elif text.startswith("//", i):
            end = text.find("\n", i)
            i = n if end == -1 else end
        elif text.startswith("/*", i):
            end = text.find("*/", i + 2)
            i = n if end == -1 else end + 2
        else:
            out.append(ch)
            i += 1
    cleaned = "".join(out)
    return re.sub(r",(\s*[}\]])", r"\1", cleaned)


def read_path_config(text: str) -> tuple[str | None, dict[str, list[str]]]:
    """Return (baseUrl, paths). Invalid JSON yields no aliases rather than an error."""
    try:
        data = json.loads(strip_jsonc(text))
    except (json.JSONDecodeError, ValueError):
        return None, {}
    options = data.get("compilerOptions", {}) if isinstance(data, dict) else {}
    base = options.get("baseUrl")
    paths = options.get("paths", {})
    if not isinstance(paths, dict):
        paths = {}
    return base, {k: list(v) for k, v in paths.items() if isinstance(v, list)}
