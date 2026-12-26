import math
import sqlite3
from contextlib import closing
import time

from pathlib import Path
from datetime import datetime, timezone

from integrations.nebius import MODELS


class ModelPerformanceMonitor:

    def __init__(self, database):

        self.database = Path(database)

        self.database.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        with closing(self.connect()) as connection, connection:

            connection.execute("""
                CREATE TABLE IF NOT EXISTS performance (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    model TEXT NOT NULL,
                    success INTEGER NOT NULL,
                    latency_ms REAL NOT NULL,
                    prompt_tokens INTEGER,
                    completion_tokens INTEGER,
                    total_tokens INTEGER,
                    error_type TEXT
                )
            """)

            connection.execute("""
                CREATE INDEX IF NOT EXISTS model_idx
                ON performance(model)
            """)

    def connect(self):

        return sqlite3.connect(
            str(self.database),
            timeout=10
        )

    @staticmethod
    def safe_tokens(value):

        if (
            type(value) is int and
            0 <= value <= 10000000
        ):
            return value

        return None

    def record(
        self,
        model,
        success,
        latency_ms,
        usage=None,
        error_type=None
    ):

        if model not in MODELS.values():
            raise ValueError("UNKNOWN MODEL")

        if type(success) is not bool:
            raise ValueError("INVALID SUCCESS VALUE")

        if (
            type(latency_ms) not in (int, float)
            or not math.isfinite(latency_ms)
            or latency_ms < 0
        ):
            raise ValueError("INVALID LATENCY")

        usage = usage if isinstance(usage, dict) else {}

        allowed_errors = {
            "RuntimeError",
            "ValueError",
            "TimeoutError",
            "BudgetExceeded",
            "ResponseValidationError",
            "ConnectionError",
            "OSError"
        }

        if success:
            error_type = None
        elif error_type not in allowed_errors:
            error_type = "OTHER"

        created_at = datetime.now(
            timezone.utc
        ).isoformat()

        with closing(self.connect()) as connection, connection:

            connection.execute("""
                INSERT INTO performance (
                    created_at,
                    model,
                    success,
                    latency_ms,
                    prompt_tokens,
                    completion_tokens,
                    total_tokens,
                    error_type
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                created_at,
                model,
                int(success),
                float(latency_ms),
                self.safe_tokens(
                    usage.get("prompt_tokens")
                ),
                self.safe_tokens(
                    usage.get("completion_tokens")
                ),
                self.safe_tokens(
                    usage.get("total_tokens")
                ),
                error_type
            ))

    def summary(self):

        with closing(self.connect()) as connection, connection:

            rows = connection.execute("""
                SELECT
                    model,
                    COUNT(*),
                    SUM(success),
                    AVG(latency_ms),
                    MIN(latency_ms),
                    MAX(latency_ms),
                    SUM(total_tokens),
                    COUNT(total_tokens),
                    AVG(
                        CASE WHEN success = 1
                        THEN latency_ms END
                    ),
                    SUM(
                        CASE
                        WHEN success = 1
                         AND completion_tokens IS NOT NULL
                         AND latency_ms > 0
                        THEN completion_tokens
                        END
                    ),
                    SUM(
                        CASE
                        WHEN success = 1
                         AND completion_tokens IS NOT NULL
                         AND latency_ms > 0
                        THEN latency_ms
                        END
                    )
                FROM performance
                GROUP BY model
                ORDER BY model
            """).fetchall()

        results = []

        for row in rows:

            total = row[1]
            successful = row[2]

            throughput = None

            if row[10] and row[10] > 0:

                throughput = round(
                    row[9] / (row[10] / 1000),
                    2
                )

            results.append({
                "model": row[0],
                "requests": total,
                "successful": successful,
                "failed": total - successful,
                "success_rate_percent": round(
                    successful / total * 100, 2
                ),
                "average_latency_ms": round(row[3], 2),
                "minimum_latency_ms": round(row[4], 2),
                "maximum_latency_ms": round(row[5], 2),
                "reported_total_tokens": row[6],
                "requests_with_usage": row[7],
                "successful_average_latency_ms": (
                    round(row[8], 2)
                    if row[8] is not None
                    else None
                ),
                "effective_output_tokens_per_second":
                    throughput
            })

        return results


class MonitoredAdapter:

    def __init__(self, adapter, monitor):

        self.adapter = adapter
        self.monitor = monitor

    def complete(
        self,
        model,
        prompt,
        max_tokens=256
    ):

        start = time.monotonic()

        try:

            result = self.adapter.complete(
                model=model,
                prompt=prompt,
                max_tokens=max_tokens
            )

        except Exception as error:

            latency = (
                time.monotonic() - start
            ) * 1000

            try:

                self.monitor.record(
                    model=model,
                    success=False,
                    latency_ms=latency,
                    error_type=type(error).__name__
                )

            except Exception:
                pass

            raise

        latency = (
            time.monotonic() - start
        ) * 1000

        telemetry_saved = True

        try:

            self.monitor.record(
                model=model,
                success=True,
                latency_ms=latency,
                usage=result.get("usage")
            )

        except Exception:

            telemetry_saved = False

        return {
            **result,
            "measured_latency_ms": round(latency, 2),
            "telemetry_saved": telemetry_saved
        }