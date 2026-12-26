import sqlite3

from datetime import datetime, timezone
from pathlib import Path


class BudgetExceeded(RuntimeError):
    pass


class PersistentCostGuard:

    def __init__(
        self,
        database,
        daily_calls=20,
        total_calls=200,
        daily_tokens=200000,
        total_tokens=2000000
    ):

        limits = (
            daily_calls,
            total_calls,
            daily_tokens,
            total_tokens
        )

        if any(
            type(x) is not int or x <= 0
            for x in limits
        ):
            raise ValueError("Invalid budget limits")

        self.database = Path(database)

        self.database.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        self.daily_calls = daily_calls
        self.total_calls = total_calls
        self.daily_tokens = daily_tokens
        self.total_tokens = total_tokens

        self.initialize()

    def connect(self):

        connection = sqlite3.connect(
            str(self.database),
            timeout=10,
            isolation_level=None
        )

        connection.execute(
            "PRAGMA busy_timeout = 10000"
        )

        return connection

    def initialize(self):

        connection = self.connect()

        try:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS reservations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    day TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    model TEXT NOT NULL,
                    reserved_tokens INTEGER NOT NULL,
                    actual_tokens INTEGER,
                    status TEXT NOT NULL
                )
            """)

            connection.execute("""
                CREATE INDEX IF NOT EXISTS
                reservation_day_idx
                ON reservations(day)
            """)

        finally:
            connection.close()

    @staticmethod
    def today():

        return datetime.now(
            timezone.utc
        ).date().isoformat()

    def reserve(self, model, input_tokens, output_tokens):

        if not isinstance(model, str):
            raise ValueError("Invalid model")

        if not model or len(model) > 200:
            raise ValueError("Invalid model")

        for value in (input_tokens, output_tokens):

            if type(value) is not int or value < 1:
                raise ValueError("Invalid token reservation")

        tokens = input_tokens + output_tokens
        day = self.today()

        connection = self.connect()

        try:
            connection.execute("BEGIN IMMEDIATE")

            daily = connection.execute("""
                SELECT COUNT(*),
                       COALESCE(SUM(reserved_tokens), 0)
                FROM reservations
                WHERE day = ?
            """, (day,)).fetchone()

            total = connection.execute("""
                SELECT COUNT(*),
                       COALESCE(SUM(reserved_tokens), 0)
                FROM reservations
            """).fetchone()

            if daily[0] + 1 > self.daily_calls:
                raise BudgetExceeded(
                    "DAILY CALL LIMIT REACHED"
                )

            if total[0] + 1 > self.total_calls:
                raise BudgetExceeded(
                    "TOTAL CALL LIMIT REACHED"
                )

            if daily[1] + tokens > self.daily_tokens:
                raise BudgetExceeded(
                    "DAILY TOKEN LIMIT REACHED"
                )

            if total[1] + tokens > self.total_tokens:
                raise BudgetExceeded(
                    "TOTAL TOKEN LIMIT REACHED"
                )

            created = datetime.now(
                timezone.utc
            ).isoformat()

            cursor = connection.execute("""
                INSERT INTO reservations (
                    day,
                    created_at,
                    model,
                    reserved_tokens,
                    actual_tokens,
                    status
                )
                VALUES (?, ?, ?, ?, NULL, 'RESERVED')
            """, (
                day,
                created,
                model,
                tokens
            ))

            reservation_id = cursor.lastrowid

            connection.commit()

            return reservation_id

        except Exception:

            connection.rollback()
            raise

        finally:

            connection.close()

    def finish(
        self,
        reservation_id,
        success,
        actual_tokens=None
    ):

        if actual_tokens is not None:

            if (
                type(actual_tokens) is not int or
                actual_tokens < 0
            ):
                raise ValueError("Invalid actual token count")

        status = "SUCCESS" if success else "FAILED"

        connection = self.connect()

        try:
            connection.execute("BEGIN IMMEDIATE")

            cursor = connection.execute("""
                UPDATE reservations
                SET status = ?,
                    actual_tokens = ?,
                    reserved_tokens = MAX(
                        reserved_tokens,
                        COALESCE(?, reserved_tokens)
                    )
                WHERE id = ?
                  AND status = 'RESERVED'
            """, (
                status,
                actual_tokens,
                actual_tokens,
                reservation_id
            ))

            if cursor.rowcount != 1:
                raise ValueError(
                    "Invalid or completed reservation"
                )

            connection.commit()

        except Exception:

            connection.rollback()
            raise

        finally:

            connection.close()

    def summary(self):

        connection = self.connect()

        try:
            daily = connection.execute("""
                SELECT COUNT(*),
                       COALESCE(SUM(reserved_tokens), 0)
                FROM reservations
                WHERE day = ?
            """, (self.today(),)).fetchone()

            total = connection.execute("""
                SELECT COUNT(*),
                       COALESCE(SUM(reserved_tokens), 0),
                       COALESCE(SUM(actual_tokens), 0)
                FROM reservations
            """).fetchone()

            statuses = dict(
                connection.execute("""
                    SELECT status, COUNT(*)
                    FROM reservations
                    GROUP BY status
                """).fetchall()
            )

            return {
                "daily_calls": daily[0],
                "daily_call_limit": self.daily_calls,
                "daily_reserved_tokens": daily[1],
                "daily_token_limit": self.daily_tokens,
                "total_calls": total[0],
                "total_call_limit": self.total_calls,
                "total_reserved_tokens": total[1],
                "total_token_limit": self.total_tokens,
                "reported_actual_tokens": total[2],
                "statuses": statuses
            }

        finally:

            connection.close()