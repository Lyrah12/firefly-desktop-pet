"""Version transitions and optional read-only GitHub release checks."""
import json
import logging
from pathlib import Path
import re
import time

VERSION = "1.7.0"
REPOSITORY = "Lyrah12/firefly-desktop-pet"


def backup(pet, folder):
    s = pet.settings
    if s.value("appVersion")==VERSION:
        return True
    if s.contains("together") or s.contains("appVersion"):
        import archive
        from PySide6.QtCore import QSaveFile, QIODevice
        try:
            path = Path(folder)/"backups"
            path.mkdir(exist_ok=True,parents=True)
            payload = json.dumps(dict(version=1,options=dict(pet.options,size=pet.pet_size),
                                      journal=archive.collect(pet)),ensure_ascii=False).encode()
            target = QSaveFile(str(path/f"before-{VERSION}-{time.time_ns()}.json"))
            if (not target.open(QIODevice.OpenModeFlag.WriteOnly) or target.write(payload)!=len(payload)
                    or not target.commit()):
                raise OSError
        except (ValueError,KeyError,TypeError,OverflowError,RecursionError,OSError):
            logging.warning("Version backup failed")
            return False
    s.setValue("appVersion",VERSION)
    return True


def newer(tag):
    if not isinstance(tag,str) or not re.fullmatch(r"v?[0-9]{1,6}(\.[0-9]{1,6}){2}",tag):
        return False
    return tuple(map(int,tag.lstrip("v").split(".")))>tuple(map(int,VERSION.split(".")))


def check(pet):
    if not pet.options["updates"] or getattr(pet,"update_reply",None) is not None:
        return
    now = int(time.time())
    if 0<=now-pet.settings.value("updateChecked",0,type=int)<86400:
        return
    from PySide6.QtCore import QUrl
    from PySide6.QtNetwork import QNetworkAccessManager,QNetworkRequest,QNetworkReply
    if not hasattr(pet,"update_manager"):
        pet.update_manager = QNetworkAccessManager(pet)
    request = QNetworkRequest(QUrl(f"https://api.github.com/repos/{REPOSITORY}/releases/latest"))
    request.setRawHeader(b"User-Agent",b"FireflyDesktopPet")
    request.setTransferTimeout(10000)
    request.setAttribute(QNetworkRequest.Attribute.RedirectPolicyAttribute,
                         QNetworkRequest.RedirectPolicy.SameOriginRedirectPolicy)
    pet.settings.setValue("updateChecked",now)
    reply = pet.update_reply = pet.update_manager.get(request)

    def done():
        pet.update_reply = None
        reply.deleteLater()
        if not pet.options["updates"] or reply.error()!=QNetworkReply.NetworkError.NoError:
            return
        try:
            data = json.loads(bytes(reply.readAll()))
            tag = data.get("tag_name") if isinstance(data,dict) else None
            if newer(tag) and not data.get("prerelease") and not data.get("draft"):
                pet.latest_version = tag
                if pet.tray and not (pet.quiet or pet.busy or pet.concentrating):
                    pet.tray.showMessage("流萤",f"发现新版本 {tag}，可从使用指南前往 GitHub。")
        except (ValueError,RecursionError):
            pass
    reply.finished.connect(done)


def open_releases():
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QDesktopServices
    QDesktopServices.openUrl(QUrl(f"https://github.com/{REPOSITORY}/releases"))
