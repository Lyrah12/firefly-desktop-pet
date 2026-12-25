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
PATHS["陪伴首页"]="M12 2L14 9L22 12L14 15L12 22L10 15L2 12L10 9ZM4 3V7M2 5H6"
PATHS["声音与桌面"]="M3 9H7L13 4V20L7 15H3ZM16 8Q21 12 16 16M19 5Q26 12 19 19"
PATHS["使用指南"] = "M12 22A10 10 0 1 1 12 2A10 10 0 1 1 12 22M12 11V17M12 7V8"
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
    return theme in (2,4,5,6) or (theme == 0 and QApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark)


ACCENTS = [("#176b60","#7ee0ca"),("#385b9c","#a8c8ff"),("#72509b","#d5b9ff"),("#905525","#ffd199")]


def colors(index,custom="#216b60"):
    if 0<=index<len(ACCENTS):
        return ACCENTS[index]
    color=QColor(custom)
    if not color.isValid():
        return ACCENTS[0]
    h,s,v,_=color.getHsv()
    return (QColor.fromHsv(h,s,min(v,129)).name(),QColor.fromHsv(h,min(s,110),max(v,222)).name())


def bubble_colors(options):
    kind = options["bubble_style"]
    night = kind==2 or (kind==0 and dark(options["theme"]))
    if kind==3:
        return "#fff3df","#613f29","#cf9a61"
    return ("#193440","#e1f5ef",colors(options["accent"],options.get("custom_color","#216b60"))[1]) if night else (PAPER,INK,colors(options["accent"],options.get("custom_color","#216b60"))[0])


def style(theme, accent=0, custom="#216b60"):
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
    night = dark(theme)
    strong,light = colors(accent,custom)
    text = light if night else strong
    card,edge,soft = ("#193240","#304e5d","#203f4d") if night else ("#ffffff","#d9eae6","#edf7f5")
    bg,end = ("#0e202e","#132d39") if night else ("#e6f4f1","#f4f8f8")
    palettes={
        3:("#fff2dc","#fffaf2","#fffefa","#f1ddc2","#fcf3e6"),
        4:("#271e39","#443350","#392e49","#605074","#473859"),
        5:("#101731","#20335b","#182849","#36466e","#253861"),
        6:("#112c27","#254136","#1a382f","#365b4b","#264a3e")}
    if theme in palettes:
        bg,end,card,edge,soft=palettes[theme]
        for old,new in [("#193440" if night else "#ffffff",card),("#203e49" if night else "#f1f8f6",soft),
                        ("#32535e" if night else "#d9eae6",edge)]:
            css=css.replace(old,new)
    selected = "#274a59" if night else "#ffffff"
    if theme in palettes:
        selected=soft if night else card
    css += f"""
    QMessageBox {{background:{card};}}
    QPlainTextEdit#conversation {{background:{card};border:1px solid {edge};border-radius:12px;padding:12px;}}
    QDialog {{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 {bg},stop:1 {end});}}
    QTabWidget::pane,QScrollArea,QWidget#inner,QWidget#gallery {{border:none; background:transparent;}}
    QWidget#card,QWidget#gallery {{background:{card};border:1px solid {edge};border-radius:16px;}}
    QLabel#tile,QLabel#portrait,QLabel#stage {{background:{soft};border-radius:12px;padding:8px;}}
    QLabel#portrait {{background:qradialgradient(cx:.5, cy:.6, radius:.66,fx:.5,fy:.6,stop:0 #44{text[1:]},stop:1 transparent);}}
    QLabel#stat {{color:{text}; font-size:12pt;}}
    QPushButton#nav {{padding:3px 10px;border:1px solid transparent;border-radius:10px;}}
    QPushButton#nav:checked,QPushButton#nav:checked:hover {{background:{selected};color:{text};border:1px solid {edge};}}
    QPushButton#repeat:checked {{background:{soft};color:{text};border-color:{text};font-weight:bold;}}
    QPushButton#primary:disabled {{background:{soft};color:{"#9ab9c0" if night else "#637b78"};border-color:{edge};}}
    QPushButton:focus,QComboBox:focus {{border-color:{text};}}
    QListWidget::item:selected {{color:{text};background:{soft};border:1px solid {text};}}
    QProgressBar::chunk {{background:{"#355e6d" if night else "#a3ded3"};}}
    QProgressBar#meter {{min-height:5px;max-height:5px;border-radius:2px;}}
    QProgressBar#meter::chunk {{background:{text};border-radius:2px;}}
    QMenu {{background:{card};border:1px solid {edge};padding:5px;}}
    QMenu::item {{padding:7px 20px;}}
    QMenu::item:selected {{background:{soft};color:{text};}}
    """
    return css.replace("#216b60",strong).replace("#328777",QColor(strong).lighter(115).name()).replace("#38a28e",text)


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


