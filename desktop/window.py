"""Native desktop window, preference persistence and OS file dialogs."""
import logging
from pathlib import Path
import subprocess
import sys

from PySide6.QtCore import QTimer, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QIcon
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox,
                              QFileDialog, QFormLayout, QMainWindow, QMessageBox)
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile
from PySide6.QtWebEngineWidgets import QWebEngineView
from shiboken6 import delete


class MainWindow(QMainWindow):
    def __init__(self, session, app_dir, root):
        super().__init__()
        self.session = session
        self.setWindowTitle("Ton3K Standalone")
        self.setWindowIcon(QIcon(str(root/"rpi/ton3k.svg")))
        self.setStyleSheet("QMainWindow { background: #151517; }")
        self.resize(1280, 820)
        self.origin = QUrl(f"http://127.0.0.1:{session.server_port}/")
        self.profile = QWebEngineProfile("Ton3K", self)
        self.profile.setPersistentStoragePath(str(app_dir/"web"))
        self.profile.setCachePath(str(app_dir/"cache"))
        self.view = QWebEngineView(self)
        self.page = LocalPage(self, self.profile)
        self.page.setBackgroundColor(QColor("#151517"))
        self.view.setContentsMargins(0, 0, 0, 0)
        self.page.authenticationRequired.connect(self.authenticate)
        self.page.renderProcessTerminated.connect(
            lambda status, code: logging.error("Renderer stopped: %s (%s)", status, code))
        self.view.setPage(self.page)
        self.profile.downloadRequested.connect(self.save_download)
        self.setCentralWidget(self.view)
        library_menu = self.menuBar().addMenu("Library")
        library_action = library_menu.addAction("Choose folder…")
        library_action.triggered.connect(self.choose_library)
        library_menu.addAction("Open folder").triggered.connect(self.reveal_library)
        device_action = self.menuBar().addMenu("Audio").addAction("Audio devices…")
        device_action.triggered.connect(self.audio_settings)
        releases = self.menuBar().addMenu("Help").addAction("Ton3K releases")
        releases.triggered.connect(lambda: QDesktopServices.openUrl(
            QUrl("https://github.com/tinker-net/Ton3K/releases")))

    def is_local(self, url):
        return (url.scheme(), url.host(), url.port()) == (
            self.origin.scheme(), self.origin.host(), self.origin.port())

    def authenticate(self, url, auth):
        if self.is_local(url):
            auth.setUser(self.session.username)
            auth.setPassword(self.session.password)

    def save_download(self, download):
        target, _ = QFileDialog.getSaveFileName(
            self, "Save file", str(Path.home()/Path(download.suggestedFileName()).name))
        if not target:
            download.cancel()
            return
        path = Path(target)
        download.setDownloadDirectory(str(path.parent))
        download.setDownloadFileName(path.name)
        download.accept()

    def reveal_library(self):
        folder = self.session.controller.library
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder))):
            QMessageBox.warning(self, "Library", f"Could not open {folder}")

    def choose_library(self):
        controller = self.session.controller
        folder = QFileDialog.getExistingDirectory(self, "Choose library folder", str(controller.library))
        if not folder:
            return
        try:
            with controller.lock:
                controller.select_library(folder)
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, "Library", str(error))
            return
        self.view.reload()

    def audio_settings(self):
        controller = self.session.controller
        try:
            devices = controller.devices()
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            QMessageBox.warning(self, "Audio devices", str(error))
            return
        dialog = QDialog(self)
        dialog.setWindowTitle("Audio devices")
        layout = QFormLayout(dialog)
        input_device = QComboBox()
        input_device.addItem("System default", "default")
        output_device = None
        if sys.platform.startswith("linux"):
            for device in devices:
                if device["id"] != "default":
                    input_device.addItem(device["name"], device["id"])
            selected = controller.args.device
            layout.addRow("Duplex device", input_device)
        else:
            output_device = QComboBox()
            output_device.addItem("System default", "default")
            for device in devices:
                label = f'{device["name"]} ({device["host"]})'
                if device["inputs"]:
                    input_device.addItem(label, device["id"])
                if device["outputs"]:
                    output_device.addItem(label, device["id"])
            selected, _, output = controller.args.device.partition(":")
            output_device.setCurrentIndex(max(0, output_device.findData(output)))
            layout.addRow("Input", input_device)
            layout.addRow("Output", output_device)
        input_device.setCurrentIndex(max(0, input_device.findData(selected)))
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok |
                                   QDialogButtonBox.StandardButton.Cancel, dialog)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addRow(buttons)
        if not dialog.exec():
            return
        requested = input_device.currentData()
        if output_device is not None and (requested != "default" or output_device.currentData() != "default"):
            requested += ":" + output_device.currentData()
        try:
            with controller.lock:
                controller.change_device(requested)
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            QMessageBox.warning(self, "Audio devices", str(error))


class LocalPage(QWebEnginePage):
    def __init__(self, window, profile):
        super().__init__(profile, window)
        self.window = window

    def acceptNavigationRequest(self, url, kind, is_main):
        if is_main and url.path() == "/desktop/choose-library" and self.window.is_local(url) and self.window.is_local(self.url()):
            QTimer.singleShot(0, self.window.choose_library)
            return False
        if is_main and url.path() == "/desktop/reveal-library" and self.window.is_local(url) and self.window.is_local(self.url()):
            QTimer.singleShot(0, self.window.reveal_library)
            return False
        if self.window.is_local(url) or url.scheme() == "about":
            return True
        if is_main and url.scheme() in ("https", "http"):
            QDesktopServices.openUrl(url)
        return False

    def javaScriptConsoleMessage(self, level, message, line, source):
        if level == self.JavaScriptConsoleMessageLevel.ErrorMessageLevel:
            logging.error("Web view: %s (line %s)", message, line)

    def createWindow(self, _kind):
        return LocalPage(self.window, self.profile())

    def chooseFiles(self, mode, _old_files, mime_types):
        if not self.window.is_local(self.url()):
            return []
        if mode == self.FileSelectionMode.FileSelectUploadFolder:
            path = QFileDialog.getExistingDirectory(self.window, "Choose folder")
            return [path] if path else []
        patterns = ["*"+value for value in mime_types if value.startswith(".")]
        filters = "Supported files ("+" ".join(patterns)+");;All files (*)" if patterns else "All files (*)"
        if mode == self.FileSelectionMode.FileSelectOpenMultiple:
            files, _ = QFileDialog.getOpenFileNames(self.window, "Choose files", filter=filters)
            return files
        path, _ = QFileDialog.getOpenFileName(self.window, "Choose file", filter=filters)
        return [path] if path else []


def run(app, session, app_dir, root, smoke):
    window = MainWindow(session, app_dir, root)
    if smoke:
        def ready(ok):
            logging.info("Web view reported loadFinished=%s", ok)
            if not ok:
                app.exit(1)
                return
            window.page.runJavaScript(
                "Boolean(document.querySelector('#practiceOpen') && document.querySelector('#scoreLibrary'))",
                lambda result: app.exit(0 if result else 1))
        window.view.loadFinished.connect(ready)
        QTimer.singleShot(30_000, lambda: app.exit(1))
    window.view.load(window.origin)
    window.show()
    try:
        return app.exec()
    finally:
        window.view.stop()
        delete(window.view)
        for page in window.findChildren(QWebEnginePage):
            delete(page)
        delete(window.profile)
        delete(window)
