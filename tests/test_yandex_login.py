import unittest
from unittest.mock import Mock, patch

from yandex_music.exceptions import DeviceAuthError, NetworkError

from ym2sp.gui import Api


class YandexLoginTests(unittest.TestCase):
    def setUp(self):
        self.api = Api()
        self.api._emit = Mock()
        factory = patch("ym2sp.gui.Client")
        self.auth = factory.start().return_value.device_auth
        self.addCleanup(factory.stop)

    def test_only_user_code_is_sent_before_confirmation(self):
        def confirm(on_code, **kwargs):
            on_code(Mock(user_code="12345678", device_code="private", expires_in=300))
            return Mock(access_token="token", refresh_token="private")

        self.auth.side_effect = confirm
        with patch("ym2sp.gui.save_credentials") as save:
            self.assertEqual(self.api.login_yandex(1), {"ok": True, "token": "token"})
            save.assert_not_called()
        self.api._emit.assert_called_once_with("yandex_code", attempt=1, code="12345678", expires=300)

    def test_cancel_ignores_late_code_and_token(self):
        def cancel(on_code, should_cancel, **kwargs):
            self.api.cancel_yandex_login(1)
            self.assertTrue(should_cancel())
            on_code(Mock())
            return Mock(access_token="late")

        self.auth.side_effect = cancel
        self.assertEqual(self.api.login_yandex(1), {"ok": False})
        self.api._emit.assert_not_called()
        self.assertFalse(self.api._cancel.is_set())

    def test_errors_allow_retry_and_do_not_leak_response(self):
        for exc in (DeviceAuthError("access_denied private"), DeviceAuthError("expired_token private"),
                    NetworkError("private")):
            self.auth.side_effect = exc
            result = self.api.login_yandex(1)
            self.assertFalse(result["ok"])
            self.assertNotIn("private", result["error"])
        self.auth.side_effect = None
        self.auth.return_value.access_token = "new"
        self.assertEqual(self.api.login_yandex(2)["token"], "new")

    @patch("ym2sp.gui.webbrowser.open")
    def test_only_device_page_allowed_on_ya_ru(self, browser):
        self.assertFalse(self.api.open_url("https://ya.ru/device/other")["ok"])
        self.assertTrue(self.api.open_url("https://ya.ru/device")["ok"])
        browser.assert_called_once_with("https://ya.ru/device")
