"""普通 HTTP 请求的鉴权与日志开销测试。"""

import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from fastapi import Depends, FastAPI, Request
from fastapi.testclient import TestClient

from application.dependency.AuthDependency import verify_token
from application.exception.BasicException import BasicException
from application.initial.BaseEnum import StatusCodeEnum
from application.middleware.PermissionMiddleware import PermissionMiddleware
from application.middleware.ProcessMiddleware import (
    ProcessMiddleware,
    sanitize_query_string,
)
from application.service.user.Model import UserModel


class PermissionMiddlewareTest(unittest.TestCase):
    """无凭据时跳过鉴权 I/O，有凭据时复用请求内的结果。"""

    def setUp(self) -> None:
        app = FastAPI()
        app.add_middleware(PermissionMiddleware)
        app.add_exception_handler(BasicException, BasicException.exception_handler)

        @app.get("/public")
        async def public() -> dict[str, bool]:
            return {"ok": True}

        @app.get("/protected", dependencies=[Depends(verify_token)])
        async def protected() -> dict[str, bool]:
            return {"ok": True}

        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def test_anonymous_request_skips_redis_and_database(self) -> None:
        with (
            patch(
                "application.middleware.PermissionMiddleware.get_user_id",
                new_callable=AsyncMock,
            ) as get_user_id,
            patch.object(UserModel, "filter") as filter_user,
        ):
            response = self.client.get("/public")
        self.assertEqual(response.status_code, 200)
        get_user_id.assert_not_awaited()
        filter_user.assert_not_called()

    def test_protected_request_reuses_validation(self) -> None:
        with (
            patch(
                "application.middleware.PermissionMiddleware.get_user_id",
                new_callable=AsyncMock,
                return_value=7,
            ) as get_user_id,
            patch.object(UserModel, "filter") as filter_user,
            patch(
                "application.dependency.AuthDependency.TokenUtil.get_user_id",
                new_callable=AsyncMock,
            ) as redundant_check,
        ):
            filter_user.return_value.first = AsyncMock(
                return_value=SimpleNamespace(is_disabled=False)
            )
            response = self.client.get(
                "/protected", headers={"Authorization": "test-token"}
            )
        self.assertEqual(response.status_code, 200)
        get_user_id.assert_awaited_once_with(token="test-token")
        filter_user.assert_called_once_with(id=7)
        redundant_check.assert_not_awaited()

    def test_invalid_token_skips_database(self) -> None:
        with (
            patch(
                "application.middleware.PermissionMiddleware.get_user_id",
                new_callable=AsyncMock,
                return_value=0,
            ),
            patch.object(UserModel, "filter") as filter_user,
        ):
            response = self.client.get(
                "/protected", headers={"Authorization": "invalid"}
            )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["code"], StatusCodeEnum.AUTHORITY_ERROR.code)
        filter_user.assert_not_called()

    def test_disabled_user_is_still_rejected(self) -> None:
        with (
            patch(
                "application.middleware.PermissionMiddleware.get_user_id",
                new_callable=AsyncMock,
                return_value=7,
            ),
            patch.object(UserModel, "filter") as filter_user,
        ):
            filter_user.return_value.first = AsyncMock(
                return_value=SimpleNamespace(is_disabled=True)
            )
            response = self.client.get(
                "/protected", headers={"Authorization": "test-token"}
            )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["code"], StatusCodeEnum.USER_DISABLED.code)


class ProcessMiddlewareTest(unittest.IsolatedAsyncioTestCase):
    """请求日志中间件对敏感请求体与查询参数进行脱敏。"""

    @staticmethod
    def build_request(
        method: str, path: str, body: bytes = b"", content_type: str = "application/json"
    ) -> Request:
        headers = []
        if content_type:
            headers.append((b"content-type", content_type.encode()))
        headers.append((b"content-length", str(len(body)).encode()))
        scope = {
            "type": "http",
            "method": method,
            "path": path,
            "query_string": b"",
            "headers": headers,
            "client": ("127.0.0.1", 1234),
        }

        async def receive() -> dict:
            return {"type": "http.request", "body": body, "more_body": False}

        return Request(scope, receive)

    async def test_login_body_is_not_logged(self) -> None:
        request = self.build_request(
            "POST", "/user/login", b'{"username":"tester","password":"abc123"}'
        )
        self.assertIsNone(await ProcessMiddleware.get_request_body(request))

    async def test_json_sensitive_fields_are_redacted(self) -> None:
        request = self.build_request(
            "POST",
            "/order",
            b'{"username":"tester","password":"abc123","nested":{"access_token":"t"},"items":[{"captcha":"1234"}]}',
        )
        body = await ProcessMiddleware.get_request_body(request)
        self.assertNotIn("abc123", body)
        self.assertNotIn('"t"', body)
        self.assertNotIn("1234", body)
        self.assertIn("***", body)

    async def test_form_sensitive_fields_are_redacted(self) -> None:
        request = self.build_request(
            "POST",
            "/order",
            b"username=tester&password=abc123",
            "application/x-www-form-urlencoded",
        )
        body = await ProcessMiddleware.get_request_body(request)
        self.assertNotIn("abc123", body)
        self.assertIn("password=%2A%2A%2A", body)

    async def test_text_body_is_not_logged(self) -> None:
        request = self.build_request("POST", "/order", b"plain secret", "text/plain")
        self.assertIsNone(await ProcessMiddleware.get_request_body(request))

    def test_query_sensitive_fields_are_redacted(self) -> None:
        result = sanitize_query_string("page=1&token=abc&keyword=hello")
        self.assertNotIn("abc", result)
        self.assertIn("token=%2A%2A%2A", result)
        self.assertIn("keyword=hello", result)


if __name__ == "__main__":
    unittest.main()
