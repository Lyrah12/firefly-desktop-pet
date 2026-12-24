"""Action gallery and pointer-friendly radial menu."""
import math
import time
from PySide6.QtCore import Qt, QTimer, QSize
from PySide6.QtGui import QIcon, QColor, QPixmap, QPainter
from PySide6.QtWidgets import (QWidget, QPushButton, QVBoxLayout, QHBoxLayout, QLabel,
                               QListWidget, QListWidgetItem, QApplication)
from motion import SEQUENCES, EXTRAS, Motion
from bond import UNLOCKS
from PySide6.QtCore import QRectF, QVariantAnimation, QEasingCurve
from PySide6.QtGui import QPen, QRadialGradient
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QComboBox, QListView, QGraphicsDropShadowEffect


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

NAMES.update({key:entry[0] for key,entry in EXTRAS.items()})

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


PATHS = {
    "日常":"M3 11L12 3L21 11V21H15V14H9V21H3Z",
    "动作":"M3 13H7L10 4L14 20L17 11H21",
    "记忆与提醒":"M5 16V10A7 7 0 0 1 19 10V16L21 18H3L5 16M10 21H14",
    "动作图鉴":"M3 4H10V11H3ZM14 4H21V11H14ZM3 15H10V21H3ZM14 15H21V21H14Z",
    "外观":"M12 21A9 9 0 1 1 21 12Q21 16 16 15T14 21ZM7 10H8M11 7H12M16 9H17",
    "陪伴档案":"M3 5Q8 3 12 6Q16 3 21 5V20Q16 18 12 21Q8 18 3 20ZM12 6V21",
    "互动偏好":"M3 6H8M12 6H21M3 17H13M17 17H21M8 4H12V8H8ZM13 15H17V19H13Z",
    "pet":"M12 21L4 13C-2 6 7 1 12 7C17 1 26 6 20 13Z",
    "feed":"M3 11L15 5L21 11V20H3ZM3 11H21M3 15Q6 18 9 15T15 15T21 15",
    "palm":"M12 2L14 9L21 11L14 13L12 20L10 13L3 11L10 9ZM19 3V6M18 5H21",
    "meteor":"M2 14L13 3M7 16L18 5M5 21L11 15M17 11L19 15L23 16L19 18L17 22L15 18L11 16L15 15Z",
    "sleep":"M19 16A9 9 0 0 1 8 4A9 9 0 1 0 19 16ZM15 4H20L15 9H20",
    "swing":"M3 3H21M6 3L4 17Q12 21 20 17L18 3M4 17H20",
}
PATHS.update(settings=PATHS["互动偏好"], gallery=PATHS["动作图鉴"])


def symbol(name, color="#287c70"):
    path = PATHS.get(name, PATHS["palm"])
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="{path}" fill="none" stroke="{color}" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/></svg>'
    pix = QPixmap(64,64)
    pix.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pix)
    QSvgRenderer(svg.encode()).render(painter)
    painter.end()
    return QIcon(pix)


def dark(theme):
    return theme == 2 or (theme == 0 and QApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark)


