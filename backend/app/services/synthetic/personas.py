"""Incremental local JSONL import and read-only keyword retrieval."""
import argparse
from contextlib import closing
import hashlib
import json
from pathlib import Path
import random
import re
import sqlite3
import sys

from app.config import get_settings

RETRIEVAL_MODE = "keyword"
RETRIEVAL_DETAIL = "No usable vector index or compatible local embedding model is configured."
STOP_WORDS = set(
    "a an and are as at be by for from has in is it of on or that the their to who with "
    "adults audience people person respondents someone looking target".split()
)

SCHEMA = """
CREATE TABLE IF NOT EXISTS sources (name TEXT PRIMARY KEY, fingerprint TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS profiles (id TEXT UNIQUE NOT NULL, description TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS source_profiles (
    source TEXT NOT NULL, id TEXT NOT NULL, PRIMARY KEY (source, id)
);
CREATE INDEX IF NOT EXISTS profile_sources ON source_profiles (id);
CREATE VIRTUAL TABLE IF NOT EXISTS keywords USING fts5(
    description, content='profiles', tokenize='porter unicode61'
);
CREATE TRIGGER IF NOT EXISTS profiles_insert AFTER INSERT ON profiles BEGIN
    INSERT INTO keywords(rowid, description) VALUES (new.rowid, new.description);
END;
CREATE TRIGGER IF NOT EXISTS profiles_delete AFTER DELETE ON profiles BEGIN
    INSERT INTO keywords(keywords, rowid, description) VALUES ('delete', old.rowid, old.description);
END;
"""


class PersonaIndexError(Exception):
    pass


def file_fingerprint(path: Path) -> str:
    stat = path.stat()
    return f"{stat.st_dev}:{stat.st_ino}:{stat.st_size}:{stat.st_mtime_ns}:{stat.st_ctime_ns}"


def import_personas(source_dir: Path, index_path: Path) -> dict:
    files = sorted(source_dir.rglob("*.jsonl"))
    if not source_dir.is_dir() or (not files and not index_path.is_file()):
        raise PersonaIndexError(f"No JSONL files found in {source_dir}.")
    index_path.parent.mkdir(parents=True, exist_ok=True)
    stats = dict(files_read=0, files_skipped=0, malformed=0)
    with closing(sqlite3.connect(index_path, timeout=60)) as db:
        db.executescript(SCHEMA)
        with db:
            db.execute("BEGIN IMMEDIATE")
            previous = dict(db.execute("SELECT name, fingerprint FROM sources"))
            for path in files:
                name = str(path.resolve())
                fingerprint = file_fingerprint(path)
                if previous.pop(name, None) == fingerprint:
                    stats["files_skipped"] += 1
                    continue

                stats["files_read"] += 1
                db.execute("DELETE FROM source_profiles WHERE source = ?", (name,))
                with path.open("rb") as lines:
                    for number, line in enumerate(lines, 1):
                        try:
                            record = json.loads(line)
                            value = record.get("persona") if isinstance(record, dict) else None
                            if not isinstance(value, str) or not value.strip() or "\x00" in value:
                                raise ValueError("expected a non-empty persona string")
                            description = " ".join(value.split())
                            persona_id = hashlib.sha256(description.encode()).hexdigest()
                        except (ValueError, UnicodeError) as exc:
                            stats["malformed"] += 1
                            print(f"{path}:{number}: {exc}", file=sys.stderr)
                            continue
                        db.execute("INSERT OR IGNORE INTO profiles VALUES (?, ?)", (persona_id, description))
                        db.execute("INSERT OR IGNORE INTO source_profiles VALUES (?, ?)", (name, persona_id))
                    if file_fingerprint(path) != fingerprint:
                        raise PersonaIndexError(f"{path} changed during import. Run the import again.")
                db.execute("INSERT OR REPLACE INTO sources VALUES (?, ?)", (name, fingerprint))
            for name in previous:
                db.execute("DELETE FROM source_profiles WHERE source = ?", (name,))
                db.execute("DELETE FROM sources WHERE name = ?", (name,))
            if stats["files_read"] or previous:
                db.execute("DELETE FROM profiles WHERE NOT EXISTS (SELECT 1 FROM source_profiles WHERE id = profiles.id)")
            stats["indexed"] = db.execute("SELECT count(*) FROM profiles").fetchone()[0]
    return stats


def select_personas(index_path: Path, audience: str, count: int, seed: int) -> list[dict]:
    terms = list(dict.fromkeys(re.findall(r"[^\W_]+", audience.casefold())))
    terms = [term for term in terms if term not in STOP_WORDS][:24]
    if not terms:
        return []
    query = " OR ".join(f'"{term}"' for term in terms)
    try:
        with closing(sqlite3.connect(f"{index_path.resolve().as_uri()}?mode=ro", uri=True)) as db:
            rows = db.execute(
                "SELECT p.id, p.description FROM keywords JOIN profiles p ON p.rowid = keywords.rowid "
                "WHERE keywords MATCH ? ORDER BY rank, p.id LIMIT ?",
                (query, count * 5),
            ).fetchall()
    except sqlite3.Error as exc:
        raise PersonaIndexError("Persona keyword index is missing or unreadable. Run the persona import on the worker index path.") from exc
    random.Random(seed).shuffle(rows)
    return [{"id": persona_id, "description": description} for persona_id, description in rows]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=Path("../Personas"))
    parser.add_argument("--index", type=Path, default=Path(get_settings().SYNTHETIC_PERSONA_INDEX))
    args = parser.parse_args()
    try:
        print(json.dumps(import_personas(args.source, args.index)))
    except (PersonaIndexError, sqlite3.Error, OSError) as exc:
        parser.exit(1, f"Persona import failed: {exc}\n")


if __name__ == "__main__":
    main()
