import unittest
from unittest.mock import AsyncMock, patch

from fastapi import HTTPException
from sqlalchemy.exc import SQLAlchemyError

from app.main import health


class _ConnectionContext:
    def __init__(self, execute_error: Exception | None = None) -> None:
        self.execute = AsyncMock(side_effect=execute_error)

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, traceback):
        return False


class _FakeEngine:
    def __init__(self, connection_context: _ConnectionContext) -> None:
        self.connection_context = connection_context

    def connect(self) -> _ConnectionContext:
        return self.connection_context


class HealthCheckTests(unittest.IsolatedAsyncioTestCase):
    async def test_health_returns_ok_when_database_is_available(self) -> None:
        connection_context = _ConnectionContext()
        with patch("app.main.engine", _FakeEngine(connection_context)):
            result = await health()

        self.assertEqual(result, {"status": "ok", "database": "ok"})
        connection_context.execute.assert_awaited_once()

    async def test_health_returns_503_when_database_is_unavailable(self) -> None:
        connection_context = _ConnectionContext(
            execute_error=SQLAlchemyError("database unavailable")
        )
        with patch("app.main.engine", _FakeEngine(connection_context)):
            with self.assertRaises(HTTPException) as raised:
                await health()

        self.assertEqual(raised.exception.status_code, 503)
        self.assertEqual(raised.exception.detail["code"], "SERVICE_NOT_READY")


if __name__ == "__main__":
    unittest.main()