def style(theme):
    css = STYLE + """
    QWidget#card, QTabWidget::pane, QListWidget, QComboBox, QScrollArea {
        background:#ffffff; border:1px solid #d9eae6; border-radius:14px; }
    QDialog {background:#edf6f4;}
    QWidget#gallery, QWidget#inner {background:transparent;}
    QPushButton#nav {text-align:left; padding:12px; border:none; background:transparent;}
    QPushButton#nav:hover, QListWidget::item:hover {background:#e0f4ee;}
    QPushButton#nav:checked {background:#c1eee3; color:#164f48; font-weight:bold;}
    QPushButton:checked:hover {background:#216b60; color:white;}
    QCalendarWidget QWidget#qt_calendar_navigationbar {background:#216b60; border-radius:6px;}
    QCalendarWidget QToolButton {color:white; background:transparent; padding:5px;}
    QCalendarWidget QToolButton:hover {background:#328777;}
    QCalendarWidget QAbstractItemView {background:#ffffff; alternate-background-color:#f1f8f6;
        selection-background-color:#216b60; selection-color:white; outline:none;}
    QCalendarWidget QMenu {background:#ffffff;}
    QComboBox {padding:6px 10px; border-radius:8px;}
    QComboBox::drop-down {border:none; width:24px;}
    QComboBox::down-arrow {image:none; width:0; height:0;}
    QPushButton:disabled {color:#809795;}
    QProgressBar {border:0; background:#d9eae6; border-radius:7px; text-align:center; min-height:20px;}
    QProgressBar::chunk {background:#38a28e; border-radius:7px;}
    QComboBox QAbstractItemView {background:#ffffff; selection-background-color:#216b60; selection-color:white;}
    QCheckBox {spacing:12px; padding:4px;}
    QSlider::groove:horizontal {height:5px; border-radius:2px; background:#d9eae6;}
    QSlider::sub-page:horizontal {background:#38a28e; border-radius:2px;}
    QSlider::handle:horizontal {background:#216b60; width:14px; margin:-5px 0; border-radius:7px;}
    QScrollBar:vertical {background:transparent; width:9px; margin:3px 0;}
    QScrollBar::handle:vertical {background:#a8d6ce; border-radius:4px; min-height:30px;}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {height:0;}
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {background:transparent;}
    QListWidget::item {background:#f1f8f6; padding:4px;}
    QListWidget::item:selected {background:#c1eee3; color:#164f48;}
    QLabel#stat {font-size:13pt; font-weight:bold; color:#216b60;}
    """
    if dark(theme):
        for old,new in [("background:white","background:#203e49"), ("#edf6f4","#112632"),
                        ("#203e3b","#e1f5ef"), ("#506d68","#a4c8c4"), ("#ffffff","#193440"),
                        ("#f1f8f6","#203e49"), ("#d9eae6","#32535e"), ("#a8d6ce","#50777a"),
                        ("#fcfffe","#193440"), ("#e0f4ee","#365862"), ("#cef3e9","#365862"),
                        ("#c9e4df","#32535e"), ("#d9efe9","#b9e5da"), ("color:#216b60;","color:#75dfc8;")]:
            css = css.replace(old,new)
    return css


CATEGORIES = {"日常":"sit stand stretch sleep wake perch swing doze run land chin",
              "互动":"pet sit_pet feed wave photo drag chase peek",
              "心情":"hair pout sulk reconcile full sneak",
              "星光":"glow wish palm meteor transform"}
TRIGGERS = {"pet":"单击头部", "sit_pet":"坐下后摸头", "pout":"站立时点脸颊", "sulk":"连续戳脸三次",
            "reconcile":"闹别扭时摸头", "full":"短时间内连续喂食三次", "perch":"拖到底部松手",
            "drag":"按住并拖动", "land":"拖动后松手", "wake":"睡着时摸头",
            "chase":"开启随机移动后偶遇", "peek":"位置与显示 → 探头", "sleep":"日常动作 → 睡觉"}


CATEGORIES.update({"生活":"yawn eyes dress nap drink share snacks",
                   "表情":"wink blush jealous spy sad",
                   "奇遇":"fireflies stars hang climb stepout"})
TRIGGERS.update({key:entry[1] for key,entry in EXTRAS.items()})


class Choice(QComboBox):
    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor("#469d8c"),1.7))
        x, y = self.width()-14, self.height()//2
        painter.drawLine(x-4,y-2,x,y+2)
        painter.drawLine(x,y+2,x+4,y-2)
        painter.end()

    def wheelEvent(self, event):
        if self.view().isVisible():
            super().wheelEvent(event)
        else:
            event.ignore()


