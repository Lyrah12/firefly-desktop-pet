"""Action gallery and pointer-friendly radial menu."""
import math
import time
from PySide6.QtCore import Qt, QTimer, QSize
from PySide6.QtGui import QIcon, QColor, QPixmap, QPainter
from PySide6.QtWidgets import (QWidget, QPushButton, QVBoxLayout, QHBoxLayout, QLabel,
                               QListWidget, QListWidgetItem, QApplication)
from motion import SEQUENCES
from bond import UNLOCKS

INK = "#203e3b"
MINT = "#d2f1e8"
PAPER = "#f8fcfb"
ACCENT = "#216b60"
LINE = "#b7d5cf"
MENU = """
QMenu { background:%s; color:%s; border:1px solid %s; padding:5px; font:10pt "Microsoft YaHei UI"; }
QMenu::item { padding:6px 29px 6px 25px; border-radius:5px; }
QMenu::item:selected { background:%s; color:%s; }
QMenu::indicator { width:10px; height:10px; margin-left:9px; border-radius:5px; }
QMenu::indicator:checked { background:%s; border:1px solid %s; }
QMenu::indicator:unchecked { background:transparent; border:1px solid #8db1a9; }
QMenu::separator { height:1px; background:#d5e6e2; margin:5px 9px; }
""" % (PAPER, INK, LINE, MINT, INK, ACCENT, ACCENT)

NAMES = dict(zip(
    "pet sit_pet feed sit stand stretch sleep wake perch swing glow wave hair pout sulk reconcile photo wish full doze run land palm meteor sneak transform peek chin chase drag".split(),
    "摸摸头 坐着摸头 吃蛋糕 坐下 起身 伸懒腰 睡觉 叫醒 坐到边缘 晃晃腿 看萤火虫 挥手 整理头发 戳脸 闹别扭 和好 拍照 许愿 吃撑了 打瞌睡 小跑 落地 掌心萤火 仰望流星 偷吃蛋糕 点火变身 探头 趴在边缘 追萤火虫 被提起".split(), strict=True))

STYLE = """
QDialog, QWidget#gallery { background:%s; }
QWidget { color:%s; font: 10pt "Microsoft YaHei UI"; }
QLabel#title { font-size:16pt; font-weight:600; }
QLabel#note { color:#506d68; font-size:9pt; }
QTabWidget::pane, QListWidget { background:#fcfffe; border:1px solid #c9e4df; border-radius:12px; }
QTabBar::tab { padding:8px 16px; margin:2px; border-radius:8px; }
QTabBar::tab:selected, QListWidget::item:selected { background:#c1eee3; color:#164f48; }
QListWidget::item { padding:3px; border-radius:8px; }
QPushButton, QLineEdit, QSpinBox { background:white; border:1px solid #a8d6ce;
    border-radius:8px; padding:6px 10px; }
QSpinBox QLineEdit { border:none; padding:0px; background:transparent; }
QPushButton#step { background:#d9efe9; color:#105448; padding:0px; font: bold 15pt "Segoe UI"; }
QPushButton#step:hover { background:#b9e5da; }
QPushButton#step:pressed, QPushButton:checked { background:#216b60; color:white; }
QPushButton#step:disabled { background:#eef4f2; color:#79938d; border-color:#d9e6e3; }
QSpinBox:focus, QLineEdit:focus { border-color:#216b60; }
QPushButton:hover { background:#cef3e9; }
QPushButton#primary { background:#216b60; color:white; }
QPushButton#primary:hover { background:#328777; }
""" % (PAPER,INK)


