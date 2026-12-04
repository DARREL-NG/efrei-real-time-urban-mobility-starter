"""Adaptateurs de stockage (PostgreSQL, Cassandra)."""
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
DATABASE_DIR = ROOT_DIR / "database"


def read_ddl(relative_path: str) -> str:
    return (DATABASE_DIR / relative_path).read_text(encoding="utf-8")


def split_statements(script: str) -> list[str]:
    """Découpe un script SQL/CQL en instructions (ignore commentaires et lignes vides)."""
    lines = [line for line in script.splitlines() if not line.strip().startswith("--")]
    return [stmt.strip() for stmt in "\n".join(lines).split(";") if stmt.strip()]
