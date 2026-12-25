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
                               QLineEdit, QPlainTextEdit, QMessageBox)
from panel import Choice, style
import chat_memory
from chat_stream import Answer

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
    note = QLabel("测试连接仅向 api.deepseek.com 查询模型列表。发送消息时会附带角色提示、对话偏好、选中的主动话题和最近 6 轮对话，按 DeepSeek 账户计费。密钥由 Windows 当前账户加密保存，不随档案导出。")
    note.setWordWrap(True)
    layout.addWidget(note)
    model = Choice()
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


class Chat(QObject):
    def __init__(self,pet):
        super().__init__(pet)
        self.pet = pet
        self.network = QNetworkAccessManager(self)
        self.history = []
        self.memory_error = False
        try:
            self.preferences = chat_memory.load(pet.settings)
        except (TypeError,ValueError,OSError,RecursionError):
            self.preferences = None
            self.memory_error = True
        self.stream = None
        self.last_bubble = None
        self.busy_until = 0
        self.last_active = time.monotonic()
        self.topic = ""
        self.retry = False
        self.reply = self.window = None
        self.deadline = QTimer(self)
        self.deadline.setSingleShot(True)
        self.deadline.timeout.connect(lambda:self.cancel("等待超时，请重试。",True))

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

    def invitation(self,topic):
        if self.reply is None and self.topic!=topic:
            self.topic = topic
            self.log.appendPlainText("流萤\n"+topic+"\n")

    def build(self):
        d = self.window = QDialog(self.pet)
        d.setWindowTitle("和流萤聊聊 · DeepSeek")
        d.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint,True)
        d.resize(478,456)
        layout = QVBoxLayout(d)
        layout.setSpacing(10)
        head = QHBoxLayout()
        layout.addLayout(head)
        title = QLabel("和流萤聊聊")
        title.setObjectName("title")
        head.addWidget(title,1)
        for name,callback in (("清空",self.clear),("记忆",lambda:chat_memory.edit(self,d)),("API 设置",lambda:configure(self.pet,d))):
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
        self.entry.textEdited.connect(self.edited)
        d.finished.connect(lambda:self.cancel("已停止。"))
        self.ready()

    def edited(self):
        if self.retry:
            self.ready()

    def ready(self,message="",retry=False):
        self.retry = retry
        if self.window:
            self.entry.setEnabled(True)
            self.send_button.setText("重试" if retry else "发送")
            if not message and self.memory_error:
                message = "记忆读取失败，未使用旧资料。请在「记忆」中重新设置。"
            elif not message and self.preferences and self.pet.settings.contains(SECRET):
                message = f"{self.model()} · 已附加对话偏好与 {len(self.preferences['notes'])} 条记忆 · 发送时联网"
            self.status.setText(message or (self.model()+" · 发送时联网，服务可能收费" if self.pet.settings.contains(SECRET)
                                          else "请点击「API 设置」配置 DeepSeek 密钥。"))
            self.entry.setFocus()

    def clear(self):
        self.cancel("")
        self.history.clear()
        self.topic = ""
        self.stream = None
        if self.last_bubble and self.pet.message==self.last_bubble:
            self.pet.message = ""
            self.pet.message_until = 0
        self.last_bubble = None
        self.busy_until = 0
        if self.window:
            self.log.clear()
            self.entry.clear()
            self.ready()

    def cancel(self,message,retry=False):
        if self.reply is not None:
            reply,self.reply = self.reply,None
            self.deadline.stop()
            reply.abort()
            self.rollback()
            self.ready(message,retry)

    def send(self):
        if self.reply is not None:
            self.cancel("已停止，输入内容已保留。")
            return
        text = self.entry.text().strip()
        if not text:
            return
        if chat_memory.SECRET_PATTERN.search(text):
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
        self.last_active = time.monotonic()
        context = self.history
        if self.topic:
            context = [*context,{"role":"assistant","content":self.topic}]
        messages = [{"role":"system","content":PROMPT+chat_memory.prompt(self.preferences)},*context,user]
        self.stream = Answer()
        self.before_send = self.log.toPlainText()
        self.log.appendPlainText("你\n"+text+"\n\n流萤")
        self.rendered = 0
        self.retry = False
        payload = json.dumps(dict(model=self.model(),messages=messages,max_tokens=512,stream=True,
                                  thinking={"type":"disabled"}),ensure_ascii=False).encode()
        req = authenticated_request(ENDPOINT,key)
        req.setRawHeader(b"Content-Type",b"application/json")
        req.setTransferTimeout(30000)
        self.entry.setEnabled(False)
        self.send_button.setText("停止")
        self.status.setText("正在等待流萤回复…")
        reply = self.reply = self.network.post(req,payload)
        reply.readyRead.connect(lambda:self.receive(reply))
        reply.finished.connect(lambda:self.finish(reply,user))
        self.deadline.start(45000)

    def rollback(self):
        if self.stream is not None:
            self.log.setPlainText(self.before_send)
            self.log.verticalScrollBar().setValue(self.log.verticalScrollBar().maximum())
        self.before_send = ""
        self.stream = None

    def receive(self,reply,final=False):
        if self.reply is not reply:
            return False
        try:
            if reply.bytesAvailable()>262144:
                raise ValueError
            if reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)!=200:
                return True
            self.stream.feed(bytes(reply.readAll()),final)
            delta = self.stream.text[self.rendered:]
            if delta:
                from PySide6.QtGui import QTextCursor
                bar = self.log.verticalScrollBar()
                follow = bar.value()>=bar.maximum()-6
                cursor = self.log.textCursor()
                cursor.movePosition(QTextCursor.MoveOperation.End)
                cursor.insertText(("" if self.rendered else "\n")+delta)
                self.rendered += len(delta)
                if follow:
                    bar.setValue(bar.maximum())
                self.status.setText("流萤正在回复…")
            return True
        except (KeyError,IndexError,TypeError,ValueError,RecursionError):
            self.cancel("回复格式异常或内容过大，请重试。",True)
            return False

    def finish(self,reply,user):
        reply.deleteLater()
        if self.reply is not reply:
            return
        self.deadline.stop()
        code = reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
        if code!=200 or reply.error()!=QNetworkReply.NetworkError.NoError:
            self.reply = None
            self.rollback()
            self.ready({401:"密钥无效，请检查 API 设置。",402:"DeepSeek 账户余额不足。",
                        429:"请求频繁，请稍后重试。",400:"请求未被接受，请检查模型设置。"
                        }.get(code,"连接失败，请检查网络或稍后重试。"),True)
            return
        if not self.receive(reply,True):
            return
        self.reply = None
        try:
            answer = self.stream.result()
        except ValueError:
            self.rollback()
            self.ready("回复中断或内容为空，请重试。",True)
            return
        truncated = self.stream.truncated
        self.history = [*self.history,user,{"role":"assistant","content":answer}][-12:]
        self.topic = ""
        self.before_send = ""
        self.stream = None
        self.log.appendPlainText("")
        self.entry.clear()
        self.ready("已达到单次回复上限，可发送「继续」。" if truncated else "")
        self.react(user["content"],answer,time.monotonic())

    def react(self,text,answer,now):
        p = self.pet
        self.busy_until = now+6
        if not p.isVisible() or p.quiet or p.busy or p.concentrating or p.dragging:
            return
        line = " ".join(answer.split())
        if p.sounds.voice.current is None and not p.focus_notice:
            self.last_bubble = line[:35]+"…" if len(line)>36 else line
            p.message = self.last_bubble
            p.message_until = now+max(4,len(p.message)*.16)
        mood,gesture = reaction(text,answer)
        if (p.options["chat_gestures"] and gesture and not p.motion.action and p.motion.rest=="stand"
                and not (p.ledge or p.hanging or p.peek_side or p.docked or p.travel or p.sounds.voice.current is not None)
                and p.press_pos is None and not p.options["reduce_motion"]):
            p.motion.play(gesture,now)
            if gesture=="chin":
                p.motion.queue.append("stand")
            p.next_idle = max(p.next_idle,now+10)
        p.habits.feel(mood,now,12)
        p.update()


def reaction(text,answer):
    # Local, finite choices only. Model output is never executed as a command.
    for words,mood,gesture in (
        (("难过","焦虑","压力","不开心","累了","失眠","担心","害怕","伤心"),"安心","chin"),
        (("你好","早安","早上好","晚上好","好久不见"),"开心","wave"),
        (("晚安","休息","困了"),"困倦","yawn"),
        (("喜欢你","可爱","谢谢你","夸夸"),"害羞","blush"),
        (("愿望","许愿","星星"),"期待","wish"),
        (("成功","开心","太好了","完成了"),"开心","wink")):
        if any(word in text for word in words):
            return mood,gesture
    if "？" in answer:
        return "好奇",None
    return ("开心" if any(ch in answer for ch in "！~～") else "安心"),None
