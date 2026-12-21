#!/usr/bin/env python3
"""Prüft, dass keine Secrets oder lokalen Datenbanken ins Repository gelangen.

Läuft in GitHub Actions (``.github/workflows/checks.yml``) und lokal::

    python scripts/check_repo_secrets.py

Ermittelt alle Dateien, die versioniert bzw. nicht durch ``.gitignore``
ausgeschlossen sind. Ist ``git`` verfügbar, kommen die Kandidaten aus
``git ls-files --cached --others --exclude-standard`` (erkennt auch bereits
versehentlich versionierte Secret-Dateien). Andernfalls werden dieselben
Ignorierregeln auf das Dateisystem angewandt.

Exit 0 = sauber, Exit 1 = Fund (Details ohne Ausgabe des eigentlichen Werts).
"""

from __future__ import annotations

import base64
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SKIP_DIRS = {".git", "__pycache__", ".venv", "venv", "node_modules", ".pytest_cache", ".mypy_cache"}

# In dieser Datei ist ein Legacy-"anon"-JWT öffentlich erlaubt (Supabase-Browser-Client).
# Ein service_role-JWT oder Secret Key bleibt dort verboten.
PUBLIC_BROWSER_CONFIG_FILES = {"assets/js/supabase-config.js"}

FORBIDDEN_PATHS = (
    (re.compile(r"(?:^|/)config/[^/]+\.local\.json$", re.IGNORECASE), "lokale Supabase-Konfiguration"),
    (re.compile(r"(?:^|/)\.env$", re.IGNORECASE), ".env-Datei"),
    (re.compile(r"(?:^|/)\.env\.[^/]+$", re.IGNORECASE), ".env-Datei"),
    (re.compile(r"(?:^|/)[^/]+\.(?:sqlite3?|db)(?:-(?:wal|shm))?$", re.IGNORECASE), "Datenbankdatei"),
    (re.compile(r"(?:^|/)[^/]+\.log$", re.IGNORECASE), "Logdatei"),
)

SECRET_PATTERNS = (
    ("Supabase Secret Key (sb_secret_…)", re.compile(r"sb_secret_(?!test_)[A-Za-z0-9_-]{16,}")),
    ("JWT/API-Schlüssel (eyJ…)", re.compile(r"eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}")),
    ("privater Schlüssel (PEM)", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----")),
)


def _is_example_env(rel: str) -> bool:
    return rel.lower() == ".env.example" or rel.lower().endswith("/.env.example")


def _is_locally_ignored(rel: str) -> bool:
    """Entspricht den Regeln aus ``.gitignore`` (nur für den Fallback ohne git)."""
    if rel.startswith("config/") and rel.endswith(".local.json"):
        return True
    name = rel.rsplit("/", 1)[-1].lower()
    if name == ".env" or (name.startswith(".env.") and name != ".env.example"):
        return True
    if name.endswith((".pyc", ".pyo")):
        return True
    if rel.startswith("data/") and (name.endswith(".db") or ".sqlite3" in name):
        return True
    if name.endswith(".log"):
        return True
    if rel.startswith("tests/screenshots/"):
        return True
    return False


def _walk_fallback() -> list[str]:
    files: list[str] = []
    for path in ROOT.rglob("*"):
        if not path.is_file():
            continue
        rel = path.relative_to(ROOT).as_posix()
        if any(part in SKIP_DIRS for part in rel.split("/")):
            continue
        if _is_locally_ignored(rel):
            continue
        files.append(rel)
    return sorted(files)


def _git_candidates() -> list[str] | None:
    git = shutil.which("git")
    if not git:
        return None
    proc = subprocess.run(
        [git, "-C", str(ROOT), "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        capture_output=True,
        timeout=60,
    )
    if proc.returncode != 0:
        return None
    entries = [entry for entry in proc.stdout.decode("utf-8", "replace").split("\0") if entry]
    return sorted(set(entries))


def _forbidden_reason(rel: str) -> str | None:
    if _is_example_env(rel):
        return None
    for pattern, label in FORBIDDEN_PATHS:
        if pattern.search(rel):
            return label
    return None


def _read_text_lines(path: Path) -> list[str] | None:
    try:
        data = path.read_bytes()
    except OSError:
        return None
    if len(data) > 4 * 1024 * 1024 or b"\0" in data[:4096]:
        return None
    return data.decode("utf-8", errors="replace").splitlines()


def _jwt_role(token: str) -> str | None:
    """Liest die role-Angabe aus einem JWT-Payload (ohne Signaturprüfung)."""
    parts = token.split(".")
    if len(parts) != 3:
        return None
    payload = parts[1] + "=" * (-len(parts[1]) % 4)
    try:
        data = json.loads(base64.urlsafe_b64decode(payload.encode("ascii")))
    except Exception:  # noqa: BLE001
        return None
    role = data.get("role") if isinstance(data, dict) else None
    return role if isinstance(role, str) else None


def _is_allowed_public_jwt(rel: str, token: str) -> bool:
    return rel in PUBLIC_BROWSER_CONFIG_FILES and token.startswith("eyJ") and _jwt_role(token) == "anon"


def main() -> int:
    git_files = _git_candidates()
    if git_files is not None:
        candidates, mode = git_files, "git ls-files (getrackt + nicht ignoriert)"
    else:
        candidates, mode = _walk_fallback(), "Dateisystem-Fallback (.gitignore-Regeln)"

    problems: list[str] = []
    scanned = 0

    for rel in candidates:
        path = ROOT / rel
        if not path.is_file():
            continue
        reason = _forbidden_reason(rel)
        if reason:
            problems.append(f"{rel}: {reason} darf nicht ins Repository")
            continue
        lines = _read_text_lines(path)
        if lines is None:
            continue
        scanned += 1
        for line_number, line in enumerate(lines, start=1):
            for label, pattern in SECRET_PATTERNS:
                flagged = next(
                    (
                        match
                        for match in pattern.finditer(line)
                        if not _is_allowed_public_jwt(rel, match.group(0))
                    ),
                    None,
                )
                if flagged is not None:
                    problems.append(f"{rel}:{line_number}: mögliches Secret gefunden – {label}")
                    break

    print(f"Geprüfte Dateien: {len(candidates)} (davon {scanned} Textdateien), Modus: {mode}")
    if problems:
        for problem in problems:
            print(f"FAIL  {problem}", file=sys.stderr)
        print(
            "\nHinweis: Werte werden nicht ausgegeben. Betroffene Dateien entfernen, "
            "aus dem Git-Index nehmen (git rm --cached …) und Schlüssel rotieren.",
            file=sys.stderr,
        )
        return 1
    print("PASS  Keine lokalen Secrets, Konfigurations- oder Datenbankdateien im Repository")
    print("PASS  Keine Supabase-Secrets/JWTs/privaten Schlüssel in Textdateien")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