def gallery(pet, hanging=None):
    page = QWidget()
    page.setObjectName("gallery")
    layout = QHBoxLayout(page)
    from PySide6.QtWidgets import QLineEdit, QProgressBar, QSizePolicy, QStyledItemDelegate
    layout.setSpacing(16)
    layout.setContentsMargins(14,14,14,14)
    items = QListWidget()
    seen = set(pet.settings.value("viewed","").split())
    class Badge(QStyledItemDelegate):
        def paint(self, painter, option, index):
            super().paint(painter,option,index)
            key = index.data(Qt.ItemDataRole.UserRole)
            painter.save()
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(Qt.PenStyle.NoPen)
            if key in favorites:
                painter.setBrush(QColor("#dfaa46"))
                from PySide6.QtGui import QPolygonF
                from PySide6.QtCore import QPointF
                center = option.rect.topRight()
                star = QPolygonF()
                for i in range(10):
                    angle = math.pi*i/5
                    r = 7 if i%2==0 else 3.3
                    star.append(QPointF(center.x()-11+r*math.sin(angle),center.y()+12-r*math.cos(angle)))
                painter.drawPolygon(star)
            if key in EXTRAS and key not in seen:
                painter.setBrush(QColor("#37bfa3"))
                painter.drawEllipse(option.rect.left()+8,option.rect.top()+8,6,6)
            painter.restore()
    items.setItemDelegate(Badge(items))
    items.setViewMode(QListView.ViewMode.IconMode)
    items.setMovement(QListView.Movement.Static)
    items.setResizeMode(QListView.ResizeMode.Adjust)
    items.setIconSize(QSize(64,64))
    items.setSpacing(4)
    items.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    items.setMinimumWidth(136)
    left = QVBoxLayout()
    category = Choice()
    category.addItems(["全部动作", "我的收藏","最近播放","常用动作", *CATEGORIES])
    search = QLineEdit()
    search.setPlaceholderText("搜索动作或触发方式")
    search.setClearButtonEnabled(True)
    count = QLabel()
    count.setObjectName("note")
    count.setToolTip("金色星标表示收藏，青色圆点表示未查看的新增动作。")
    left.setSpacing(8)
    left.addWidget(search)
    left.addWidget(count)
    left.addWidget(category)
    left.addWidget(items)
    layout.addLayout(left, 55)
    favorites = set(pet.options["favorites"].split())
    right = QVBoxLayout()
    layout.addLayout(right, 45)
    image, hint = QLabel(), QLabel()
    title = QLabel()
    title.setObjectName("stat")
    title.setAlignment(Qt.AlignmentFlag.AlignCenter)
    image.setObjectName("stage")
    image.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Ignored)
    image.setMinimumSize(120,100)
    for label in (image, title, hint):
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        right.addWidget(label)
    hint.setObjectName("note")
    hint.setWordWrap(True)
    progress = QProgressBar()
    right.addWidget(progress)
    controls = QHBoxLayout()
    controls.setSpacing(5)
    pause, replay, loop = (QPushButton(s) for s in ("暂停","重播","循环"))
    for button in (pause,replay,loop):
        controls.addWidget(button)
    loop.setObjectName("repeat")
    right.addLayout(controls)
    loop.setCheckable(True)
    loop.setChecked(True)
    pause.setCheckable(True)
    timer = QTimer(page)
    def paused(on):
        pause.setText("继续" if on else "暂停")
        if on:
            page.frozen = time.monotonic()
            timer.stop()
        else:
            page.start += time.monotonic()-page.frozen
            if page.isVisible() and not image.isHidden():
                timer.start()
    pause.toggled.connect(paused)
    favorite = QPushButton("☆  加入收藏")
    right.addWidget(favorite)
    play = QPushButton("在桌面上播放")
    play.setObjectName("primary")
    right.addWidget(play)
    right.setStretch(0, 1)
    right.setSpacing(8)
    clips = dict(SEQUENCES, drag=SEQUENCES["lift"])
    cards = {}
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
        cards[key] = item
        items.addItem(item)

    def render():
        if not page.isVisible() or image.isHidden():
            return
        elapsed = (page.frozen if pause.isChecked() else time.monotonic())-page.start
        if elapsed >= page.duration and not loop.isChecked():
            timer.stop()
            pause.setEnabled(False)
            elapsed = page.duration-.001
        elapsed %= page.duration
        if elapsed < page.previous_time:
            page.timeline = Motion.preview(page.key)
        page.previous_time = elapsed
        pose, phase = page.timeline.sample(elapsed)
        ratio = page.devicePixelRatioF()
        w,h = max(100,image.width()-18),max(80,image.height()-18)
        canvas = QPixmap(round(w*ratio), round(h*ratio))
        canvas.setDevicePixelRatio(ratio)
        canvas.fill(Qt.GlobalColor.transparent)
        painter = QPainter(canvas)
        painter.setRenderHints(QPainter.RenderHint.SmoothPixmapTransform | QPainter.RenderHint.Antialiasing)
        painter.translate(w/2,h/2)
        factor = min(w/246,h/248,1.65)
        painter.scale(factor,factor)
        glow = QRadialGradient(0,0,120)
        glow.setColorAt(0,QColor(110,225,200,65))
        glow.setColorAt(1,QColor(60,198,172,0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(glow)
        painter.drawEllipse(-120,-120,240,240)
        for x,y,r in [(-85,-65,2),(78,26,2),(87,-48,3),(-73,45,3),(60,-82,1)]:
            painter.setBrush(QColor("#d3aa67"))
            painter.drawEllipse(x,y,r,r)
        painter.translate(0,104)
        ratio = page.scale * 480 / pet.pet_size
        painter.scale(ratio,ratio)
        painter.translate(-pet.width()/2,-pet.height()+20)
        style_index=hanging.currentIndex() if hanging is not None else pet.options["hang_style"]
        pet.draw_character(painter,time.monotonic(),pose,phase,page.timeline.action,True,style_index)
        painter.end()
        image.setPixmap(canvas)

    def select():
        if not items.currentItem() or items.currentItem().isHidden():
            return
        page.key = items.currentItem().data(Qt.ItemDataRole.UserRole)
        if page.key in EXTRAS and page.key not in seen:
            seen.add(page.key)
            pet.settings.setValue("viewed"," ".join(sorted(seen)))
        pause.setEnabled(True)
        pause.setChecked(False)
        if page.isVisible():
            timer.start()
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
        group = next((g for g,keys in CATEGORIES.items() if page.key in keys.split()),"日常")
        title.setText(NAMES[page.key]+"   ·   "+group)
        descriptions = {"互动":"和她一起玩一会儿","星光":"点亮一小片星空","日常":"放松片刻，陪在身边",
                        "心情":"留意她的小情绪","表情":"看看她的神情","奇遇":"偶然遇见的小惊喜","生活":"分享日常的小事"}
        hint.setText(descriptions[group]+"\n"+TRIGGERS.get(page.key,"点击下方按钮在桌面体验"))
        if page.key=="hang" and hanging is not None:
            hint.setText(hanging.currentText()+"  ·  拖到屏幕顶部\n"+("保存后应用到桌面" if hanging.currentIndex()!=pet.options["hang_style"] else "可在日常设置中更换样式"))
        progress.hide()
        for seconds, (action, _) in UNLOCKS.items():
            if page.key == action:
                progress.setRange(0,seconds//60)
                progress.setValue(min(seconds,int(pet.bond.seconds))//60)
                progress.setFormat("已加入随机动作" if pet.bond.seconds>=seconds else "随机解锁 %v/%m 分钟")
                hint.setText("随时可手动播放")
                progress.show()
        favorite.setText("★  已收藏" if page.key in favorites else "☆  加入收藏")
        render()

    def filter_cards():
        group = category.currentText()
        keys = favorites if group == "我的收藏" else CATEGORIES.get(group," ".join(NAMES)).split()
        if group in ("最近播放","常用动作"):
            prefix = "last/" if group=="最近播放" else "plays/"
            ranks = {k:pet.settings.value(prefix+k,0,type=int) for k in NAMES}
            keys = [k for k in sorted(ranks,key=ranks.get,reverse=True) if ranks[k]][:12]
        order = list(NAMES)
        if group in ("最近播放","常用动作"):
            order = keys+[k for k in order if k not in keys]
        if any(items.item(i) is not cards[key] for i,key in enumerate(order)):
            items.blockSignals(True)
            for i in reversed(range(items.count())):
                items.takeItem(i)
            for key in order:
                items.addItem(cards[key])
            items.blockSignals(False)
        rows = []
        term = search.text().strip()
        for i,key in enumerate(order):
            visible = key in keys and term in NAMES[key]+TRIGGERS.get(key,"")
            items.setRowHidden(i,not visible)
            if visible:
                rows.append(i)
        count.setText(f"{len(rows)} / {len(NAMES)} 项   ·   收藏 {len(favorites)}")
        for widget in (play,image,favorite,title,pause,loop,replay):
            widget.setVisible(bool(rows))
        if not rows:
            timer.stop()
            progress.hide()
            hint.setText("没有匹配的动作" if term else "还没有收藏，选中动作后点击加入收藏。" if group=="我的收藏" else "在桌面上体验动作后，会显示在这里。")
        else:
            if items.currentRow() not in rows:
                items.setCurrentRow(rows[0])
            select()
        items.viewport().update()

    search.textChanged.connect(filter_cards)
    replay.clicked.connect(select)
    def preview_hang():
        category.setCurrentIndex(0)
        search.clear()
        items.setCurrentItem(cards["hang"])
        items.scrollToItem(cards["hang"])
        select()
    page.preview_hang=preview_hang
    if hanging is not None:
        hanging.currentIndexChanged.connect(lambda:select() if getattr(page,"key",None)=="hang" else None)
    loop.clicked.connect(lambda on: select() if on and not pause.isEnabled() else None)

    def collect():
        favorites.symmetric_difference_update([page.key])
        if page.key in favorites:
            pet.sounds.play("star")
        pet.options["favorites"] = " ".join(sorted(favorites))
        pet.settings.setValue("favorites", pet.options["favorites"])
        filter_cards()

    category.currentIndexChanged.connect(filter_cards)
    favorite.clicked.connect(collect)

    def perform():
        if not pet.isVisible():
            pet.restore()
        if page.key == "land":
            pet.bond.track_play("land")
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
        if category.currentText() in ("最近播放","常用动作"):
            played = page.key
            filter_cards()
            items.setCurrentItem(cards[played])
    items.currentRowChanged.connect(select)
    timer.setInterval(90 if pet.efficient() else 40)
    timer.timeout.connect(render)
    filter_cards()
    play.clicked.connect(perform)
    def resize_grid(event):
        width = items.viewport().width()
        columns = max(1,width//100)
        size = QSize(max(78,width//columns-9),108)
        if items.item(0).sizeHint()!=size:
            for i in range(items.count()):
                items.item(i).setSizeHint(size)
    def resized(event):
        QListWidget.resizeEvent(items,event)
        if items.count():
            resize_grid(event)
    items.resizeEvent = resized
    def show_preview(event):
        if not image.isHidden():
            render()
            if not pause.isChecked() and pause.isEnabled():
                timer.start()
    page.showEvent = show_preview
    page.resizeEvent = lambda event: render()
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

    def paintEvent(self,event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        ring = self.parentWidget()
        bg = ring.hover_color if self.hovered or self.isDown() else ring.orb_color
        p.setBrush(QColor(bg))
        p.setPen(QPen(QColor(ring.accent if self.hovered else ring.line),2 if self.hovered else 1))
        p.drawEllipse(QRectF(self.rect()).adjusted(1,1,-1,-1))
        self.icon().paint(p,(self.width()-20)//2,self.height()//2-21,20,20)
        font = p.font()
        font.setPixelSize(13)
        font.setBold(self.hovered)
        p.setFont(font)
        p.setPen(QColor(ring.ink))
        p.drawText(0,self.height()//2,self.width(),23,Qt.AlignmentFlag.AlignCenter,self.text())
        p.end()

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
        self.night = dark(pet.options["theme"])
        self.accent = colors(pet.options["accent"],pet.options["custom_color"])[int(self.night)]
        self.line = "#528481" if self.night else "#96cfc5"
        self.ink = "#effffa" if self.night else "#183f40"
        self.orb_color = "#193b46" if self.night else "#f7fffc"
        self.hover_color = "#245969" if self.night else "#d3f6ec"
        self.reduced = pet.options["reduce_motion"] or pet.options["economy"]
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
            button.setIcon(symbol(key,self.accent))
            button.setIconSize(QSize(17,17))
            button.setToolTip(NAMES.get(key,label))
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda _,k=key: self.choose(pet,k))
            self.buttons.append(button)
        close = QPushButton("×", self)
        self.center = close
        close.setGeometry(103,103,80,80)
        close.setAccessibleName("关闭圆盘")
        close.setStyleSheet(f"background:{self.orb_color};color:{self.ink};border:1px solid #c5af7e;border-radius:40px;font-size:18px")
        close.clicked.connect(lambda: self.choose(pet,None))
        self.anim = QVariantAnimation(self)
        self.anim.setDuration(0 if self.reduced else 185)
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
            pad = 2 if button.hovered and not self.reduced else 0
            button.setGeometry(111+round(r*math.sin(a))-pad,111-round(r*math.cos(a))-pad,64+2*pad,64+2*pad)
        hovered = next((btn for btn in self.buttons if btn.hovered),None)
        label = hovered.toolTip() if hovered else "×"
        if self.center.text()==label:
            self.update()
            return
        self.center.setText(label)
        self.center.setStyleSheet(f"background:{self.orb_color};color:{self.ink};border:1px solid #c5af7e;border-radius:40px;font-size:{12 if hovered else 20}px")
        self.update()

    def choose(self, pet, key):
        if getattr(self, "closing", False):
            return
        self.closing = True
        if key is None:
            self.anim.stop()
            self.anim.setStartValue(self.progress)
            self.anim.setEndValue(0.)
            self.anim.setDuration(0 if self.reduced else 105)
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
        g.setColorAt(0,QColor(26,80,83,224) if self.night else QColor(255,255,249,245))
        g.setColorAt(1,QColor(12,32,49,235) if self.night else QColor(213,242,236,235))
        p.setBrush(g)
        p.setPen(QColor("#86cabc"))
        p.drawEllipse(-126,-126,252,252)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QColor("#c5af7e"))
        p.drawEllipse(-65,-65,130,130)
        for i in range(8):
            p.rotate(45)
            if self.buttons[(i+5)%8].hovered:
                p.save()
                p.setPen(QPen(QColor(self.accent),2))
                p.drawLine(0,41,0,72)
                p.restore()
            else:
                p.drawLine(0,45,0,52)
            p.rotate(22.5)
            p.drawLine(-3,65,3,65)
            p.drawLine(0,61,0,69)
            p.drawEllipse(-1,64,2,2)
            p.drawPoint(0,94)
            p.rotate(-22.5)
        p.end()
