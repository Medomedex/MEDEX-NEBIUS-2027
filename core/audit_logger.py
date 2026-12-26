import hashlib
import hmac
import json
import sqlite3
import time

from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from integrations.nebius import MODELS


class AuditIntegrityError(RuntimeError):
    pass


class AuditLogger:

    VERSION = "1.0.0"

    GENESIS = "0" * 64

    EVENTS = frozenset({
        "AI_REQUEST",
        "AI_RESPONSE",
        "AI_FAILURE",
        "FALLBACK_USED",
        "ENGINEERING_CHECK",
        "SECURITY_BLOCK"
    })

    STATUSES = frozenset({
        "STARTED",
        "SUCCESS",
        "FAILED",
        "BLOCKED",
        "PASS",
        "FAIL"
    })

    ERROR_TYPES = frozenset({
        "RuntimeError",
        "ValueError",
        "TimeoutError",
        "BudgetExceeded",
        "ResponseValidationError",
        "EngineeringVerificationError",
        "ConnectionError",
        "OSError"
    })

    def __init__(self, database):

        self.database = Path(database)

        self.database.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        with closing(self.connect()) as conn:

            with conn:

                conn.execute("""
                    CREATE TABLE IF NOT EXISTS audit_events (
                        id INTEGER PRIMARY KEY,
                        created_at TEXT NOT NULL,
                        event TEXT NOT NULL,
                        status TEXT NOT NULL,
                        model TEXT,
                        duration_ms INTEGER,
                        error_type TEXT,
                        previous_hash TEXT NOT NULL,
                        event_hash TEXT NOT NULL
                    )
                """)

    def connect(self):

        conn = sqlite3.connect(
            str(self.database),
            timeout=10,
            isolation_level=None
        )

        conn.execute(
            "PRAGMA busy_timeout = 10000"
        )

        return conn

    @staticmethod
    def digest(payload):

        encoded = json.dumps(
            payload,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=True,
            allow_nan=False
        ).encode("utf-8")

        return hashlib.sha256(
            encoded
        ).hexdigest()

    def record(
        self,
        event,
        status,
        model=None,
        duration_ms=None,
        error_type=None
    ):

        if (
            not isinstance(event, str)
            or event not in self.EVENTS
        ):
            raise ValueError("INVALID AUDIT EVENT")

        if (
            not isinstance(status, str)
            or status not in self.STATUSES
        ):
            raise ValueError("INVALID AUDIT STATUS")

        if model is not None:

            if model not in MODELS.values():
                raise ValueError("INVALID AUDIT MODEL")

        if duration_ms is not None:

            if (
                type(duration_ms) is not int
                or not 0 <= duration_ms <= 86400000
            ):
                raise ValueError("INVALID DURATION")

        if error_type is not None:

            if (
                not isinstance(error_type, str)
                or error_type not in self.ERROR_TYPES
            ):

                error_type = "OTHER"

        with closing(self.connect()) as conn:

            conn.execute("BEGIN IMMEDIATE")

            try:

                last = conn.execute("""
                    SELECT id, event_hash
                    FROM audit_events
                    ORDER BY id DESC
                    LIMIT 1
                """).fetchone()

                event_id = last[0] + 1 if last else 1

                previous = (
                    last[1] if last else self.GENESIS
                )

                payload = {
                    "id": event_id,
                    "created_at": datetime.now(
                        timezone.utc
                    ).isoformat(),
                    "event": event,
                    "status": status,
                    "model": model,
                    "duration_ms": duration_ms,
                    "error_type": error_type,
                    "previous_hash": previous
                }

                event_hash = self.digest(payload)

                conn.execute("""
                    INSERT INTO audit_events (
                        id,
                        created_at,
                        event,
                        status,
                        model,
                        duration_ms,
                        error_type,
                        previous_hash,
                        event_hash
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    payload["id"],
                    payload["created_at"],
                    payload["event"],
                    payload["status"],
                    payload["model"],
                    payload["duration_ms"],
                    payload["error_type"],
                    previous,
                    event_hash
                ))

                conn.commit()

                return event_id

            except Exception:

                conn.rollback()
                raise

    def verify_integrity(self):

        previous = self.GENESIS
        count = 0

        with closing(self.connect()) as conn:

            conn.row_factory = sqlite3.Row

            rows = conn.execute("""
                SELECT *
                FROM audit_events
                ORDER BY id
            """)

            for row in rows:

                payload = dict(row)

                saved_hash = payload.pop(
                    "event_hash"
                )

                count += 1

                if payload["id"] != count:

                    raise AuditIntegrityError(
                        "AUDIT SEQUENCE MISMATCH"
                    )

                if payload["previous_hash"] != previous:

                    raise AuditIntegrityError(
                        "AUDIT CHAIN MISMATCH"
                    )

                expected = self.digest(payload)

                if not hmac.compare_digest(
                    expected, saved_hash
                ):

                    raise AuditIntegrityError(
                        "AUDIT RECORD MODIFIED"
                    )

                previous = saved_hash

        return {
            "integrity": True,
            "records": count,
            "head_hash": previous,
            "engine": "MEDEX_AUDIT_LOGGER"
        }

    def summary(self):

        with closing(self.connect()) as conn:

            rows = conn.execute("""
                SELECT event, status, COUNT(*)
                FROM audit_events
                GROUP BY event, status
                ORDER BY event, status
            """).fetchall()

        return [
            {
                "event": event,
                "status": status,
                "count": count
            }
            for event, status, count in rows
        ]


class AuditedAdapter:

    def __init__(self, adapter, logger):

        self.adapter = adapter
        self.logger = logger

    def complete(
        self,
        model,
        prompt,
        max_tokens=256
    ):

        self.logger.record(
            "AI_REQUEST",
            "STARTED",
            model=model
        )

        start = time.monotonic()

        try:

            result = self.adapter.complete(
                model=model,
                prompt=prompt,
                max_tokens=max_tokens
            )

        except Exception as error:

            elapsed = int(
                (time.monotonic() - start) * 1000
            )

            blocked = (
                type(error).__name__ == "BudgetExceeded"
                or str(error) in {
                    "LIVE NEBIUS DISABLED",
                    "LIVE APPROVAL REQUIRED",
                    "API KEY MISSING",
                    "REQUEST BUDGET EXHAUSTED",
                    "Nebius HTTP 401",
                    "Nebius HTTP 403",
                    "Nebius HTTP 429"
                }
            )

            try:

                self.logger.record(
                    "SECURITY_BLOCK" if blocked else "AI_FAILURE",
                    "BLOCKED" if blocked else "FAILED",
                    model=model,
                    duration_ms=elapsed,
                    error_type=type(error).__name__
                )

            except Exception:
                pass

            raise

        elapsed = int(
            (time.monotonic() - start) * 1000
        )

        audit_saved = True

        try:

            self.logger.record(
                "AI_RESPONSE",
                "SUCCESS",
                model=model,
                duration_ms=elapsed
            )

        except Exception:

            audit_saved = False

        return {
            **result,
            "audit_saved": audit_saved
        }