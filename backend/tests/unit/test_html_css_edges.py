"""HTML and CSS dependency edges (impact for non-code files). Only local references inside the repo."""

from app.ingestion.imports.html_css import html_css_edges

FILES = {
    "index.html",
    "css/site.css",
    "js/app.js",
    "img/logo.png",
    "css/fonts/inter.css",
    "about/index.html",
    "root.css",
}


def test_html_script_link_img_and_source_references_resolve_relative_to_the_page() -> None:
    html = """
    <link rel="stylesheet" href="css/site.css">
    <script src="js/app.js"></script>
    <img src="img/logo.png" alt="logo">
    """
    assert html_css_edges("index.html", html, FILES) == {
        ("index.html", "css/site.css"),
        ("index.html", "js/app.js"),
        ("index.html", "img/logo.png"),
    }


def test_root_relative_references_resolve_from_the_repository_root() -> None:
    html = '<link href="/css/site.css">'
    assert html_css_edges("about/index.html", html, FILES) == {("about/index.html", "css/site.css")}


def test_parent_directory_references_resolve_within_the_repo() -> None:
    css = '@import "../site.css";'
    assert html_css_edges("css/fonts/inter.css", css, FILES) == {
        ("css/fonts/inter.css", "css/site.css")
    }


def test_css_import_and_url_references_are_followed() -> None:
    css = """
    @import url("fonts/inter.css");
    .hero { background: url('../img/logo.png'); }
    """
    assert html_css_edges("css/site.css", css, FILES) == {
        ("css/site.css", "css/fonts/inter.css"),
        ("css/site.css", "img/logo.png"),
    }


def test_external_data_and_fragment_references_are_ignored() -> None:
    html = """
    <script src="https://cdn.example.com/lib.js"></script>
    <link href="//fonts.example.com/x.css">
    <img src="data:image/png;base64,AAAA">
    <a href="#top"></a>
    """
    assert html_css_edges("index.html", html, FILES) == set()


def test_references_to_files_not_in_the_repo_produce_no_edge() -> None:
    html = '<script src="missing.js"></script><script src="../outside.js"></script>'
    assert html_css_edges("index.html", html, FILES) == set()


def test_query_strings_and_hashes_are_stripped_before_matching() -> None:
    html = '<script src="js/app.js?v=3#x"></script>'
    assert html_css_edges("index.html", html, FILES) == {("index.html", "js/app.js")}


def test_a_file_does_not_depend_on_itself() -> None:
    css = '.a { background: url("site.css"); }'
    assert html_css_edges("css/site.css", css, FILES) == set()
