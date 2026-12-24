"""用户接口测试：只挂载目标路由，避免依赖生产中间件和外部服务。"""

import unittest
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from application.dependency.AuthDependency import get_current_user, verify_token
from application.service.user.Controller import router
from application.service.user import Logic
from application.service.user.Entity import UserAdd, UserLogin
from application.service.user.Util import verify_password
from application.service.user.Model import UserModel
from application.initial.BaseEnum import StatusCodeEnum
from application.exception.BasicException import BasicException


class UserControllerTest(unittest.TestCase):
    """验证用户接口的参数和统一响应。"""

    def setUp(self) -> None:
        self.test_app = FastAPI()
        self.test_app.include_router(router)
        self.client = TestClient(self.test_app)
        self.addCleanup(self.client.close)

    def test_user_list_route_is_absent(self) -> None:
        """不再提供获取所有用户信息的接口。"""
        response = self.client.get("/user/all")
        self.assertEqual(response.status_code, 404)

    def test_profile_returns_current_user(self) -> None:
        """资料接口从鉴权依赖获取用户，不接受用户 ID。"""
        now = datetime(2026, 1, 1)
        user_data = {
            "id": 42,
            "username": "tester",
            "nickname": "测试用户",
            "password": "hashed-password",
            "avatar": "https://example.com/avatar.png",
            "intro": "个人简介",
            "is_disabled": False,
            "create_datetime": now,
            "update_datetime": now,
        }
        self.test_app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
            to_dict=lambda: user_data
        )

        response = self.client.get("/user/profile")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["data"]["id"], 42)
        self.assertEqual(response.json()["data"]["username"], "tester")
        self.assertNotIn("password", response.json()["data"])

    def test_profile_requires_login(self) -> None:
        """未登录不能获取用户资料。"""
        response = self.client.get("/user/profile")
        self.assertEqual(response.status_code, 422)

    def test_old_user_info_route_is_absent(self) -> None:
        """旧的按 ID 查询接口已移除。"""
        response = self.client.get("/user/info/42")
        self.assertEqual(response.status_code, 404)

    def test_register(self) -> None:
        """注册接口调用业务逻辑并返回成功响应。"""
        with patch(
            "application.service.user.Logic.register", new_callable=AsyncMock
        ) as register:
            response = self.client.post(
                "/user/register",
                json={"username": "tester", "nickname": "测试用户", "password": "abc123"},
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"code": 2000, "data": None, "message": "ok"})
        register.assert_awaited_once()
        self.assertEqual(register.await_args.kwargs["user_add"].username, "tester")
        self.assertEqual(register.await_args.kwargs["user_add"].nickname, "测试用户")

    def test_register_rejects_invalid_nickname(self) -> None:
        """无效入参在进入业务逻辑前被拒绝。"""
        with patch(
            "application.service.user.Logic.register", new_callable=AsyncMock
        ) as register:
            response = self.client.post(
                "/user/register",
                json={"username": "tester", "nickname": "x", "password": "abc123"},
            )

        self.assertEqual(response.status_code, 422)
        register.assert_not_awaited()

    def test_logout_clears_current_session(self) -> None:
        """退出登录清除当前用户会话。"""
        self.test_app.dependency_overrides[verify_token] = lambda: 42
        with patch(
            "application.service.user.Controller.clear_token",
            new_callable=AsyncMock,
        ) as clear_token:
            response = self.client.post("/user/logout")

        self.assertEqual(response.status_code, 200)
        clear_token.assert_awaited_once_with(user_id=42)

    def test_register_requires_username(self) -> None:
        """注册必须提供用户名。"""
        with patch(
            "application.service.user.Logic.register", new_callable=AsyncMock
        ) as register:
            response = self.client.post(
                "/user/register", json={"nickname": "测试用户", "password": "abc123"}
            )

        self.assertEqual(response.status_code, 422)
        register.assert_not_awaited()

    def test_login_with_username_and_password(self) -> None:
        """登录仅使用用户名和密码。"""
        with patch(
            "application.service.user.Logic.login",
            new_callable=AsyncMock,
            return_value="test-token",
        ) as login:
            response = self.client.post(
                "/user/login", json={"username": "tester", "password": "abc123"}
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["data"], "test-token")
        login.assert_awaited_once()
        self.assertEqual(login.await_args.kwargs["user_login"].username, "tester")

    def test_register_rejects_removed_fields(self) -> None:
        """旧的邮箱、手机号和验证码不再是注册入参。"""
        with patch(
            "application.service.user.Logic.register", new_callable=AsyncMock
        ) as register:
            response = self.client.post(
                "/user/register",
                json={
                    "username": "tester",
                    "nickname": "测试用户",
                    "password": "abc123",
                    "email": "test@example.com",
                },
            )

        self.assertEqual(response.status_code, 422)
        register.assert_not_awaited()

    def test_login_rejects_removed_login_type(self) -> None:
        """登录不再接受邮箱或手机登录方式。"""
        with patch(
            "application.service.user.Logic.login", new_callable=AsyncMock
        ) as login:
            response = self.client.post(
                "/user/login",
                json={"username": "tester", "password": "abc123", "login_type": "email"},
            )

        self.assertEqual(response.status_code, 422)
        login.assert_not_awaited()


