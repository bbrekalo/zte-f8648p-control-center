# SPDX-License-Identifier: GPL-3.0-only
from ipaddress import IPv4Network
from queue import Queue
from threading import Thread

from PyQt6.QtCore import QTimer
from PyQt6.QtNetwork import QNetworkInterface
from PyQt6.QtWidgets import (QCheckBox, QDialog, QFormLayout, QLabel, QLineEdit,
                             QPushButton, QVBoxLayout)
import monitor
import router_config as config


def adapters():
    for adapter in QNetworkInterface.allInterfaces():
        if not adapter.flags() & QNetworkInterface.InterfaceFlag.IsUp:
            continue
        for entry in adapter.addressEntries():
            if entry.ip().protocol().name=="IPv4Protocol" and entry.prefixLength()>0:
                yield IPv4Network((entry.ip().toString(),entry.prefixLength()),strict=False),adapter.humanReadableName()


class SignIn(QDialog):
    def __init__(self,reset=False):
        super().__init__()
        self.setWindowTitle(config.APP_NAME+'  •  Router sign-in')
        self.setMinimumWidth(440)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(26,24,26,24)
        layout.setSpacing(15)
        title = QLabel('Connect to your router')
        title.setObjectName('brand')
        layout.addWidget(title)
        layout.addWidget(QLabel('Local HTTP connection'))
        form = QFormLayout()
        self.ip,self.username,self.password = QLineEdit(),QLineEdit(),QLineEdit()
        self.ip.setPlaceholderText('Router IPv4 address')
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        for label,widget in [('Router IP',self.ip),('Username',self.username),('Password',self.password)]:
            form.addRow(label,widget)
        layout.addLayout(form)
        self.remember = QCheckBox('Remember IP, username and password on this PC')
        layout.addWidget(self.remember)
        note = QLabel('Saved sign-ins are encrypted for your Windows account. '
                      'Leave unchecked to forget saved credentials after signing in.')
        note.setWordWrap(True)
        note.setObjectName('muted')
        layout.addWidget(note)
        self.message = QLabel()
        self.message.setWordWrap(True)
        layout.addWidget(self.message)
        self.connect_button = QPushButton('Sign in')
        self.connect_button.setDefault(True)
        self.connect_button.clicked.connect(self.submit)
        layout.addWidget(self.connect_button)
        self.result_queue = Queue()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.finish)
        self.session = None
        self.login = None
        try:
            saved = config.load()
        except (OSError,ValueError,TypeError):
            saved = None
            self.message.setText('Could not read the saved sign-in. Please sign in again.')
        if saved:
            self.ip.setText(saved.ip)
            self.username.setText(saved.username)
            self.remember.setChecked(True)
            if not reset:
                self.login = saved
                self.start()
            else:
                self.password.setFocus()
        elif config.LEGACY.exists():
            self.message.setText('Sign in once to replace the previous password-only file.')

    def submit(self):
        try:
            self.login = config.Login(self.ip.text().strip(),self.username.text().strip(),self.password.text())
        except ValueError as exc:
            self.message.setText(str(exc))
            return
        self.start()

    def start(self):
        self.message.setText('Connecting…')
        for widget in (self.ip,self.username,self.password,self.remember,self.connect_button):
            widget.setEnabled(False)
        def verify(login,queue):
            try:
                session = monitor.session(login)
                monitor.devices(session)
            except PermissionError:
                queue.put((None,'Router rejected the sign-in. Check your username and password.'))
            except Exception:
                queue.put((None,'Could not load router data. Check the IP, connection and firmware compatibility.'))
            else:
                queue.put((session,''))
        Thread(target=verify,args=(self.login,self.result_queue),daemon=True).start()
        self.timer.start(75)

    def finish(self):
        if self.result_queue.empty():
            return
        self.timer.stop()
        session,error = self.result_queue.get_nowait()
        if session:
            try:
                config.persist(self.login,self.remember.isChecked())
            except OSError:
                error = 'Unable to update saved sign-in. Check local file permissions.'
            else:
                config.configure(self.login,adapters())
                self.session = session
                self.password.clear()
                self.accept()
                return
        self.login = None
        self.message.setText(error)
        for widget in (self.ip,self.username,self.password,self.remember,self.connect_button):
            widget.setEnabled(True)
        self.password.clear()
        self.password.setFocus()

    def reject(self):
        self.timer.stop()
        self.password.clear()
        super().reject()
