#!/usr/bin/env python3
"""Bloquea secretos, PII y datos de runtime antes de un commit.

Uso:
    python3 .githooks/check_staged.py --staged   # hook pre-commit
    python3 .githooks/check_staged.py --all      # auditoría del repo

Es la primera línea de defensa (sin dependencias). En CI se añadirá gitleaks.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Archivos/carpetas que nunca deben versionarse.
FORBIDDEN_NAMES = {
    ".env",
    "fb_cookies_backup.json",
    "publish_state.json",
    "estado_lote.json",
    "seed_clientes.py",
    "seed_extra.py",
    "seed_yaen_extra.py",
}
FORBIDDEN_PREFIXES = (
    "uploads/",
    "logs/",
    "backups/",
    "flat-export/",
    "automation/jobs/",
    "automation/diagnostico/",
    "automation/chrome_profile",
)
FORBIDDEN_SUFFIXES = (
    ".sql", ".sql.gz", ".dump", ".tgz", ".tar.gz", ".zip", ".bak", ".orig",
)

# Patrones de contenido de alta señal.
PATTERNS = [
    ("GitHub token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b")),
    ("AWS access key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("Private key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("Slack token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}")),
    (
        "DB URL con contraseña",
        re.compile(
            r"postgres(?:ql)?(?:\+\w+)?://[^:\s/]+:(?!cambia_esta_clave|change_me|password|pass|example|xxx|\$\{)[^@\s]+@"
        ),
    ),
    ("Teléfono cubano", re.compile(r"(?<!\d)\+?53\d{8,10}(?!\d)")),
    ("Ruta home personal", re.compile(r"/home/(?!user/|<)[A-Za-z0-9._-]+/")),
    (
        "Asignación de secreto",
        re.compile(
            r"(?i)\b(password|passwd|secret|api[_-]?key|access[_-]?token|client[_-]?secret)\b"
            r"\s*[:=]\s*[\"']?([A-Za-z0-9_\-/+=]{12,})[\"']?"
        ),
    ),
]

ALLOWED_SUBSTRINGS = (
    "cambia_esta_clave",
    "change_me",
    "example",
    "placeholder",
    "${",
    "<",
    "+5350000000",
    "5350000000",
    "+53XXXXXXXX",
    "test-key",
    "ci_test",
    "pendingLogin",
    "super-secret-123",
    "cambia_app_clave",
    "ci_app",
)


def git(*args: str) -> bytes:
    return subprocess.check_output(["git", "-C", str(ROOT), *args])


def staged_files() -> list[str]:
    raw = git("diff", "--cached", "--name-only", "-z", "--diff-filter=ACMR")
    return [p for p in raw.decode("utf-8", "replace").split("\0") if p]


def tracked_files() -> list[str]:
    raw = git("ls-files", "-z")
    return [p for p in raw.decode("utf-8", "replace").split("\0") if p]


def staged_content(path: str) -> bytes:
    return git("show", f":{path}")


def path_reason(path: str) -> str | None:
    normalized = path.replace("\\", "/")
    name = Path(normalized).name

    if name == ".env.example":
        return None
    if normalized == "docker/postgres-init.sql":
        return None  # inicialización versionada, sin datos
    if name == ".env" or name.startswith(".env.") or name.endswith(".env"):
        return "archivo de entorno/secreto"
    if name in FORBIDDEN_NAMES:
        return "dato sensible o semilla con PII"
    if normalized.startswith(FORBIDDEN_PREFIXES):
        return "carpeta de datos de runtime"
    if name.endswith(FORBIDDEN_SUFFIXES):
        return "backup/volcado"
    if name.startswith("marketing_") and name.endswith(".json"):
        return "exportación de datos"
    if name.startswith("cta_plural_backup_"):
        return "backup de datos"
    return None


def scan_content(path: str, data: bytes) -> list[str]:
    if b"\0" in data:
        return []
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return []

    findings: list[str] = []
    for lineno, line in enumerate(text.splitlines(), start=1):
        for rule, regex in PATTERNS:
            for match in regex.finditer(line):
                snippet = line.strip()[:180]
                if any(allowed in snippet for allowed in ALLOWED_SUBSTRINGS):
                    continue
                findings.append(f"{path}:{lineno}: [{rule}] {snippet}")
    return findings


def main() -> int:
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--staged", action="store_true", help="revisar staged (hook)")
    group.add_argument("--all", action="store_true", help="revisar todo el repo")
    args = parser.parse_args()

    files = staged_files() if args.staged or not args.all else tracked_files()
    findings: list[str] = []

    for path in files:
        reason = path_reason(path)
        if reason:
            findings.append(f"{path}: [ruta bloqueada] {reason}")
            continue
        data = staged_content(path) if args.staged else (ROOT / path).read_bytes()
        findings.extend(scan_content(path, data))

    if findings:
        print("\n❌ Commit bloqueado: posibles secretos, PII o datos de runtime.\n")
        for finding in findings:
            print(f"  - {finding}")
        print(
            "\nSi es un falso positivo, ajusta .githooks/check_staged.py "
            "con una allowlist justificada."
        )
        return 1

    print(f"✅ Sin secretos/PII detectados ({len(files)} archivos).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
