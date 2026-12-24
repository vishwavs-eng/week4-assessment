"""Secrets hygiene check (Day 5 Task 3).

Scans project files for hardcoded secrets: API keys, private keys,
tokens, password assignments and credentials embedded in URLs. Also
checks that a real .env file is not present and that .gitignore excludes
.env while keeping .env.example trackable.

The only passwords allowed are the clearly-marked LOCAL DEMO values used
by docker-compose / the read-only DB user. Those are reported as
warnings, not failures, and only in the files that document them.
Override them via environment variables (POSTGRES_PASSWORD,
DATABASE_URL) anywhere outside a local demo.

Run:
    python scripts/check_secrets.py
Exit code is non-zero when a real secret is found.
"""

import re
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]

SKIP_DIRS = {
    ".git", ".venv", ".venv312", "venv", "__pycache__", ".pytest_cache",
    "data", "node_modules",
}
SKIP_SUFFIXES = {".pdf", ".png", ".jpg", ".jpeg", ".gif", ".zip", ".pyc", ".db"}

# Local-demo-only values (documented in README). Never use in production.
DEMO_VALUES = {"assistant_readonly_password", "orders_admin_password"}
DEMO_FILES = {
    "app/config.py",
    "app/tools/orders.py",
    "docker-compose.yml",
    "db/03_readonly_user.sql",
    ".env.example",
    "README.md",
    "scripts/check_secrets.py",
    "reports/test_report.md",
}
PLACEHOLDERS = {
    "", "change-me", "changeme", "your-api-key", "example", "placeholder",
    "password", "secret", "xxx", "...", "test-key", "test", "dummy",
    "fake-key", "not-a-real-key",
}

PATTERNS = [
    ("OpenAI-style API key", re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9_-]{20,}\b")),
    ("AWS access key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("GitHub token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}\b")),
    ("Private key", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
    (
        "Hardcoded password/secret assignment",
        re.compile(
            r"(?i)[\w-]*(?:password|passwd|secret|api[_-]?key)\b\s*[:=]\s*"
            r"['\"]([^'\"]{8,})['\"]"
        ),
    ),
    (
        "Credentials in URL",
        re.compile(r"://[^/\s:'\"]+:([^/\s@'\"]+)@"),
    ),
    (
        "SQL password literal",
        re.compile(r"(?i)PASSWORD\s+'([^']+)'"),
    ),
    (
        "Compose/env password value",
        # Uppercase env names only, so Python assignments like
        # database_url=... in code are not false positives.
        re.compile(r"(?m)^\s*(?:POSTGRES_PASSWORD|DATABASE_URL)\s*[:=]\s*(\S+)"),
    ),
]


def _is_demo(value: str, relative: str) -> bool:
    return value in DEMO_VALUES and relative in DEMO_FILES


def scan(root: Path) -> tuple[list[str], list[str]]:
    """Return (findings, warnings) for the project tree at root."""
    findings: list[str] = []
    warnings: list[str] = []

    gitignore = root / ".gitignore"
    if not gitignore.exists():
        findings.append(".gitignore is missing")
    else:
        lines = {
            line.strip()
            for line in gitignore.read_text(encoding="utf-8").splitlines()
        }
        if ".env" not in lines:
            findings.append(".gitignore does not exclude .env")
        if "!.env.example" not in lines:
            warnings.append(".gitignore does not keep .env.example trackable")

    for path in sorted(root.rglob("*")):
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        if not path.is_file() or path.suffix.lower() in SKIP_SUFFIXES:
            continue
        relative = path.relative_to(root).as_posix()
        if relative == "scripts/check_secrets.py":
            continue  # this file contains the detection patterns themselves
        if path.name == ".env":
            findings.append(f"{relative}: real .env file must not be committed")
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        # Known local-demo values anywhere (even split across string
        # concatenation) are warnings in documented files, findings
        # anywhere else.
        for demo in DEMO_VALUES:
            if demo in text:
                line = text[: text.index(demo)].count("\n") + 1
                if relative in DEMO_FILES:
                    warnings.append(
                        f"{relative}:{line}: local demo value present — "
                        "override via env vars outside local demo"
                    )
                else:
                    findings.append(
                        f"{relative}:{line}: demo password used outside "
                        "documented demo files"
                    )
        for label, pattern in PATTERNS:
            for match in pattern.finditer(text):
                value = match.group(1) if match.groups() else match.group(0)
                # Env-var references and placeholders are fine, unless the
                # fallback default is a known local-demo value (warning).
                if value.startswith("${"):
                    demo = [d for d in DEMO_VALUES if d in value]
                    if demo and relative in DEMO_FILES:
                        line = text[: match.start()].count("\n") + 1
                        warnings.append(
                            f"{relative}:{line}: local demo default in "
                            "env-var fallback — override via env vars "
                            "outside local demo"
                        )
                    continue
                if (
                    value.lower() in PLACEHOLDERS
                    or value.startswith("$")
                    or "os.getenv" in match.group(0)
                ):
                    continue
                # DATABASE_URL demo check: only the password part matters.
                url_password = re.search(r"://[^:]+:([^@]+)@", value)
                if url_password:
                    value = url_password.group(1)
                if value.lower() in PLACEHOLDERS or value.startswith("${"):
                    continue
                line = text[: match.start()].count("\n") + 1
                if _is_demo(value, relative):
                    warnings.append(
                        f"{relative}:{line}: local demo value "
                        f"({label.lower()}) — override via env vars "
                        "outside local demo"
                    )
                else:
                    findings.append(
                        f"{relative}:{line}: possible {label.lower()} hardcoded"
                    )
    # De-duplicate while keeping order; one warning per file is enough.
    findings = list(dict.fromkeys(findings))
    seen_files: set[str] = set()
    unique_warnings: list[str] = []
    for warning in warnings:
        file_part = warning.split(":", 1)[0]
        if file_part not in seen_files:
            seen_files.add(file_part)
            unique_warnings.append(warning)
    return findings, unique_warnings


def main() -> int:
    findings, warnings = scan(PROJECT_ROOT)
    for warning in warnings:
        print(f"WARNING: {warning}")
    if findings:
        for finding in findings:
            print(f"FAIL: {finding}")
        print(f"\nSecrets check FAILED ({len(findings)} finding(s)).")
        return 1
    print(
        "Secrets check PASSED: no hardcoded secrets found"
        + (
            f" ({len(warnings)} local-demo warning(s) above)."
            if warnings
            else "."
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
