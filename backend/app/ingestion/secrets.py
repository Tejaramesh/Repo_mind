"""Credential filename rule and secret scanning (T099, FR-011, FR-012, constitution IV).

Filenames are matched first, so a credential file is never opened. Content is scanned before chunking.
Only plugin names are returned, never the detected value.

The plugin set is precision-first. detect-secrets' entropy plugins (Base64/Hex High Entropy) flag
ordinary code words such as "greet" and "return", which would exclude nearly every file. Spike S4
measures false positives on benchmark repositories before this set is final.
"""

from __future__ import annotations

import fnmatch
from collections.abc import Iterable

from detect_secrets.core.scan import scan_line
from detect_secrets.settings import transient_settings

CREDENTIAL_PATTERNS = (".env*", "*.pem", "id_rsa*", "credentials.json", "*.key")

PRECISION_PLUGINS = [
    "ArtifactoryDetector",
    "AWSKeyDetector",
    "AzureStorageKeyDetector",
    "BasicAuthDetector",
    "CloudantDetector",
    "DiscordBotTokenDetector",
    "GitHubTokenDetector",
    "IbmCloudIamDetector",
    "IbmCosHmacDetector",
    "JwtTokenDetector",
    "KeywordDetector",
    "MailchimpDetector",
    "NpmDetector",
    "OpenAIDetector",
    "PrivateKeyDetector",
    "PypiTokenDetector",
    "SendGridDetector",
    "SlackDetector",
    "SoftlayerDetector",
    "StripeDetector",
    "TwilioKeyDetector",
]


def is_credential_name(basename: str) -> bool:
    """Case-insensitive match on the basename only (FR-011)."""
    name = basename.lower()
    return any(fnmatch.fnmatchcase(name, pattern) for pattern in CREDENTIAL_PATTERNS)


def scan_text(text: str) -> set[str]:
    """Return the plugin types that matched anywhere in text. Never returns secret values."""
    found: set[str] = set()
    with transient_settings({"plugins_used": [{"name": n} for n in PRECISION_PLUGINS]}):
        for line in text.splitlines():
            for hit in scan_line(line):
                found.add(hit.type)
    return found


def scan_texts(texts: Iterable[str]) -> list[bool]:
    return [bool(scan_text(t)) for t in texts]
