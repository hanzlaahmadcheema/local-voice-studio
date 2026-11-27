"""SQLite HistoryRepository for persistent transcription storage and full-text search.

Manages transcription records, audio references, segment breakdowns, timing stats,
and provides SQLite FTS5 full-text search and export capabilities.
"""

from __future__ import annotations

import datetime
import json
import logging
import sqlite3
import threading
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

from local_voice_studio.config.manager import get_settings_manager
from local_voice_studio.core.exporter import TranscriptExporter
from local_voice_studio.models.base import (
    TranscriptionResult,
    TranscriptionSegment,
    WordTiming,
)

logger = logging.getLogger(__name__)


@dataclass
class HistoryRecord:
    """Persistent transcription record entity."""
    id: str
    audio_path: str
    audio_filename: str
    duration: float
    model_name: str
    language: str
    text: str
    segments: List[Dict[str, Any]] = field(default_factory=list)
    processing_time: float = 0.0
    real_time_factor: float = 0.0
    created_at: str = field(default_factory=lambda: datetime.datetime.now(datetime.timezone.utc).isoformat())
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        """Convert record to dictionary."""
        return asdict(self)

    def to_transcription_result(self) -> TranscriptionResult:
        """Convert stored record back to a TranscriptionResult object."""
        segs: List[TranscriptionSegment] = []
        for s in self.segments:
            words = [
                WordTiming(
                    word=w.get("word", ""),
                    start=float(w.get("start", 0.0)),
                    end=float(w.get("end", 0.0)),
                    probability=float(w.get("probability", 1.0)),
                )
                for w in s.get("words", [])
            ]
            segs.append(
                TranscriptionSegment(
                    id=int(s.get("id", 0)),
                    start=float(s.get("start", 0.0)),
                    end=float(s.get("end", 0.0)),
                    text=str(s.get("text", "")),
                    words=words,
                    avg_logprob=float(s.get("avg_logprob", 0.0)),
                    no_speech_prob=float(s.get("no_speech_prob", 0.0)),
                )
            )

        return TranscriptionResult(
            text=self.text,
            segments=segs,
            language=self.language,
            duration=self.duration,
            processing_time=self.processing_time,
            real_time_factor=self.real_time_factor,
            model_name=self.model_name,
            device=self.metadata.get("device", "cpu"),
        )


