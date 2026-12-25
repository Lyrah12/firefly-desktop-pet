"""Explicit text-only DeepSeek chat. Credentials are separate from portable preferences."""
import ctypes as c
from ctypes import wintypes as w
import json
import re
import sys
import time
from PySide6.QtCore import Qt, QTimer, QUrl, QObject
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkRequest, QNetworkReply
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
                               QLineEdit, QPlainTextEdit, QComboBox, QMessageBox)
from panel import style

ENDPOINT = "https://api.deepseek.com/chat/completions"
MODELS = ("deepseek-v4-flash","deepseek-v4-pro")
SECRET = "private/deepseek"
PROMPT = ("你是桌面陪伴应用中的流萤。用温柔、自然、简洁的中文和用户聊天，尊重对方的感受。"
          "通常用一到三句纯文本回答，不加动作旁白。不要声称能看到屏幕、听见声音或操作电脑。"
          "不要要求用户提供密码、API Key 等秘密。")


class Blob(c.Structure):
    _fields_ = [("size", w.DWORD), ("data", c.c_void_p)]


def protect(data, decrypt=False):
    if sys.platform!="win32":
        raise OSError("Windows DPAPI required")
    buf = c.create_string_buffer(data)
    src = Blob(len(data),c.addressof(buf))
    out = Blob()
    fn = c.windll.crypt32.CryptUnprotectData if decrypt else c.windll.crypt32.CryptProtectData
    if not fn(c.byref(src),None,None,None,None,1,c.byref(out)):
        raise OSError("DPAPI failed")
    try:
        return c.string_at(out.data,out.size)
    finally:
        c.memset(out.data,0,out.size)
        c.windll.kernel32.LocalFree(c.c_void_p(out.data))


def credential(settings):
    encrypted = settings.value(SECRET,"")
    if not encrypted:
        return ""
    return protect(bytes.fromhex(encrypted),True).decode("ascii")


def store_key(settings,key):
    if key:
        if not re.fullmatch(r"sk-[a-zA-Z0-9_-]{12,240}",key):
            raise ValueError
        settings.setValue(SECRET,protect(key.encode("ascii")).hex())
    else:
        settings.remove(SECRET)
    settings.sync()
    if settings.status()!=settings.Status.NoError:
        raise OSError


def configure(pet,parent):
    d = QDialog(parent)
    d.setWindowTitle("智能对话 · DeepSeek")
    d.setMinimumWidth(390)
    layout = QVBoxLayout(d)
    note = QLabel("测试连接仅向 api.deepseek.com 查询模型列表。发送消息时会附带角色提示和最近 6 轮对话，按 DeepSeek 账户计费。密钥由 Windows 当前账户加密保存，不随档案导出。")
    note.setWordWrap(True)
    layout.addWidget(note)
    model = QComboBox()
    model.addItems(MODELS)
    model.setCurrentText(pet.chat.model())
    layout.addWidget(model)
    field = QLineEdit()
    field.setEchoMode(QLineEdit.EchoMode.Password)
    field.setPlaceholderText("已保存 · 留空保留，输入新密钥可替换" if pet.settings.contains(SECRET) else "粘贴 DeepSeek API Key")
    field.setMaxLength(256)
    layout.addWidget(field)
    line = QHBoxLayout()
    layout.addLayout(line)
    remove,save = QPushButton("删除密钥"),QPushButton("保存对话配置")
    remove.setEnabled(pet.settings.contains(SECRET))
    save.setObjectName("primary")
    save.setDefault(True)
    check = QPushButton("测试连接")
    check.setAutoDefault(False)
    line.addWidget(remove)
    line.addWidget(check)
    line.addWidget(save)
    result_label = QLabel()
    result_label.setObjectName("note")
    result_label.setWordWrap(True)
    layout.addWidget(result_label)
    pending = None

    def test_connection():
        nonlocal pending
        try:
            key = field.text().strip() or credential(pet.settings)
            if not re.fullmatch(r"sk-[a-zA-Z0-9_-]{12,240}",key):
                raise ValueError
        except (ValueError,TypeError,OSError):
            result_label.setText("请先输入有效密钥。")
            return
        request = authenticated_request("https://api.deepseek.com/models",key)
        request.setTransferTimeout(12000)
        pending = pet.chat.network.get(request)
        for widget in (check,model,field,remove,save):
            widget.setEnabled(False)
        result_label.setText("正在检查可用模型…")

        def finish():
            nonlocal pending
            reply,pending = pending,None
            reply.deleteLater()
            for widget in (check,model,field,save):
                widget.setEnabled(True)
            remove.setEnabled(pet.settings.contains(SECRET))
            code = reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
            if code==401:
                result_label.setText("密钥无效，请检查或重新创建。")
                return
            try:
                if code!=200 or reply.bytesAvailable()>262144:
                    raise ValueError
                available = {item["id"] for item in json.loads(bytes(reply.readAll()))["data"]}
                result_label.setText("连接成功，所选模型可用。" if model.currentText() in available else "已连接，账户未列出所选模型。")
            except (ValueError,TypeError,KeyError,RecursionError):
                result_label.setText("无法获取模型列表，请检查网络或稍后重试。")
        pending.finished.connect(finish)

    check.clicked.connect(test_connection)
    d.finished.connect(lambda *_:pending.abort() if pending is not None else None)

    def apply(clear=False):
        if clear and QMessageBox.question(d,"删除密钥","从本机删除密钥并清空本次对话？")!=QMessageBox.StandardButton.Yes:
            return
        key = field.text().strip()
        try:
            if clear or key:
                store_key(pet.settings,"" if clear else key)
            elif not pet.settings.contains(SECRET):
                raise ValueError
        except ValueError:
            QMessageBox.warning(d,"无法保存","请填写有效的 DeepSeek API Key。")
            return
        except OSError:
            QMessageBox.warning(d,"无法保存","Windows 本机加密或写入失败，请检查账户权限。")
            return
        field.clear()
        pet.settings.setValue("private/model",model.currentText())
        pet.chat.clear()
        d.accept()
    remove.clicked.connect(lambda:apply(True))
    save.clicked.connect(lambda:apply())
    result = d.exec()
    field.clear()
    d.deleteLater()
    return result


