"""Token 工具测试：校验声明、过期时间、会话匹配与请求头解析。"""

import unittest
from unittest.mock import AsyncMock, patch

import jwt

from application.config.ServerConfig import ServerConfig
from application.util import TokenUtil


class TokenUtilTest(unittest.IsolatedAsyncioTestCase):
    """验证 JWT 声明与 Redis 会话校验逻辑。"""

    async def test_generate_token_contains_required_claims(self) -> None:
        with patch.object(TokenUtil.redis_util, "set_value", new_callable=AsyncMock) as set_value:
            token = await TokenUtil.generate_token(user_id=42)

        payload = jwt.decode(
            token, ServerConfig.secret_key, algorithms=["HS256"]
        )
        self.assertEqual(payload["user_id"], 42)
        self.assertIn("jti", payload)
        self.assertIn("iat", payload)
        self.assertIn("exp", payload)
        set_value.assert_awaited_once()
        self.assertEqual(set_value.await_args.kwargs["key"], TokenUtil.TOKEN_KEY + "42")

    async def test_get_user_id_requires_matching_redis_session(self) -> None:
        stored = {}

        async def set_value(key, value, ex=None):
            stored[key] = value

        async def get_value(key):
            return stored.get(key)

        with (
            patch.object(TokenUtil.redis_util, "set_value", side_effect=set_value),
            patch.object(TokenUtil.redis_util, "get_value", side_effect=get_value),
        ):
            token = await TokenUtil.generate_token(user_id=7)
            self.assertEqual(await TokenUtil.get_user_id(token), 7)
            self.assertEqual(await TokenUtil.get_user_id(f"Bearer {token}"), 7)
            # 新登录覆盖会话后旧 Token 失效
            await TokenUtil.generate_token(user_id=7)
            self.assertEqual(await TokenUtil.get_user_id(token), 0)

    async def test_expired_token_is_rejected(self) -> None:
        expired = jwt.encode(
            {
                "user_id": 1,
                "jti": "token-id",
                "iat": 1,
                "exp": 2,
            },
            ServerConfig.secret_key,
            algorithm="HS256",
        )
        with patch.object(
            TokenUtil.redis_util, "get_value", new_callable=AsyncMock, return_value="token-id"
        ):
            self.assertEqual(await TokenUtil.get_user_id(expired), 0)

    async def test_token_without_required_claims_is_rejected(self) -> None:
        minimal = jwt.encode(
            {"user_id": 1}, ServerConfig.secret_key, algorithm="HS256"
        )
        self.assertEqual(await TokenUtil.get_user_id(minimal), 0)

    def test_parse_authorization_header(self) -> None:
        self.assertEqual(TokenUtil.parse_authorization_header("Bearer abc"), "abc")
        self.assertEqual(TokenUtil.parse_authorization_header("bearer abc"), "abc")
        self.assertEqual(TokenUtil.parse_authorization_header("abc"), "abc")
        self.assertEqual(TokenUtil.parse_authorization_header(None), "")


if __name__ == "__main__":
    unittest.main()
