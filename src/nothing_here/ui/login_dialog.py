"""邮箱和密码登录。接口默认本机，域名以后改这一栏即可。"""

from __future__ import annotations

from PyQt6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QVBoxLayout,
)

from nothing_here.cloud.client import CloudError, default_cloud_api, login


class LoginDialog(QDialog):
    def __init__(self, api: str = "", email: str = "") -> None:
        super().__init__()
        self.setWindowTitle("登录")
        self._email = QLineEdit(email)
        self._email.setPlaceholderText("邮箱")
        self._password = QLineEdit()
        self._password.setEchoMode(QLineEdit.EchoMode.Password)
        self._password.setPlaceholderText("至少 8 个字符")
        self._api = QLineEdit(api or default_cloud_api())
        self._hint = QLabel("在官网注册。学习仍写本机。连不上时本机照常。")
        self._hint.setWordWrap(True)
        form = QFormLayout()
        form.addRow("邮箱", self._email)
        form.addRow("密码", self._password)
        form.addRow("接口", self._api)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._try_accept)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(self._hint)
        layout.addWidget(buttons)
        self._token = ""
        self._account = ""

    def token(self) -> str:
        return self._token

    def email(self) -> str:
        return self._account

    def api(self) -> str:
        return self._api.text().strip().rstrip("/")

    def _try_accept(self) -> None:
        email = self._email.text().strip()
        password = self._password.text()
        api = self.api()
        if not email or "@" not in email:
            self._hint.setText("邮箱无效。")
            return
        if len(password) < 8:
            self._hint.setText("密码至少 8 个字符。")
            return
        if not api:
            self._hint.setText("接口地址无效。")
            return
        try:
            data = login(api, email, password)
        except CloudError as exc:
            self._hint.setText(str(exc))
            return
        token = str(data.get("token") or "")
        if not token:
            self._hint.setText("登录失败。")
            return
        self._token = token
        self._account = str(data.get("email") or email).strip().lower()
        self.accept()