def gallery(pet):
    page = QWidget()
    page.setObjectName("gallery")
    layout = QHBoxLayout(page)
    items = QListWidget()
    items.setViewMode(QListView.ViewMode.IconMode)
    items.setMovement(QListView.Movement.Static)
    items.setResizeMode(QListView.ResizeMode.Adjust)
    items.setIconSize(QSize(64,64))
    items.setSpacing(4)
    items.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    items.setMinimumWidth(238)
    left = QVBoxLayout()
    category = Choice()
    category.addItems(["全部动作", "我的收藏", *CATEGORIES])
    left.addWidget(category)
    left.addWidget(items)
    layout.addLayout(left, 55)
    favorites = set(pet.options["favorites"].split())
    right = QVBoxLayout()
    layout.addLayout(right, 45)
    image, hint = QLabel(), QLabel()
    for label in (image, hint):
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        right.addWidget(label)
    hint.setWordWrap(True)
    favorite = QPushButton("☆  加入收藏")
    right.addWidget(favorite)
    play = QPushButton("在桌面上播放")
    play.setObjectName("primary")
    right.addWidget(play)
    right.setStretch(0, 1)
    right.setSpacing(12)
    clips = dict(SEQUENCES, drag=SEQUENCES["lift"])
    for key, text in NAMES.items():
        pose = max(clips[key], key=lambda pair: pair[1])[0]
        icon = pet.frames[pose][0]
        if key in EXTRAS:
            import details
            thumb = icon.copy()
            painter = QPainter(thumb)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            details.accessories(painter,QRectF(thumb.rect()),pose,key,.5,0)
            painter.end()
            icon = thumb.scaledToHeight(156,Qt.TransformationMode.SmoothTransformation)
        item = QListWidgetItem(QIcon(icon), text)
        item.setSizeHint(QSize(98,104))
        item.setData(Qt.ItemDataRole.UserRole, key)
        items.addItem(item)

    def render():
        if not page.isVisible() or image.isHidden():
            return
        elapsed = (time.monotonic()-page.start) % page.duration
        if elapsed < page.previous_time:
            page.timeline = Motion.preview(page.key)
        page.previous_time = elapsed
        pose, phase = page.timeline.sample(elapsed)
        ratio = page.devicePixelRatioF()
        canvas = QPixmap(round(246*ratio), round(248*ratio))
        canvas.setDevicePixelRatio(ratio)
        canvas.fill(Qt.GlobalColor.transparent)
        painter = QPainter(canvas)
        painter.setRenderHints(QPainter.RenderHint.SmoothPixmapTransform | QPainter.RenderHint.Antialiasing)
        painter.translate(123, 228)
        ratio = page.scale * 480 / pet.pet_size
        painter.scale(ratio,ratio)
        painter.translate(-pet.width()/2,-pet.height()+20)
        pet.draw_character(painter, time.monotonic(), pose, phase, page.timeline.action, True)
        painter.end()
        image.setPixmap(canvas)

    def select():
        page.key = items.currentItem().data(Qt.ItemDataRole.UserRole)
        page.start = time.monotonic()
        page.timeline = Motion.preview(page.key)
        page.previous_time = 0
        page.duration = sum(t for _,t in page.timeline.sequence)+.45
        # Fit the entire sequence once. A separate fit per frame makes the
        # character change size as an arm extends or the body turns.
        page.scale = .37 if page.key in ("hang","climb") else .42
        for key,_ in [*page.timeline.sequence,(page.timeline.rest,0)]:
            pix,x,y,z = pet.frames["stand" if key=="blink" else key]
            page.scale = min(page.scale, 119/(max(x,pix.width()-x)*z),215/(y*z))
        hint.setText(NAMES[page.key]+"  ·  "+TRIGGERS.get(page.key, "从图鉴播放"))
        for seconds, (action, _) in UNLOCKS.items():
            if page.key == action:
                hint.setText(NAMES[action]+f"  ·  随机出现 {min(seconds,int(pet.bond.seconds))//60}/{seconds//60} 分钟")
        favorite.setText("★  已收藏" if page.key in favorites else "☆  加入收藏")
        render()

    def filter_cards():
        group = category.currentText()
        keys = favorites if group == "我的收藏" else CATEGORIES.get(group," ".join(NAMES)).split()
        rows = []
        for i, key in enumerate(NAMES):
            items.setRowHidden(i, key not in keys)
            if key in keys:
                rows.append(i)
        for widget in (play, image, favorite):
            widget.setVisible(bool(rows))
        if not rows:
            hint.setText("还没有收藏，去全部动作中点 ☆ 吧。")
        else:
            if items.currentRow() not in rows:
                items.setCurrentRow(rows[0])
            select()

    def collect():
        favorites.symmetric_difference_update([page.key])
        pet.options["favorites"] = " ".join(sorted(favorites))
        pet.settings.setValue("favorites", pet.options["favorites"])
        filter_cards()

    category.currentIndexChanged.connect(filter_cards)
    favorite.clicked.connect(collect)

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
    page.showEvent = lambda event: timer.start(90 if pet.options["economy"] else 40)
    page.hideEvent = lambda event: timer.stop()
    return page