def gallery(pet):
    page = QWidget()
    page.setObjectName("gallery")
    layout = QHBoxLayout(page)
    items = QListWidget()
    items.setIconSize(QSize(44, 44))
    items.setFixedWidth(192)
    layout.addWidget(items)
    right = QVBoxLayout()
    layout.addLayout(right, 1)
    image, hint = QLabel(), QLabel()
    for label in (image, hint):
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        right.addWidget(label)
    play = QPushButton("在桌面上播放")
    play.setObjectName("primary")
    right.addWidget(play)
    clips = dict(SEQUENCES, drag=SEQUENCES["lift"])
    for key, text in NAMES.items():
        pose = max(clips[key], key=lambda pair: pair[1])[0]
        item = QListWidgetItem(QIcon(pet.frames[pose][0]), text)
        item.setData(Qt.ItemDataRole.UserRole, key)
        items.addItem(item)

    def render():
        if not page.isVisible():
            return
        elapsed = (time.monotonic()-page.start) % page.duration
        for pose, seconds in clips[page.key]:
            if elapsed < seconds:
                break
            elapsed -= seconds
        pix, x, y, zoom = pet.frames[pose]
        canvas = QPixmap(270, 250)
        canvas.fill(Qt.GlobalColor.transparent)
        painter = QPainter(canvas)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.translate(135, 234)
        painter.scale(.44*zoom, .44*zoom)
        painter.drawPixmap(-x, -y, pix)
        painter.end()
        image.setPixmap(canvas)

    def select():
        page.key = items.currentItem().data(Qt.ItemDataRole.UserRole)
        page.start = time.monotonic()
        page.duration = sum(t for _,t in clips[page.key])+.45
        extra = next((f"陪伴 {s//60} 分钟后加入随机动作" for s,(key,_) in UNLOCKS.items()
                      if key == page.key and pet.bond.seconds < s), "关键帧预览")
        hint.setText(NAMES[page.key]+"  ·  "+extra)
        render()

    def perform():
        if not pet.isVisible():
            pet.restore()
        if page.key == "drag":
            pet.interact("lift")
        elif page.key == "peek":
            pet.peek_edge()
        elif page.key == "perch":
            pet.dock()
        elif page.key in ("stand","sit","wake","sit_pet"):
            pet.ledge = None
            pet.docked = False
            pet.keep_on_screen()
            pet.motion.rest = {"stand":"sit","sit":"stand","wake":"sleep","sit_pet":"sit"}[page.key]
            pet.interact(page.key)
        else:
            pet.interact(page.key)
    items.currentRowChanged.connect(select)
    items.setCurrentRow(0)
    play.clicked.connect(perform)
    timer = QTimer(page)
    timer.timeout.connect(render)
    page.showEvent = lambda event: timer.start(50)
    page.hideEvent = lambda event: timer.stop()
    return page


class Ring(QWidget):
    def __init__(self, pet, point):
        super().__init__(pet, Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setFixedSize(286,286)
        area = (QApplication.screenAt(point) or pet.screen()).availableGeometry()
        self.move(max(area.left(), min(point.x()-143,area.right()-285)),
                  max(area.top(), min(point.y()-143,area.bottom()-285)))
        actions = [("摸头","pet"),("喂食","feed"),("掌心","palm"),("流星","meteor"),
                   ("设置","settings"),("图鉴","gallery"),("叫醒" if pet.motion.rest == "sleep" else "睡觉",
                    "wake" if pet.motion.rest == "sleep" else "sleep"),("晃腿","swing")]
        for i,(label,key) in enumerate(actions):
            angle = i*math.pi/4
            button = QPushButton(label, self)
            button.setGeometry(111+round(105*math.sin(angle)),111-round(105*math.cos(angle)),64,64)
            button.setStyleSheet("QPushButton{border:1px solid %s;background:%s;color:%s;border-radius:32px;font:10pt 'Microsoft YaHei UI'} QPushButton:hover{background:%s}" % (LINE,PAPER,INK,MINT))
            button.clicked.connect(lambda _,k=key: self.choose(pet,k))
        close = QPushButton("×", self)
        close.setGeometry(116,116,54,54)
        close.setStyleSheet("background:%s;color:white;border-radius:27px;font-size:24px" % ACCENT)
        close.clicked.connect(self.close)

    def choose(self, pet, key):
        self.close()
        if key in ("settings", "gallery"):
            pet.open_panel(key == "gallery")
        else:
            pet.interact(key)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(217,244,239,222))
        p.drawEllipse(14,14,258,258)
        p.end()