class UserLogicTest(unittest.IsolatedAsyncioTestCase):
    """验证精简后的用户资料在业务层的读写行为。"""

    def test_model_retains_permission_fields(self) -> None:
        """模型只保留基本资料、权限标记和通用字段。"""
        self.assertEqual(set(UserModel._meta.fields_map), {
            "id", "create_datetime", "update_datetime", "username", "avatar",
            "nickname", "password", "intro", "is_disabled", "is_employee", "is_superuser",
        })

    async def test_register_saves_only_current_fields(self) -> None:
        """注册保存用户名、昵称、密码以及提交的可选资料。"""
        user_add = UserAdd(
            username="tester",
            nickname="测试用户",
            password="abc123",
            avatar="https://example.com/avatar.png",
            intro="个人简介",
        )
        with (
            patch("application.service.user.Logic.UserModel.exists", new_callable=AsyncMock, return_value=False) as exists,
            patch("application.service.user.Logic.UserModel.create", new_callable=AsyncMock, return_value=object()) as create,
        ):
            await Logic.register(user_add)

        exists.assert_awaited_once_with(username="tester")
        create.assert_awaited_once()
        stored = create.await_args.kwargs
        self.assertEqual(stored["username"], "tester")
        self.assertEqual(stored["nickname"], "测试用户")
        self.assertEqual(stored["avatar"], "https://example.com/avatar.png")
        self.assertEqual(stored["intro"], "个人简介")
        self.assertTrue(verify_password("abc123", stored["password"]))
        self.assertNotEqual(stored["password"], "abc123")
        self.assertEqual(user_add.password, "abc123")

    async def test_register_rejects_duplicate_username(self) -> None:
        """用户名重复时不创建用户。"""
        user_add = UserAdd(username="tester", nickname="测试用户", password="abc123")
        with (
            patch("application.service.user.Logic.UserModel.exists", new_callable=AsyncMock, return_value=True),
            patch("application.service.user.Logic.UserModel.create", new_callable=AsyncMock) as create,
        ):
            with self.assertRaises(BasicException) as error:
                await Logic.register(user_add)

        self.assertEqual(error.exception.status_code, StatusCodeEnum.ALREADY_EXIST_ERROR)
        create.assert_not_awaited()

    async def test_login_queries_username_only(self) -> None:
        """使用用户名检索并核对密码后生成 Token。"""
        user_login = UserLogin(username="tester", password="abc123")
        user_model = SimpleNamespace(
            id=42, password=Logic.encode_password("abc123"), is_disabled=False
        )
        with (
            patch("application.service.user.Logic.UserModel.filter") as filter_user,
            patch("application.service.user.Logic.generate_token", new_callable=AsyncMock, return_value="test-token") as token,
            patch("application.service.user.Logic.redis_util") as redis_util,
        ):
            redis_util.get_value = AsyncMock(return_value=None)
            redis_util.delete_by_key = AsyncMock()
            filter_user.return_value.first = AsyncMock(return_value=user_model)
            result = await Logic.login(user_login)

        self.assertEqual(result, "test-token")
        filter_user.assert_called_once_with(username="tester")
        token.assert_awaited_once_with(user_id=42)
        redis_util.delete_by_key.assert_awaited_once()
        self.assertEqual(user_login.password, "abc123")

    async def test_login_uses_same_error_for_unknown_user_and_wrong_password(self) -> None:
        """用户名不存在与密码错误返回相同提示，避免枚举用户。"""
        with (
            patch("application.service.user.Logic.UserModel.filter") as filter_user,
            patch("application.service.user.Logic.redis_util") as redis_util,
        ):
            redis_util.get_value = AsyncMock(return_value=None)
            redis_util.increase_value = AsyncMock(return_value=1)
            filter_user.return_value.first = AsyncMock(return_value=None)
            with self.assertRaises(BasicException) as unknown_error:
                await Logic.login(UserLogin(username="ghost", password="abc123"))

        self.assertEqual(unknown_error.exception.status_code, StatusCodeEnum.PASSWORD_ERROR)
        redis_util.increase_value.assert_awaited_once()

        user_model = SimpleNamespace(
            id=42, password=Logic.encode_password("other123"), is_disabled=False
        )
        with (
            patch("application.service.user.Logic.UserModel.filter") as filter_user,
            patch("application.service.user.Logic.redis_util") as redis_util,
        ):
            redis_util.get_value = AsyncMock(return_value=None)
            redis_util.increase_value = AsyncMock(return_value=1)
            filter_user.return_value.first = AsyncMock(return_value=user_model)
            with self.assertRaises(BasicException) as wrong_error:
                await Logic.login(UserLogin(username="tester", password="abc123"))

        self.assertEqual(wrong_error.exception.status_code, StatusCodeEnum.PASSWORD_ERROR)

    async def test_login_rejects_disabled_user_after_password_check(self) -> None:
        """禁用用户密码正确时拒绝登录。"""
        user_model = SimpleNamespace(
            id=42, password=Logic.encode_password("abc123"), is_disabled=True
        )
        with (
            patch("application.service.user.Logic.UserModel.filter") as filter_user,
            patch("application.service.user.Logic.redis_util") as redis_util,
            patch("application.service.user.Logic.generate_token", new_callable=AsyncMock) as token,
        ):
            redis_util.get_value = AsyncMock(return_value=None)
            filter_user.return_value.first = AsyncMock(return_value=user_model)
            with self.assertRaises(BasicException) as error:
                await Logic.login(UserLogin(username="tester", password="abc123"))

        self.assertEqual(error.exception.status_code, StatusCodeEnum.USER_DISABLED)
        token.assert_not_awaited()

    async def test_login_locks_after_repeated_failures(self) -> None:
        """连续失败达到上限后直接拒绝，不再查询用户。"""
        with (
            patch("application.service.user.Logic.UserModel.filter") as filter_user,
            patch("application.service.user.Logic.redis_util") as redis_util,
        ):
            redis_util.get_value = AsyncMock(return_value="5")
            with self.assertRaises(BasicException) as error:
                await Logic.login(UserLogin(username="tester", password="abc123"))

        self.assertEqual(error.exception.status_code, StatusCodeEnum.LOGIN_TOO_MANY_ERROR)
        filter_user.assert_not_called()

if __name__ == "__main__":
    unittest.main()