class HistoryRepository:
    """Thread-safe SQLite repository with FTS5 search for transcription history."""

    def __init__(self, db_path: Optional[Union[str, Path]] = None):
        if db_path is not None:
            self.db_path = Path(db_path).resolve()
        else:
            storage_dir = Path(get_settings_manager().config.storage_dir).resolve()
            self.db_path = storage_dir / "history.db"

        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn: Optional[sqlite3.Connection] = None
        self._init_db()

    def _get_connection(self) -> sqlite3.Connection:
        if self._conn is None:
            self._conn = sqlite3.connect(
                str(self.db_path),
                check_same_thread=False,
                timeout=30.0,
            )
            self._conn.row_factory = sqlite3.Row
            # Enable WAL mode for high concurrency
            try:
                self._conn.execute("PRAGMA journal_mode=WAL;")
                self._conn.execute("PRAGMA synchronous=NORMAL;")
            except Exception as e:
                logger.debug("WAL mode pragma warning: %s", e)
        return self._conn

    def _init_db(self) -> None:
        """Create tables, FTS5 virtual table, and sync triggers."""
        with self._lock:
            conn = self._get_connection()
            with conn:
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS transcriptions (
                        id TEXT PRIMARY KEY,
                        audio_path TEXT NOT NULL,
                        audio_filename TEXT NOT NULL,
                        duration REAL NOT NULL,
                        model_name TEXT NOT NULL,
                        language TEXT NOT NULL,
                        text TEXT NOT NULL,
                        segments_json TEXT NOT NULL,
                        processing_time REAL DEFAULT 0.0,
                        real_time_factor REAL DEFAULT 0.0,
                        created_at TEXT NOT NULL,
                        metadata_json TEXT DEFAULT '{}'
                    );
                    """
                )

                # Index for sorting and filtering
                conn.execute("CREATE INDEX IF NOT EXISTS idx_transcriptions_created_at ON transcriptions(created_at DESC);")
                conn.execute("CREATE INDEX IF NOT EXISTS idx_transcriptions_model ON transcriptions(model_name);")
                conn.execute("CREATE INDEX IF NOT EXISTS idx_transcriptions_lang ON transcriptions(language);")

                # FTS5 full-text search table
                try:
                    conn.execute(
                        """
                        CREATE VIRTUAL TABLE IF NOT EXISTS transcriptions_fts USING fts5(
                            id UNINDEXED,
                            audio_filename,
                            text,
                            content='transcriptions',
                            content_rowid='rowid'
                        );
                        """
                    )

                    # Triggers to keep FTS table synchronized with base table
                    conn.execute(
                        """
                        CREATE TRIGGER IF NOT EXISTS transcriptions_ai AFTER INSERT ON transcriptions BEGIN
                            INSERT INTO transcriptions_fts(rowid, id, audio_filename, text)
                            VALUES (new.rowid, new.id, new.audio_filename, new.text);
                        END;
                        """
                    )
                    conn.execute(
                        """
                        CREATE TRIGGER IF NOT EXISTS transcriptions_ad AFTER DELETE ON transcriptions BEGIN
                            INSERT INTO transcriptions_fts(transcriptions_fts, rowid, id, audio_filename, text)
                            VALUES('delete', old.rowid, old.id, old.audio_filename, old.text);
                        END;
                        """
                    )
                    conn.execute(
                        """
                        CREATE TRIGGER IF NOT EXISTS transcriptions_au AFTER UPDATE ON transcriptions BEGIN
                            INSERT INTO transcriptions_fts(transcriptions_fts, rowid, id, audio_filename, text)
                            VALUES('delete', old.rowid, old.id, old.audio_filename, old.text);
                            INSERT INTO transcriptions_fts(rowid, id, audio_filename, text)
                            VALUES (new.rowid, new.id, new.audio_filename, new.text);
                        END;
                        """
                    )
                except sqlite3.OperationalError as e:
                    logger.warning("FTS5 table setup warning: %s. Basic text search will be used.", e)

    def _row_to_record(self, row: sqlite3.Row) -> HistoryRecord:
        segments = []
        try:
            segments = json.loads(row["segments_json"])
        except Exception:
            pass

        meta = {}
        try:
            meta = json.loads(row["metadata_json"])
        except Exception:
            pass

        return HistoryRecord(
            id=row["id"],
            audio_path=row["audio_path"],
            audio_filename=row["audio_filename"],
            duration=float(row["duration"]),
            model_name=row["model_name"],
            language=row["language"],
            text=row["text"],
            segments=segments,
            processing_time=float(row["processing_time"]),
            real_time_factor=float(row["real_time_factor"]),
            created_at=row["created_at"],
            metadata=meta,
        )

    def add_record(
        self,
        audio_path: str,
        duration: float,
        model_name: str,
        language: str,
        text: str,
        segments: Optional[List[Dict[str, Any]]] = None,
        processing_time: float = 0.0,
        real_time_factor: float = 0.0,
        record_id: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
        created_at: Optional[str] = None,
    ) -> HistoryRecord:
        """Add a new transcription record to SQLite."""
        with self._lock:
            conn = self._get_connection()
            rec_id = record_id or str(uuid.uuid4())
            filename = Path(audio_path).name
            seg_list = segments or []
            meta_dict = metadata or {}
            timestamp = created_at or datetime.datetime.now(datetime.timezone.utc).isoformat()

            with conn:
                conn.execute(
                    """
                    INSERT INTO transcriptions (
                        id, audio_path, audio_filename, duration, model_name, language,
                        text, segments_json, processing_time, real_time_factor, created_at, metadata_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                    """,
                    (
                        rec_id,
                        str(audio_path),
                        filename,
                        float(duration),
                        str(model_name),
                        str(language),
                        str(text),
                        json.dumps(seg_list, ensure_ascii=False),
                        float(processing_time),
                        float(real_time_factor),
                        timestamp,
                        json.dumps(meta_dict, ensure_ascii=False),
                    ),
                )

            return HistoryRecord(
                id=rec_id,
                audio_path=str(audio_path),
                audio_filename=filename,
                duration=duration,
                model_name=model_name,
                language=language,
                text=text,
                segments=seg_list,
                processing_time=processing_time,
                real_time_factor=real_time_factor,
                created_at=timestamp,
                metadata=meta_dict,
            )

    def get_record(self, record_id: str) -> Optional[HistoryRecord]:
        """Fetch a specific transcription record by ID."""
        with self._lock:
            conn = self._get_connection()
            cursor = conn.execute("SELECT * FROM transcriptions WHERE id = ?;", (record_id,))
            row = cursor.fetchone()
            if row is None:
                return None
            return self._row_to_record(row)

    def list_records(
        self,
        limit: int = 50,
        offset: int = 0,
        model: Optional[str] = None,
        language: Optional[str] = None,
    ) -> List[HistoryRecord]:
        """List transcription records with pagination and optional filtering."""
        with self._lock:
            conn = self._get_connection()
            query = "SELECT * FROM transcriptions WHERE 1=1"
            params: List[Any] = []

            if model:
                query += " AND model_name = ?"
                params.append(model)
            if language:
                query += " AND language = ?"
                params.append(language)

            query += " ORDER BY created_at DESC LIMIT ? OFFSET ?;"
            params.extend([max(1, limit), max(0, offset)])

            cursor = conn.execute(query, params)
            return [self._row_to_record(row) for row in cursor.fetchall()]

    def count_records(self, model: Optional[str] = None, language: Optional[str] = None) -> int:
        """Count total transcription records matching criteria."""
        with self._lock:
            conn = self._get_connection()
            query = "SELECT COUNT(*) AS total FROM transcriptions WHERE 1=1"
            params: List[Any] = []
            if model:
                query += " AND model_name = ?"
                params.append(model)
            if language:
                query += " AND language = ?"
                params.append(language)

            cursor = conn.execute(query, params)
            row = cursor.fetchone()
            return int(row["total"]) if row else 0

    def search_records(
        self,
        query: str,
        limit: int = 50,
        offset: int = 0,
    ) -> List[HistoryRecord]:
        """Full-text search matching query keywords across transcript text and audio filenames."""
        clean_q = query.strip()
        if not clean_q:
            return self.list_records(limit=limit, offset=offset)

        with self._lock:
            conn = self._get_connection()

            # Attempt FTS5 MATCH query first
            try:
                # Sanitize query for FTS5 (wrap individual words in double quotes)
                terms = [f'"{w.replace(chr(34), "")}"' for w in clean_q.split() if w.strip()]
                fts_query = " ".join(terms) if terms else f'"{clean_q}"'

                sql = """
                    SELECT t.* FROM transcriptions t
                    JOIN transcriptions_fts fts ON t.rowid = fts.rowid
                    WHERE transcriptions_fts MATCH ?
                    ORDER BY rank
                    LIMIT ? OFFSET ?;
                """
                cursor = conn.execute(sql, (fts_query, max(1, limit), max(0, offset)))
                results = [self._row_to_record(row) for row in cursor.fetchall()]
                if results:
                    return results
            except Exception as e:
                logger.debug("FTS5 match error (%s); falling back to LIKE search", e)

            # Fallback to LIKE search
            like_pat = f"%{clean_q}%"
            sql_fallback = """
                SELECT * FROM transcriptions
                WHERE text LIKE ? OR audio_filename LIKE ?
                ORDER BY created_at DESC
                LIMIT ? OFFSET ?;
            """
            cursor = conn.execute(sql_fallback, (like_pat, like_pat, max(1, limit), max(0, offset)))
            return [self._row_to_record(row) for row in cursor.fetchall()]

    def delete_record(self, record_id: str) -> bool:
        """Delete a record by ID. Returns True if record was found and deleted."""
        with self._lock:
            conn = self._get_connection()
            with conn:
                cursor = conn.execute("DELETE FROM transcriptions WHERE id = ?;", (record_id,))
                return cursor.rowcount > 0

    def clear_history(self) -> int:
        """Delete all history records. Returns the number of records removed."""
        with self._lock:
            conn = self._get_connection()
            with conn:
                cursor = conn.execute("DELETE FROM transcriptions;")
                return cursor.rowcount

    def export_record(self, record_id: str, format: str = "json") -> str:
        """Export a stored record to TXT, SRT, VTT, or JSON formatted string."""
        rec = self.get_record(record_id)
        if rec is None:
            raise KeyError(f"Record not found: {record_id}")

        result_obj = rec.to_transcription_result()
        fmt = format.lower().lstrip(".")

        if fmt == "txt":
            return TranscriptExporter.to_txt(result_obj, include_timestamps=True)
        elif fmt == "srt":
            return TranscriptExporter.to_srt(result_obj)
        elif fmt == "vtt":
            return TranscriptExporter.to_vtt(result_obj)
        elif fmt == "json":
            return TranscriptExporter.to_json(result_obj)
        else:
            raise ValueError(f"Unsupported export format: {format}")

    def close(self) -> None:
        """Close database connection."""
        with self._lock:
            if self._conn is not None:
                try:
                    self._conn.close()
                except Exception:
                    pass
                finally:
                    self._conn = None


_global_history_repo: Optional[HistoryRepository] = None
_repo_lock = threading.Lock()


def get_history_repository(db_path: Optional[Union[str, Path]] = None) -> HistoryRepository:
    """Retrieve or initialize the global HistoryRepository instance."""
    global _global_history_repo
    with _repo_lock:
        if _global_history_repo is None or (db_path is not None and _global_history_repo.db_path != Path(db_path)):
            _global_history_repo = HistoryRepository(db_path=db_path)
        return _global_history_repo
