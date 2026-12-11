"""Java imports and file-name references for impact on every indexed file."""

from app.ingestion.imports.java_refs import basename_index, java_edges, reference_edges

FILES = {
    "src/main/java/com/api/models/request/LoginRequest.java",
    "src/main/java/com/api/utils/Helper.java",
    "src/test/java/com/api/test/LoginAPITest.java",
    "pom.xml",
    "config/application.yml",
    "docs/guide.md",
}


def test_import_resolves_to_the_indexed_java_file() -> None:
    src = "package com.api.test;\nimport com.api.models.request.LoginRequest;\n"
    assert java_edges("src/test/java/com/api/test/LoginAPITest.java", src, FILES) == {
        (
            "src/test/java/com/api/test/LoginAPITest.java",
            "src/main/java/com/api/models/request/LoginRequest.java",
        )
    }


def test_static_import_of_a_member_resolves_to_its_class() -> None:
    src = "import static com.api.utils.Helper.format;\n"
    assert java_edges("src/test/java/com/api/test/LoginAPITest.java", src, FILES) == {
        ("src/test/java/com/api/test/LoginAPITest.java", "src/main/java/com/api/utils/Helper.java")
    }


def test_wildcard_and_external_imports_produce_no_edge() -> None:
    src = "import com.api.utils.*;\nimport org.junit.Test;\n"
    assert java_edges("src/test/java/com/api/test/LoginAPITest.java", src, FILES) == set()


def test_a_java_file_does_not_depend_on_itself() -> None:
    src = "import com.api.utils.Helper;\n"
    assert java_edges("src/main/java/com/api/utils/Helper.java", src, FILES) == set()


def test_reference_to_pom_from_another_file_is_an_edge() -> None:
    names = basename_index(FILES)
    text = "Build with <file>pom.xml</file> and config/application.yml"
    assert reference_edges("docs/guide.md", text, names) == {
        ("docs/guide.md", "pom.xml"),
        ("docs/guide.md", "config/application.yml"),
    }


def test_short_names_and_self_references_are_ignored() -> None:
    names = basename_index({"a.h", "pom.xml"})
    assert reference_edges("pom.xml", "see pom.xml and a.h", names) == set()
