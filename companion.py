"""Local desktop integration. No screenshots or input history."""
import ctypes
from ctypes import wintypes
from pathlib import Path
import subprocess
import sys
import time
from datetime import datetime
from PySide6.QtWidgets import (QWidget, QTabWidget, QVBoxLayout, QLineEdit, QLabel,
                               QButtonGroup, QPushButton, QHBoxLayout)
from PySide6.QtCore import Qt
import json
import math
from datetime import date
from PySide6.QtCore import QTimer, QSize, QRectF
from PySide6.QtGui import QColor, QPainter, QPixmap, QPen
from PySide6.QtWidgets import (QComboBox, QSlider, QScrollArea,
                               QGridLayout, QProgressBar, QGraphicsDropShadowEffect)
from panel import Choice, style, symbol, dark, gallery, NAMES
from bond import UNLOCKS

from PySide6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QFormLayout,
                               QMessageBox, QSpinBox)

WINDOWS = sys.platform == "win32"
DEFAULTS = {"context": True, "particles": 80, "trail": True, "affection": True, "sleep_fx": True,
            "burst": True, "night": True, "edge_motion": True, "soft_fullscreen": True,
            "precise": True, "recovery": True, "follow": True, "snap": True, "routine": True, "fullscreen": False,
            "windows": False, "wander": False, "holidays": False, "nickname": "", "birthday": "",
            "interval": 50, "radius": 420, "fps": 30, "effects": 3, "intensity": 1,
            "water": 0, "break": 0, "focus": 25, "theme": 0, "opacity": 100,
            "bubbles": True, "bubble_alpha": 96, "font_px": 15, "ambient": True,
            "economy": False, "show_clock": True, "sleep_from": 23, "sleep_to": 5,
            "weights": "{}", "favorites": "", "hotkey": "", "quick": False,
            "ring": "pet feed palm meteor settings gallery sleep swing"}
# Legacy preferences can retain these IDs after the corresponding clips are gone.
RETIRED_ACTIONS = frozenset("comb watch heart cheer read write music fireworks wipe double_wave hide_face".split())


def active_weights(raw):
    rates = json.loads(raw)
    if not isinstance(rates,dict):
        raise ValueError("动作频率格式错误")
    return {key:value for key,value in rates.items() if key not in RETIRED_ACTIONS}


def migrate_actions(options, settings):
    favorites = " ".join(k for k in options["favorites"].split() if k in NAMES)
    weights = active_weights(options["weights"])
    for key,value in (("favorites",favorites),("weights",json.dumps(weights))):
        if options[key] != value:
            options[key] = value
            settings.setValue(key,value)
    return weights


REMINDERS = {"water": "喝口水吧。", "break": "起来走走，放松一下吧。", "focus": "专注结束，休息一下吧！"}


class LastInput(ctypes.Structure):
    _fields_ = [("size", wintypes.UINT), ("tick", wintypes.DWORD)]


def idle_seconds():
    if WINDOWS:
        info = LastInput()
        info.size = ctypes.sizeof(info)
        if ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info)):
            return ((ctypes.windll.kernel32.GetTickCount() - info.tick) & 0xffffffff) / 1000
    return 0


def battery_low():
    if not WINDOWS:
        return False
    status = (ctypes.c_ubyte*12)()
    return bool(ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(status))
                and status[0]==0 and status[2]<=20)


def editing():
    """Only query whether the foreground thread exposes a caret."""
    if not WINDOWS:
        return False
    class GuiInfo(ctypes.Structure):
        _fields_ = [("size",wintypes.DWORD),("flags",wintypes.DWORD),
                    ("windows",wintypes.HWND*6),("rect",wintypes.RECT)]
    info = GuiInfo()
    info.size = ctypes.sizeof(info)
    return bool(ctypes.windll.user32.GetGUIThreadInfo(0,ctypes.byref(info)) and info.windows[5])