def authenticated_request(url,key):
    req = QNetworkRequest(QUrl(url))
    req.setAttribute(QNetworkRequest.Attribute.RedirectPolicyAttribute,QNetworkRequest.RedirectPolicy.ManualRedirectPolicy)
    req.setRawHeader(b"Authorization",b"Bearer "+key.encode("ascii"))
    return req


def decode_answer(data):
    reply = json.loads(data)["choices"][0]["message"]["content"]
    if not isinstance(reply,str) or not reply.strip():
        raise ValueError
    return reply.strip()[:4000]


class Chat(QObject):
    def __init__(self,pet):
        super().__init__(pet)
        self.pet = pet
        self.network = QNetworkAccessManager(self)
        self.history = []
        self.reply = self.window = None
        self.deadline = QTimer(self)
        self.deadline.setSingleShot(True)
        self.deadline.timeout.connect(lambda:self.cancel("等待超时，请重试。"))

    def model(self):
        value = self.pet.settings.value("private/model","")
        return value if value in MODELS else MODELS[0]

    def open(self):
        if not self.window:
            self.build()
        self.window.setStyleSheet(style(self.pet.options["theme"],self.pet.options["accent"],self.pet.options["custom_color"]))
        self.window.show()
        self.window.raise_()
        self.window.activateWindow()
        self.entry.setFocus()

    def build(self):
        d = self.window = QDialog(self.pet)
        d.setWindowTitle("和流萤聊聊 · DeepSeek")
        d.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint,True)
        d.resize(440,405)
        layout = QVBoxLayout(d)
        layout.setSpacing(10)
        head = QHBoxLayout()
        layout.addLayout(head)
        title = QLabel("和流萤聊聊")
        title.setObjectName("title")
        head.addWidget(title,1)
        for name,callback in (("清空",self.clear),("API 设置",lambda:configure(self.pet,d))):
            button = QPushButton(name)
            button.setAutoDefault(False)
            button.clicked.connect(callback)
            head.addWidget(button)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(400)
        self.log.setObjectName("conversation")
        self.log.setPlaceholderText("今天过得怎么样？\n\n只在本次运行中保留聊天。\n可在「API 设置」里更换模型或删除密钥。")
        layout.addWidget(self.log)
        self.status = QLabel()
        self.status.setWordWrap(True)
        self.status.setObjectName("note")
        layout.addWidget(self.status)
        row = QHBoxLayout()
        layout.addLayout(row)
        self.entry = QLineEdit()
        self.entry.setMaxLength(1500)
        self.entry.setPlaceholderText("输入消息，回车发送")
        row.addWidget(self.entry,1)
        self.send_button = QPushButton("发送")
        self.send_button.setAutoDefault(False)
        self.send_button.setObjectName("primary")
        row.addWidget(self.send_button)
        self.send_button.clicked.connect(self.send)
        self.entry.returnPressed.connect(self.send)
        d.finished.connect(lambda:self.cancel("已停止。"))
        self.ready()

    def ready(self,message=""):
        if self.window:
            self.entry.setEnabled(True)
            self.send_button.setText("发送")
            self.status.setText(message or (self.model()+" · 发送时联网，服务可能收费" if self.pet.settings.contains(SECRET)
                                          else "请点击「API 设置」配置 DeepSeek 密钥。"))
            self.entry.setFocus()

    def clear(self):
        self.cancel("")
        self.history.clear()
        if self.window:
            self.log.clear()
            self.entry.clear()
            self.ready()

    def cancel(self,message):
        if self.reply is not None:
            reply,self.reply = self.reply,None
            self.deadline.stop()
            reply.abort()
            self.ready(message)

    def send(self):
        if self.reply is not None:
            self.cancel("已停止，输入内容已保留。")
            return
        text = self.entry.text().strip()
        if not text:
            return
        if re.search(r"sk-[a-zA-Z0-9_-]{12,}",text):
            self.ready("检测到疑似密钥，未发送。请在「API 设置」中填写。")
            return
        try:
            key = credential(self.pet.settings)
        except (OSError,ValueError,TypeError):
            self.ready("无法解密，请重新配置密钥。")
            return
        if not key:
            configure(self.pet,self.window)
            self.entry.setText(text)
            self.ready()
            return
        user = {"role":"user","content":text}
        messages = [{"role":"system","content":PROMPT},*self.history,user]
        payload = json.dumps(dict(model=self.model(),messages=messages,max_tokens=512,stream=False,
                                  thinking={"type":"disabled"}),ensure_ascii=False).encode()
        req = authenticated_request(ENDPOINT,key)
        req.setRawHeader(b"Content-Type",b"application/json")
        req.setTransferTimeout(30000)
        self.entry.setEnabled(False)
        self.send_button.setText("停止")
        self.status.setText("正在等待流萤回复…")
        reply = self.reply = self.network.post(req,payload)
        reply.readyRead.connect(lambda:self.limit(reply))
        reply.finished.connect(lambda:self.finish(reply,user))
        self.deadline.start(45000)

    def limit(self,reply):
        if self.reply is reply and reply.bytesAvailable()>262144:
            self.cancel("回复过大，请缩短问题后重试。")

    def finish(self,reply,user):
        reply.deleteLater()
        if self.reply is not reply:
            return
        self.deadline.stop()
        self.reply = None
        code = reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
        if code!=200 or reply.error()!=QNetworkReply.NetworkError.NoError:
            self.ready({401:"密钥无效，请检查 API 设置。",402:"DeepSeek 账户余额不足。",
                        429:"请求频繁，请稍后重试。",400:"请求未被接受，请检查模型设置。"
                        }.get(code,"连接失败，请检查网络或稍后重试。"))
            return
        try:
            if reply.bytesAvailable()>262144:
                raise ValueError
            answer = decode_answer(bytes(reply.readAll()))
        except (KeyError,IndexError,ValueError,TypeError,RecursionError):
            self.ready("未收到有效回复，请重试。")
            return
        self.history = [*self.history,user,{"role":"assistant","content":answer}][-12:]
        self.log.appendPlainText("你\n"+user["content"]+"\n\n流萤\n"+answer+"\n")
        self.entry.clear()
        self.ready()
        p = self.pet
        if p.isVisible() and not (p.quiet or p.busy or p.concentrating or p.dragging):
            if p.sounds.voice.current is not None:
                p.sounds.voice.stop()
            line = " ".join(answer.split())
            p.message = line[:35]+"…" if len(line)>36 else line
            now = time.monotonic()
            p.message_until = now+max(4,len(p.message)*.16)
            mood = "好奇" if "？" in answer else "开心" if any(ch in answer for ch in "！~～") else "安心"
            p.habits.feel(mood,now,10)
            p.update()