class Orb(QPushButton):
    def __init__(self, label, parent):
        super().__init__(label, parent)
        self.glow = QGraphicsDropShadowEffect(self)
        self.glow.setColor(QColor(110,255,220,160))
        self.glow.setOffset(0,0)
        self.glow.setBlurRadius(15)
        self.glow.setEnabled(False)
        self.setGraphicsEffect(self.glow)
        self.hovered = False

    def enterEvent(self, event):
        self.hovered = True
        self.glow.setEnabled(True)
        self.parentWidget().arrange(self.parentWidget().progress)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.hovered = False
        self.glow.setEnabled(False)
        self.parentWidget().arrange(self.parentWidget().progress)
        super().leaveEvent(event)


class Ring(QWidget):
    def __init__(self, pet, point):
        super().__init__(pet, Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setFixedSize(286,286)
        area = (QApplication.screenAt(point) or pet.screen()).availableGeometry()
        self.move(max(area.left(), min(point.x()-143,area.right()-285)),
                  max(area.top(), min(point.y()-143,area.bottom()-285)))
        self.buttons = []
        self.progress = 0
        keys = pet.options["ring"].split()
        for i,key in enumerate(keys):
            label = {"pet":"摸头", "feed":"喂食", "palm":"掌心", "meteor":"流星", "settings":"设置",
                     "gallery":"图鉴", "swing":"晃腿"}.get(key, NAMES.get(key,""))
            if key == "sleep" and pet.motion.rest == "sleep":
                key, label = "wake", "叫醒"
            label = {"hair":"整发","chase":"追萤","transform":"点火","stretch":"伸展","run":"小跑","glow":"观萤","pout":"戳脸","photo":"拍照"}.get(key,label)
            button = Orb(label, self)
            button.setIcon(symbol(key, "#9ff4de"))
            button.setIconSize(QSize(17,17))
            button.setToolTip(NAMES.get(key,label))
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setStyleSheet("""QPushButton{border:1px solid #518988;background:#193b46;color:#effffa;border-radius:31px;font:9pt 'Microsoft YaHei UI'}
                QPushButton:hover{background:#24665f;border:2px solid #a6f8df;font-weight:bold}
                QPushButton:pressed{background:#347d70}""")
            button.clicked.connect(lambda _,k=key: self.choose(pet,k))
            self.buttons.append(button)
        close = QPushButton("×", self)
        close.setGeometry(122,122,42,42)
        close.setStyleSheet("background:#264650;color:#f5e1ae;border:1px solid #967f59;border-radius:21px;font-size:21px")
        close.clicked.connect(lambda: self.choose(pet,None))
        self.anim = QVariantAnimation(self)
        self.anim.setDuration(185)
        self.anim.setStartValue(0.)
        self.anim.setEndValue(1.)
        self.anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.anim.valueChanged.connect(self.arrange)
        self.arrange(0.)

    def showEvent(self, event):
        super().showEvent(event)
        self.anim.start()

    def arrange(self, progress):
        self.progress = progress
        for i,button in enumerate(self.buttons):
            a = i*math.pi/4
            r = 86+20*progress
            pad = 3 if button.hovered else 0
            button.setGeometry(111+round(r*math.sin(a))-pad,111-round(r*math.cos(a))-pad,64+2*pad,64+2*pad)
        self.update()

    def choose(self, pet, key):
        if getattr(self, "closing", False):
            return
        self.closing = True
        if key is None:
            self.anim.stop()
            self.anim.setStartValue(self.progress)
            self.anim.setEndValue(0.)
            self.anim.setDuration(105)
            self.anim.finished.connect(self.close)
            self.anim.start()
            return
        self.close()
        if key in ("settings", "gallery"):
            pet.open_panel(key == "gallery")
        elif key == "peek":
            pet.peek_edge()
        else:
            pet.interact(key)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.translate(143,143)
        p.scale(.8+.2*self.progress,.8+.2*self.progress)
        g = QRadialGradient(0,0,130)
        g.setColorAt(0,QColor(26,80,83,220))
        g.setColorAt(1,QColor(12,32,49,235))
        p.setBrush(g)
        p.setPen(QColor("#86cabc"))
        p.drawEllipse(-126,-126,252,252)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QColor("#c5af7e"))
        p.drawEllipse(-65,-65,130,130)
        for i in range(8):
            p.rotate(45)
            p.drawLine(0,37,0,47)
            p.rotate(22.5)
            p.drawLine(-3,65,3,65)
            p.drawLine(0,61,0,69)
            p.drawEllipse(-1,64,2,2)
            p.drawPoint(0,94)
            p.rotate(-22.5)
        p.end()
