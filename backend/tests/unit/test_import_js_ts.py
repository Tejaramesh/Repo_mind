"""JavaScript and TypeScript import resolution (T110, FR-019, research R12)."""

from app.ingestion.imports.js_ts import js_ts_edges

FILES = {
    "web/util.ts",
    "web/main.ts",
    "web/lib/index.ts",
    "web/lib/util.ts",
    "web/a.js",
    "web/b.js",
    "src/config.ts",
}
PATHS = {"@lib/*": ["web/lib/*"]}


def test_relative_import_probes_ts_extension() -> None:
    edges = js_ts_edges("web/main.ts", "import { x } from './util';\n", FILES, {}, True)
    assert ("web/main.ts", "web/util.ts", "static") in edges


def test_relative_import_probes_index_file() -> None:
    edges = js_ts_edges("web/main.ts", "import x from './lib';\n", FILES, {}, True)
    assert ("web/main.ts", "web/lib/index.ts", "static") in edges


def test_export_from_is_an_edge() -> None:
    edges = js_ts_edges("web/main.ts", "export { x } from './util';\n", FILES, {}, True)
    assert ("web/main.ts", "web/util.ts", "static") in edges


def test_literal_dynamic_import_and_require_are_dynamic() -> None:
    src = "const a = await import('./a');\nconst b = require('./b');\n"
    edges = js_ts_edges("web/main.ts", src, FILES, {}, True)
    assert ("web/main.ts", "web/a.js", "dynamic") in edges
    assert ("web/main.ts", "web/b.js", "dynamic") in edges


def test_tsconfig_alias_gives_alias_kind() -> None:
    edges = js_ts_edges("web/main.ts", "import x from '@lib/util';\n", FILES, PATHS, True)
    assert ("web/main.ts", "web/lib/util.ts", "alias") in edges


def test_non_literal_dynamic_import_produces_no_edge() -> None:
    src = "const name = './a';\nconst m = await import(name);\n"
    edges = js_ts_edges("web/main.ts", src, FILES, {}, True)
    assert all(kind != "dynamic" for _, _, kind in edges)


def test_tsconfig_jsonc_comments_and_trailing_commas_are_tolerated() -> None:
    from app.ingestion.imports.tsconfig import read_path_config

    text = '{\n  // comment\n  "compilerOptions": {\n    "baseUrl": ".", /* block */\n    "paths": {"@lib/*": ["web/lib/*"],},\n  },\n}\n'
    base, paths = read_path_config(text)
    assert base == "."
    assert paths == {"@lib/*": ["web/lib/*"]}