def fullscreen(hwnd):
    if not WINDOWS:
        return False
    user = ctypes.windll.user32
    user.GetForegroundWindow.restype = wintypes.HWND
    top = user.GetForegroundWindow()
    if not top or top == hwnd:
        return False
    name = ctypes.create_unicode_buffer(128)
    user.GetClassNameW(wintypes.HWND(top), name, len(name))
    if name.value in ("WorkerW", "Progman", "Shell_TrayWnd"):
        return False
    window = wintypes.RECT()
    if not user.GetWindowRect(wintypes.HWND(top), ctypes.byref(window)):
        return False
    # Use native coordinates for both windows, including per-monitor DPI.
    class Monitor(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("bounds", wintypes.RECT),
                    ("work", wintypes.RECT), ("flags", wintypes.DWORD)]
    user.MonitorFromWindow.restype = wintypes.HANDLE
    handle = user.MonitorFromWindow(wintypes.HWND(hwnd), 2)
    monitor = Monitor()
    monitor.size = ctypes.sizeof(monitor)
    if not user.GetMonitorInfoW(wintypes.HANDLE(handle), ctypes.byref(monitor)):
        return False
    b = monitor.bounds
    return (window.left <= b.left and window.top <= b.top and
            window.right >= b.right and window.bottom >= b.bottom)


def startup(enabled=None):
    if not WINDOWS:
        return False
    import winreg
    key = r"Software\Microsoft\Windows\CurrentVersion\Run"
    access = winreg.KEY_READ if enabled is None else winreg.KEY_SET_VALUE
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key, 0, access) as handle:
        if enabled is None:
            try:
                return bool(winreg.QueryValueEx(handle, "FireflyDesktopPet")[0])
            except FileNotFoundError:
                return False
        if enabled:
            exe = Path(sys.executable).with_name("pythonw.exe")
            args = [sys.executable] if getattr(sys, "frozen", False) else [
                str(exe), str(Path(__file__).with_name("firefly_pet.py").resolve())]
            command = subprocess.list2cmdline(args)
            winreg.SetValueEx(handle, "FireflyDesktopPet", 0, winreg.REG_SZ, command)
        else:
            winreg.DeleteValue(handle, "FireflyDesktopPet")


class Switch(QCheckBox):
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setOpacity(1 if self.isEnabled() else .48)
        y = (self.height()-20)//2
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#239681" if self.isChecked() else "#92aaa9"))
        painter.drawRoundedRect(3,y,36,20,10,10)
        painter.setBrush(QColor("white"))
        painter.drawEllipse(22 if self.isChecked() else 6,y+3,14,14)
        painter.setPen(self.palette().windowText().color())
        painter.drawText(self.rect().adjusted(50,0,0,0), Qt.AlignmentFlag.AlignVCenter,self.text())
        if self.hasFocus():
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor("#3cb49e"),1))
            painter.drawRoundedRect(1,y-2,40,24,12,12)
        painter.end()

    def sizeHint(self):
        return QSize(58+self.fontMetrics().horizontalAdvance(self.text()),30)

    def hitButton(self, pos):
        return self.rect().contains(pos)


class SettingsDialog(QDialog):
    dirty = None

    def reject(self):
        if self.dirty and self.dirty():
            if QMessageBox.question(self, "放弃修改？", "还有未保存的设置，确定放弃吗？",
                                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                    QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
                return
        super().reject()


def number_field(form, label, spin):
    row = QHBoxLayout()
    row.setSpacing(6)
    spin.setAccessibleName(label)
    spin.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
    spin.setAlignment(Qt.AlignmentFlag.AlignCenter)
    spin.setMinimumHeight(34)
    for sign, name, step in [("−","减少",spin.stepDown), ("+","增加",spin.stepUp)]:
        button = QPushButton(sign)
        button.setObjectName("step")
        button.setAccessibleName(name+label)
        button.setFixedSize(38,34)
        button.setAutoDefault(False)
        button.setAutoRepeat(True)
        button.clicked.connect(step)
        row.addWidget(button)
        if sign == "−":
            slider = QSlider(Qt.Orientation.Horizontal)
            slider.setAccessibleName(label)
            slider.setRange(spin.minimum(), spin.maximum())
            slider.setValue(spin.value())
            slider.valueChanged.connect(spin.setValue)
            spin.valueChanged.connect(slider.setValue)
            row.addWidget(slider,1)
            spin.setFixedWidth(106)
            row.addWidget(spin)
    minus, plus = row.itemAt(0).widget(), row.itemAt(3).widget()
    def update(value):
        minus.setEnabled(value>spin.minimum())
        plus.setEnabled(value<spin.maximum())
    spin.valueChanged.connect(update)
    update(spin.value())
    form.addRow(label,row)


def preferences(pet, show_gallery=False):
    dialog = SettingsDialog(pet)
    dialog.setWindowTitle("流萤 · 陪伴设置")
    dialog.setStyleSheet(style(pet.options["theme"]))
    root = QVBoxLayout(dialog)
    root.setContentsMargins(18,18,18,15)
    body = QHBoxLayout()
    body.setSpacing(16)
    root.addLayout(body,1)
    rail = QVBoxLayout()
    rail.setSpacing(5)
    body.addLayout(rail)
    avatar = QLabel()
    avatar.setAlignment(Qt.AlignmentFlag.AlignCenter)
    portrait = pet.frames["stand"][0]
    crop = portrait.copy(0,0,portrait.width(),round(portrait.height()*.62))
    icon = crop.scaledToHeight(142,Qt.TransformationMode.SmoothTransformation)
    icon.setDevicePixelRatio(2)
    avatar.setPixmap(icon)
    rail.addWidget(avatar)
    title = QLabel("流萤")
    title.setObjectName("title")
    mood = QLabel("●  "+pet.bond.mood(time.monotonic())+"   ·   "+pet.bond.level()[0])
    mood.setObjectName("note")
    for label in (title,mood):
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        rail.addWidget(label)
    rail.addSpacing(10)
    tabs = QTabWidget()
    tabs.tabBar().hide()
    shadow = QGraphicsDropShadowEffect(tabs)
    shadow.setBlurRadius(18)
    shadow.setOffset(0,4)
    shadow.setColor(QColor(10,60,55,22))
    tabs.setGraphicsEffect(shadow)
    body.addWidget(tabs,1)
    def section(name):
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        tabs.addTab(scroll,name)
        page = QWidget()
        page.setObjectName("inner")
        scroll.setWidget(page)
        form = QFormLayout(page)
        form.setContentsMargins(22,18,22,18)
        form.setHorizontalSpacing(20)
        form.setVerticalSpacing(12)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        heading(form,name)
        return form

    def heading(form,text):
        label = QLabel(text)
        label.setObjectName("stat")
        form.addRow(label)

    def note_row(form,text):
        label = QLabel(text)
        label.setObjectName("note")
        label.setWordWrap(True)
        form.addRow(label)
        return label

    def combo(form,key,label,values):
        field = boxes[key] = Choice()
        field.addItems(values)
        field.setCurrentIndex(pet.options[key])
        form.addRow(label,field)
        return field

    def switch(form,key,label):
        field = boxes[key] = Switch(label)
        field.setChecked(pet.options[key])
        form.addRow(field)

    def slider_row(form,key,label,low,high,current,suffix):
        row = QHBoxLayout()
        row.setSpacing(12)
        field = boxes[key] = QSlider(Qt.Orientation.Horizontal)
        field.setRange(low,high)
        field.setValue(current)
        field.setAccessibleName(label)
        value = QLabel(str(current)+suffix)
        value.setFixedWidth(74)
        field.valueChanged.connect(lambda n: value.setText(str(n)+suffix))
        row.addWidget(field)
        row.addWidget(value)
        form.addRow(label,row)
        return field

    form = section("日常")
    boxes = {}
    for key, label in [("follow", "视线跟随附近的鼠标"), ("snap", "拖到底部自动坐下"),
                       ("windows", "拖到普通窗口上沿时跟随窗口"), ("wander", "允许偶尔追萤火虫和探头"),
                       ("routine", "按时段活动、离开后迎接"), ("fullscreen", "全屏时自动隐藏")]:
        box = boxes[key] = Switch(label)
        box.setChecked(pet.options[key])
        form.addRow(box)
    auto = Switch("登录 Windows 时启动")
    try:
        original = startup()
        auto.setChecked(original)
        auto.setEnabled(WINDOWS and "--smoke-test" not in sys.argv)
    except OSError:
        original = False
        auto.setEnabled(False)
    form.addRow(auto)
    switch(form,"quick","立即响应摸头（双击也会先摸头）")
    switch(form,"economy","节能模式 · 降低帧率并关闭环境光")
    note_row(form,"单击脸颊可连续戳脸，双击其他位置打开圆盘。单击托盘图标可恢复鼠标操作。")
    switch(form,"edge_motion","边缘吸附、探头互动和顶部悬挂")
    switch(form,"context","忙碌时减少打扰，解锁、深夜与低电量时问候")
    switch(form,"soft_fullscreen","全屏时减少打扰（自动隐藏优先）")
    switch(form,"precise","让鼠标穿过角色周围的透明区域")
    switch(form,"recovery","异常关闭后恢复未完成的专注")
    form = section("动作")
    intensity = boxes["intensity"] = QButtonGroup(dialog)
    levels = QHBoxLayout()
    levels.setSpacing(6)
    for i, text in enumerate(["轻声陪伴", "日常", "活泼"]):
        level = QPushButton(text)
        level.setAutoDefault(False)
        level.setCheckable(True)
        level.setMinimumHeight(34)
        intensity.addButton(level,i)
        level.setChecked(i == pet.options["intensity"])
        levels.addWidget(level,1)
    form.addRow("陪伴强度", levels)
    for key, label, low, high, unit in [
            ("interval","自动动作平均间隔",10,600," 秒"), ("radius","单次小跑最大距离",40,2000," px"),
            ("fps","目标帧率",12,60," fps"), ("effects","光点数量",0,12," 颗")]:
        spin = boxes[key] = QSpinBox()
        spin.setRange(low,high)
        spin.setValue(pet.options[key])
        spin.setSuffix(unit)
        number_field(form,label,spin)
    note = QLabel("轻声陪伴会减少动作和对话，活泼模式会增加互动频率。")
    note.setObjectName("note")
    form.addRow(note)
    size = boxes["size"] = Choice()
    size.addItems(["小  ·  200 px","中  ·  260 px","大  ·  330 px"])
    size.setCurrentIndex([200,260,330].index(pet.pet_size) if pet.pet_size in (200,260,330) else 1)
    form.addRow("桌宠大小",size)
    preview = QLabel()
    preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
    form.addRow(preview)
    def render_preview():
        canvas = QPixmap(720,268)
        canvas.setDevicePixelRatio(2)
        canvas.fill(Qt.GlobalColor.transparent)
        painter = QPainter(canvas)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        height = (78,101,130)[size.currentIndex()]
        pix = pet.frames["stand"][0]
        width = height*pix.width()/pix.height()
        painter.drawPixmap(QRectF(90-width/2,66-height/2,width,height),pix,QRectF(pix.rect()))
        for i in range(boxes["effects"].value()):
            angle = math.pi*2*i/12
            painter.setPen(QPen(QColor("#40c9a7"),5,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap))
            painter.drawPoint(round(90+68*math.cos(angle)),round(66+55*math.sin(angle)))
        painter.setPen(preview.palette().windowText().color())
        delay = boxes["interval"].value()*(1.75,1,.64)[intensity.checkedId()]
        painter.drawText(180,55,["轻声陪伴","日常","活泼"][intensity.checkedId()])
        painter.drawText(180,82,f"约每 {delay:.0f} 秒互动一次")
        painter.end()
        preview.setPixmap(canvas)
    for key in ("effects","interval"):
        boxes[key].valueChanged.connect(render_preview)
    size.currentIndexChanged.connect(render_preview)
    intensity.idClicked.connect(render_preview)
    form = section("记忆与提醒")
    for key, label, placeholder in [("nickname","希望她怎么称呼你","可留空"),("birthday","生日","MM-DD，例如 03-07")]:
        edit = boxes[key] = QLineEdit(pet.options[key])
        edit.setMaxLength(12 if key=="nickname" else 5)
        edit.setPlaceholderText(placeholder)
        form.addRow(label,edit)
    holidays = boxes["holidays"] = Switch("生日、纪念日与节日问候")
    holidays.setChecked(pet.options["holidays"])
    form.addRow(holidays)
    for key, label in [("water", "喝水提醒"), ("break", "活动提醒"), ("focus", "单次专注")]:
        spin = boxes[key] = QSpinBox()
        spin.setRange(int(key == "focus"), 240)
        spin.setSuffix(" 分钟")
        if key != "focus":
            spin.setSpecialValueText("关闭")
        spin.setValue(pet.options[key])
        number_field(form,label,spin)
    switch(form,"show_clock","专注时在头顶显示倒计时")
    hours = [f"{i:02}:00" for i in range(24)]
    combo(form,"sleep_from","夜间休息开始",hours)
    combo(form,"sleep_to","夜间休息结束",hours)
    note_row(form,"开启按时段活动后，休息时段内离开 10 分钟会自动入睡。起止相同可关闭。")
    tabs.addTab(gallery(pet), "动作图鉴")
    form = section("外观")
    theme = combo(form,"theme","界面主题",["跟随系统","月光白","星夜蓝"])
    slider_row(form,"opacity","桌宠不透明度",30,100,pet.options["opacity"],"%")
    switch(form,"ambient","柔光与自适应描边")
    switch(form,"bubbles","显示对话和提醒气泡")
    slider_row(form,"bubble_alpha","气泡不透明度",30,100,pet.options["bubble_alpha"],"%")
    slider_row(form,"font_px","气泡字号",12,19,pet.options["font_px"]," px")
    bubble = QLabel()
    bubble.setAlignment(Qt.AlignmentFlag.AlignCenter)
    form.addRow(bubble)
    def sample_bubble():
        on = boxes["bubbles"].isChecked()
        bubble.setText("今天也一起加油吧！" if on else "气泡已关闭")
        alpha = boxes["bubble_alpha"].value()
        px = boxes["font_px"].value()
        color = "25,52,64" if dark(theme.currentIndex()) else "238,250,246"
        bubble.setStyleSheet(f"background:rgba({color},{alpha}%);font-size:{px}px;padding:14px;border:1px solid #78b6aa;border-radius:16px")
    for key in ("bubble_alpha","font_px"):
        boxes[key].valueChanged.connect(sample_bubble)
    boxes["bubbles"].toggled.connect(sample_bubble)
    note_row(form,"长句会自动缩小字号。关闭气泡后，专注照常统计，喝水和活动提醒也将静音。")
    heading(form,"互动特效")
    slider_row(form,"particles","特效强度",0,100,pet.options["particles"],"%")
    for key,label in [("trail","拖动星光尾迹"),("affection","摸头爱心"),("sleep_fx","睡眠符号"),
                      ("burst","星光粒子"),("night","夜间减弱环境光")]:
        switch(form,key,label)
    form = section("陪伴档案")
    b = pet.bond
    days = (date.today()-date.fromisoformat(b.first)).days+1
    form.addRow("初见于",QLabel(f"{b.first}    ·    相遇第 {days} 天"))
    minutes = int(b.seconds/60)
    form.addRow("累计陪伴",QLabel(f"{minutes//60} 小时 {minutes%60} 分钟"))
    level, score = b.level()
    form.addRow("好感度",QLabel(f"{level}   ·   {score} 点"))
    note_row(form,"每次互动或累计陪伴 10 分钟增加 1 点，20 点熟悉，80 点成为知己。")
    form.addRow("互动记录",QLabel(f"{b.interactions} 次   ·   摸头 {pet.settings.value('count/pet',0)} 次   ·   投喂 {pet.settings.value('count/feed',0)} 次"))
    recent = pet.settings.value("recent","")
    form.addRow("最近一次",QLabel("完成专注" if recent=="focus" else NAMES.get(recent,"历史互动" if recent else "尚无记录")))
    heading(form,"今日专注")
    stats = QLabel()
    form.addRow(stats)
    controls = QHBoxLayout()
    controls.setSpacing(10)
    start, pause = QPushButton(), QPushButton()
    start.setObjectName("primary")
    start.clicked.connect(pet.toggle_focus)
    pause.clicked.connect(pet.pause_focus)
    for button in (start,pause):
        controls.addWidget(button)
    form.addRow(controls)
    def refresh():
        pet.update_focus(time.monotonic())
        count, total = b.today()
        stats.setText(f"完成 {count} 次    ·    累计 {total} 分钟")
        start.setText(pet.focus.text())
        pause.setText(pet.pause_action.text())
        pause.setEnabled(pet.pause_action.isVisible())
    ticker = QTimer(dialog)
    ticker.timeout.connect(refresh)
    ticker.start(1000)
    refresh()
    start.clicked.connect(refresh)
    pause.clicked.connect(refresh)
    heading(form,"随机动作解锁")
    for seconds,(key,_) in UNLOCKS.items():
        progress = QProgressBar()
        progress.setRange(0,seconds//60)
        progress.setValue(min(minutes,seconds//60))
        progress.setFormat("%v / %m 分钟")
        form.addRow(NAMES[key],progress)
    heading(form,"陪伴日历")
    from PySide6.QtWidgets import QCalendarWidget
    from PySide6.QtGui import QTextCharFormat
    from PySide6.QtCore import QDate
    calendar = QCalendarWidget()
    calendar.setVerticalHeaderFormat(QCalendarWidget.VerticalHeaderFormat.NoVerticalHeader)
    calendar.setGridVisible(False)
    calendar.setMinimumHeight(260)
    form.addRow(calendar)
    summary = note_row(form,"")
    badge = QTextCharFormat()
    badge.setBackground(QColor("#b3ede0"))
    badge.setForeground(QColor("#174941"))
    b.save()
    pet.settings.beginGroup("days")
    dates = pet.settings.childKeys()
    pet.settings.endGroup()
    for stamp in dates:
        day = date.fromisoformat(stamp)
        if any(b.history(day).values()):
            calendar.setDateTextFormat(QDate(day.year,day.month,day.day),badge)
    def day_summary():
        day = calendar.selectedDate().toPython()
        entry = b.log if day == b.day else b.history(day)
        names = "、".join(f"{NAMES.get(k,"历史互动")} × {v}" for k,v in entry["actions"].items())
        summary.setText(f"{day}   ·   陪伴 {int(entry['seconds']//60)} 分钟   ·   专注 {entry['minutes']} 分钟"
                        + ("\n"+names if names else "   ·   暂无互动"))
    calendar.selectionChanged.connect(day_summary)
    day_summary()
    heading(form,"成就")
    for title,value,goal in b.achievements():
        form.addRow(title,QLabel("✦ 已达成" if value>=goal else f"{value} / {goal}"+(" 分钟" if goal==6000 else "")))
    form = section("互动偏好")
    shortcut = Choice()
    shortcut.addItems(["关闭"]+["Ctrl + Alt + "+chr(i) for i in range(65,91)])
    shortcut.setCurrentIndex(ord(pet.options["hotkey"])-64 if pet.options["hotkey"] else 0)
    form.addRow("唤回并取消穿透",shortcut)
    heading(form,"圆盘快捷操作")
    note_row(form,"从正上方开始，顺时针排列。设置与图鉴也可从右键菜单打开。")
    ring_keys = dict(settings="设置",gallery="图鉴")
    ring_keys.update({k:NAMES[k] for k in "pet feed palm meteor sleep swing wave wish photo pout hair glow run stretch peek chase transform".split()})
    rings = []
    grid = QGridLayout()
    grid.setHorizontalSpacing(12)
    grid.setVerticalSpacing(8)
    form.addRow(grid)
    for i,key in enumerate(pet.options["ring"].split()):
        field = Choice()
        field.addItems(list(ring_keys.values()))
        field.setCurrentIndex(list(ring_keys).index(key))
        rings.append(field)
        grid.addWidget(field,i//4,i%4)
    heading(form,"随机动作频率")
    note_row(form,"仅影响符合当前姿态、时段和解锁条件的随机动作。追萤火虫与探头需要开启随机移动。")
    weights = {}
    grid = QGridLayout()
    grid.setHorizontalSpacing(12)
    grid.setVerticalSpacing(8)
    form.addRow(grid)
    from motion import EXTRAS
    random_keys = "stretch sit hair photo wish doze glow swing chin stand wave sulk sneak palm meteor transform chase peek".split()
    random_keys.extend(k for k in EXTRAS if k not in ("climb","hang","stepout"))
    for i,key in enumerate(random_keys):
        field = weights[key] = Choice()
        field.addItems(["关闭","常规","较多","频繁"])
        field.setCurrentIndex(pet.weights.get(key,1))
        grid.addWidget(QLabel(NAMES[key]),i//2,i%2*2)
        grid.addWidget(field,i//2,i%2*2+1)

    navigation = QButtonGroup(dialog)
    for index in range(tabs.count()):
        label = tabs.tabText(index)
        button = QPushButton("  "+label)
        button.setObjectName("nav")
        button.setCheckable(True)
        button.setFixedWidth(145)
        navigation.addButton(button,index)
        rail.addWidget(button)
    navigation.idClicked.connect(tabs.setCurrentIndex)
    tabs.currentChanged.connect(lambda i: navigation.button(i).setChecked(True))
    navigation.button(0).setChecked(True)
    rail.addStretch()
    companion_time = QLabel(f"已陪伴 {minutes//60} 小时 {minutes%60} 分钟")
    companion_time.setObjectName("note")
    companion_time.setAlignment(Qt.AlignmentFlag.AlignCenter)
    rail.addWidget(companion_time)
    def apply_theme():
        dialog.setStyleSheet(style(theme.currentIndex()))
        for i in range(tabs.count()):
            navigation.button(i).setIcon(symbol(tabs.tabText(i),"#51bfa8" if dark(theme.currentIndex()) else "#287c70"))
        render_preview()
        sample_bubble()
    theme.currentIndexChanged.connect(apply_theme)
    apply_theme()
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
    buttons.button(QDialogButtonBox.StandardButton.Save).setText("保存设置")
    buttons.button(QDialogButtonBox.StandardButton.Save).setObjectName("primary")
    buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("关闭")
    def snapshot():
        result = {}
        for key, widget in boxes.items():
            if isinstance(widget, QCheckBox):
                value = widget.isChecked()
            elif isinstance(widget, QLineEdit):
                value = widget.text().strip()
            elif isinstance(widget, QButtonGroup):
                value = widget.checkedId()
            elif isinstance(widget,QComboBox):
                value = widget.currentIndex()
            else:
                value = widget.value()
            result[key] = value
        result["size"] = [200,260,330][size.currentIndex()]
        result["hotkey"] = shortcut.currentText()[-1] if shortcut.currentIndex() else ""
        result["weights"] = json.dumps({k:w.currentIndex() for k,w in weights.items() if w.currentIndex()!=1})
        result["ring"] = " ".join(list(ring_keys)[w.currentIndex()] for w in rings)
        return result
    initial = snapshot()
    dialog.dirty = lambda: snapshot()!=initial or auto.isChecked()!=original
    reset = buttons.addButton("恢复默认",QDialogButtonBox.ButtonRole.ResetRole)
    def defaults():
        for key,widget in boxes.items():
            if key in ("birthday","nickname"):
                continue
            value = DEFAULTS.get(key,1)
            if isinstance(widget,QCheckBox):
                widget.setChecked(value)
            elif isinstance(widget,QButtonGroup):
                widget.button(value).setChecked(True)
            elif isinstance(widget,QComboBox):
                widget.setCurrentIndex(value)
            else:
                widget.setValue(value)
        for field,key in zip(rings,DEFAULTS["ring"].split()):
            field.setCurrentIndex(list(ring_keys).index(key))
        for field in weights.values():
            field.setCurrentIndex(1)
        shortcut.setCurrentIndex(0)
        render_preview()
    reset.clicked.connect(defaults)
    def export_config():
        from PySide6.QtWidgets import QFileDialog
        from PySide6.QtCore import QSaveFile, QIODevice
        path,_ = QFileDialog.getSaveFileName(dialog,"导出设置","流萤设置.json","JSON (*.json)")
        if not path:
            return
        target = QSaveFile(path)
        payload = json.dumps({"version":1,"options":snapshot()},ensure_ascii=False,indent=2).encode()
        if (not target.open(QIODevice.OpenModeFlag.WriteOnly) or target.write(payload)!=len(payload)
                or not target.commit()):
            QMessageBox.warning(dialog,"导出失败",target.errorString())

    def import_config():
        from PySide6.QtWidgets import QFileDialog
        path,_ = QFileDialog.getOpenFileName(dialog,"导入设置","","JSON (*.json)")
        if not path:
            return
        try:
            if Path(path).stat().st_size > 131072:
                raise ValueError
            data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
            if data["version"]!=1 or not isinstance(data["options"],dict):
                raise ValueError
            values = dict(initial)
            values.update(data["options"])
            if any(type(values[k]) is not type(v) for k,v in initial.items()):
                raise ValueError
            choices = values["ring"].split()
            rates = active_weights(values["weights"])
            if (len(choices)!=8 or any(key not in ring_keys for key in choices)
                    or any(k not in weights or type(v)!=int or v not in range(4) for k,v in rates.items())
                    or values["hotkey"] not in [""]+[chr(i) for i in range(65,91)]
                    or values["size"] not in (200,260,330) or len(values["nickname"])>12):
                raise ValueError
            if values["birthday"]:
                datetime.strptime("2000-"+values["birthday"],"%Y-%m-%d")
            for k,w in boxes.items():
                if k=="size":
                    continue
                if isinstance(w,(QSlider,QSpinBox)) and not w.minimum()<=values[k]<=w.maximum():
                    raise ValueError
                if isinstance(w,QComboBox) and values[k] not in range(w.count()):
                    raise ValueError
                if isinstance(w,QButtonGroup) and w.button(values[k]) is None:
                    raise ValueError
        except (ValueError,TypeError,KeyError,OSError,RecursionError,OverflowError):
            QMessageBox.warning(dialog,"导入失败","请检查文件格式或设置范围。原有设置未改变。")
            return
        for k,w in boxes.items():
            if k=="size":
                w.setCurrentIndex([200,260,330].index(values[k]))
            elif isinstance(w,QCheckBox):
                w.setChecked(values[k])
            elif isinstance(w,QLineEdit):
                w.setText(values[k])
            elif isinstance(w,QButtonGroup):
                w.button(values[k]).setChecked(True)
            elif isinstance(w,QComboBox):
                w.setCurrentIndex(values[k])
            else:
                w.setValue(values[k])
        for field,key in zip(rings,choices):
            field.setCurrentIndex(list(ring_keys).index(key))
        for key,field in weights.items():
            field.setCurrentIndex(rates.get(key,1))
        shortcut.setCurrentIndex(ord(values["hotkey"])-64 if values["hotkey"] else 0)
        render_preview()
        QMessageBox.information(dialog,"设置已载入","请检查修改，点击保存设置后生效。")

    for label,callback in [("导出设置",export_config),("导入设置",import_config)]:
        control = buttons.addButton(label,QDialogButtonBox.ButtonRole.ActionRole)
        control.setToolTip("仅包含偏好、称呼和生日，不含登录启动、收藏及陪伴记录")
        control.clicked.connect(callback)

    def validate():
        value = boxes["birthday"].text().strip()
        if value:
            try:
                birthday = datetime.strptime("2000-"+value, "%Y-%m-%d")
                boxes["birthday"].setText(birthday.strftime("%m-%d"))
            except ValueError:
                QMessageBox.warning(dialog, "请检查生日", "请填写有效的月日，例如 03-07。")
                return
        key = snapshot()["hotkey"]
        if key != initial["hotkey"] and not pet.bind_key(key):
            pet.bind_key(initial["hotkey"])
            QMessageBox.warning(dialog,"快捷键已被占用","请换一个组合键。")
            return
        dialog.accept()
    buttons.accepted.connect(validate)
    buttons.rejected.connect(dialog.reject)
    root.addWidget(buttons)
    for btn in dialog.findChildren(QPushButton):
        btn.setAutoDefault(False)
    if show_gallery:
        tabs.setCurrentIndex(3)
    dialog.resize(QSize(862,642).boundedTo(pet.screen().availableSize()-QSize(18,54)))
    if dialog.exec():
        if auto.isEnabled() and original != auto.isChecked():
            try:
                startup(auto.isChecked())
            except OSError as error:
                QMessageBox.warning(pet, "无法修改启动设置", str(error))
        values = snapshot()
        size_value = values.pop("size")
        if size_value != pet.pet_size:
            pet.resize_pet(size_value)
        for key,value in values.items():
            if key in ("water", "break") and value != pet.options[key]:
                pet.due[key] = time.monotonic() + value*60 if value else 0
            pet.options[key] = value
            pet.settings.setValue(key, value)
        if not pet.options["edge_motion"] and pet.hanging:
            pet.interact("land")
        pet.checkpoint()
        pet.apply_theme()
        pet.weights = json.loads(pet.options["weights"])
        pet.setWindowOpacity(pet.options["opacity"]/100)
        if not pet.options["bubbles"]:
            pet.message = ""
        pet.timer.setInterval(round(1000/pet.options["fps"]))
        pet.next_idle = time.monotonic() + pet.idle_delay()
        if not pet.options["windows"]:
            pet.ledge = None
    dialog.deleteLater()
