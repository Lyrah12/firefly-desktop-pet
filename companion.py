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
                               QGridLayout, QProgressBar)
from panel import Choice, style, symbol, dark, gallery, NAMES

from PySide6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QFormLayout,
                               QMessageBox, QSpinBox)

WINDOWS = sys.platform == "win32"
DEFAULTS = {"chat_gestures":True,"topics":0,"voice":False,"voice_volume":55,"voice_gap":15,"soft_sounds":True,"updates":False,"hang_style":0,"learn":True,"weather":False,"coords":"","lines":"{}","talk_gap":100,
            "area_left":0,"area_right":100,"area_top":0,"area_bottom":100,"limit_area":False,
            "avoid":False,"per_display":True,"battery_saver":True,"audio":False,"volume":25,
            "ambient_volume":15,"mute_night":True,"ambience":0,"custom_color":"#216b60",
            "accent":0, "typing":True, "bubble_style":0, "reduce_motion":False,
            "action_key":"", "feed_key":"", "busy_mode":True, "context": True, "particles": 80, "trail": True, "affection": True, "sleep_fx": True,
            "burst": True, "night": True, "edge_motion": True, "soft_fullscreen": True,
            "precise": True, "recovery": True, "follow": True, "snap": True, "routine": True, "fullscreen": False,
            "auto_perch":False, "windows": False, "wander": False, "holidays": False, "nickname": "", "birthday": "",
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
    def __init__(self, text):
        super().__init__(text)
        from PySide6.QtCore import QVariantAnimation
        self.slide = QVariantAnimation(self)
        self.slide.setDuration(140)
        self.slide.valueChanged.connect(lambda _: self.update())
        self.toggled.connect(self.animate)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def animate(self, on):
        self.slide.stop()
        if self.isVisible() and not getattr(self.window(),"reduced",False):
            self.slide.setStartValue(float(not on))
            self.slide.setEndValue(float(on))
            self.slide.start()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setOpacity(1 if self.isEnabled() else .48)
        y = (self.height()-20)//2
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(getattr(self.window(),"accent","#239681") if self.isChecked() else "#92aaa9"))
        painter.drawRoundedRect(3,y,36,20,10,10)
        painter.setBrush(QColor("white"))
        position = self.slide.currentValue() if self.slide.state()==self.slide.State.Running else int(self.isChecked())
        painter.drawEllipse(round(6+16*position),y+3,14,14)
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
    reduced = False

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self,"adapt"):
            self.adapt()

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
    from PySide6.QtWidgets import QColorDialog,QFileDialog
    from panel import colors
    from habits import load_lines
    import preferences_store as store
    dialog = SettingsDialog(pet)
    dialog.setWindowTitle("流萤 · 陪伴中心")
    dialog.setStyleSheet(style(pet.options["theme"]))
    root = QVBoxLayout(dialog)
    root.setSizeConstraint(root.SizeConstraint.SetNoConstraint)
    dialog.setMinimumSize(620,440)
    root.setContentsMargins(16,14,16,12)
    body = QHBoxLayout()
    body.setSpacing(16)
    root.addLayout(body,1)
    rail = QVBoxLayout()
    rail.setSpacing(5)
    body.addLayout(rail)
    search = QLineEdit()
    search.setPlaceholderText("搜索设置")
    search.setClearButtonEnabled(True)
    search.setFixedWidth(146)
    rail.addWidget(search)
    class Portrait(QLabel):
        def paintEvent(self,event):
            super().paintEvent(event)
            painter = QPainter(self)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(Qt.PenStyle.NoPen)
            for x,y,r in ((.18,.35,3),(.26,.68,1),(.76,.23,1),(.83,.52,3),(.12,.78,1),(.72,.81,2)):
                painter.save()
                painter.translate(self.width()*x,self.height()*y)
                painter.setBrush(QColor("#dbac5f" if r>1 else "#42bcab"))
                painter.drawEllipse(QRectF(-r,-r/3,2*r,2*r/3))
                painter.drawEllipse(QRectF(-r/3,-r,2*r/3,2*r))
                painter.restore()
            painter.end()
    avatar = Portrait()
    avatar.setObjectName("portrait")
    avatar.setAlignment(Qt.AlignmentFlag.AlignCenter)
    portrait = pet.frames["stand"][0]
    icon = portrait.scaledToHeight(156,Qt.TransformationMode.SmoothTransformation)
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
    meter = QProgressBar()
    meter.setObjectName("meter")
    meter.setTextVisible(False)
    meter.setAccessibleName("好感度进度")
    rail.addWidget(meter)
    rail.addSpacing(4)
    companion_time = QLabel()
    companion_time.setObjectName("note")
    companion_time.setAlignment(Qt.AlignmentFlag.AlignCenter)
    tabs = QTabWidget()
    tabs.tabBar().hide()
    body.addWidget(tabs,1)
    forms = []
    def section(name):
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        tabs.addTab(scroll,name)
        page = QWidget()
        page.setObjectName("inner")
        scroll.setWidget(page)
        stack = QVBoxLayout(page)
        stack.setContentsMargins(0,0,5,0)
        stack.setSpacing(10)
        stack.setAlignment(Qt.AlignmentFlag.AlignTop)
        return card(stack,name)

    def card(stack,name):
        widget = QWidget()
        widget.setObjectName("card")
        stack.addWidget(widget)
        form = QFormLayout(widget)
        forms.append(form)
        form.setContentsMargins(18,16,18,16)
        form.setHorizontalSpacing(20)
        form.setVerticalSpacing(8)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        heading(form,name)
        return form

    def heading(form,text):
        label = QLabel(text)
        label.setObjectName("stat")
        label.setContentsMargins(0,3,0,2)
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
    presets = QHBoxLayout()
    presets.setSpacing(8)
    profiles = {
        "工作": dict(intensity=0,interval=120,focus=45,water=60,wander=False,soft_fullscreen=True,economy=True),
        "学习": dict(intensity=0,interval=90,focus=25,water=45,wander=False,soft_fullscreen=True,economy=False),
        "休闲": dict(intensity=2,interval=35,focus=25,water=0,wander=True,soft_fullscreen=False,economy=False),
        "睡眠": dict(intensity=0,interval=600,water=0,wander=False,soft_fullscreen=True,economy=True,routine=True)
    }
    def preset(name):
        for k,v in profiles[name].items():
            widget = boxes[k]
            if isinstance(widget,QButtonGroup):
                widget.button(v).setChecked(True)
            elif isinstance(widget,QCheckBox):
                widget.setChecked(v)
            else:
                widget.setValue(v)
        render_preview()
        describe.setText("已套用"+name+"，保存后生效。可继续调整各项参数。")
    for name in profiles:
        btn = QPushButton(name)
        profile = profiles[name]
        btn.setToolTip(f"互动间隔 {profile['interval']} 秒 · 喝水提醒 "+(f"{profile['water']} 分钟" if profile["water"] else "关闭"))
        btn.clicked.connect(lambda _,n=name:preset(n))
        presets.addWidget(btn)
    form.addRow(presets)
    describe = note_row(form,"情景预设会调整互动频率、提醒和性能。保存后生效。")
    stack = form.parentWidget().parentWidget().layout()
    form = card(stack,"鼠标互动")
    switch(form,"follow","视线跟随附近的鼠标")
    switch(form,"quick","立即摸头（双击也会先摸头）")
    switch(form,"precise","允许鼠标穿过角色周围的透明区域")
    form = card(stack,"桌面行为")
    switch(form,"snap","拖到底部自动坐下")
    switch(form,"windows","拖到窗口上沿时跟随窗口")
    switch(form,"auto_perch","空闲时在附近的前台窗口上沿休息")
    boxes["auto_perch"].setEnabled(boxes["windows"].isChecked())
    boxes["windows"].toggled.connect(boxes["auto_perch"].setEnabled)
    switch(form,"wander","允许随机移动、追萤火虫和探头")
    switch(form,"edge_motion","边缘吸附、探头互动和顶部悬挂")
    hanging=combo(form,"hang_style","顶部悬挂样式",["双手抓环","腰绳悬挂"])
    hanging.setEnabled(boxes["edge_motion"].isChecked())
    boxes["edge_motion"].toggled.connect(hanging.setEnabled)
    preview_hang=QPushButton("预览悬挂样式")
    form.addRow(preview_hang)
    note_row(form,"挂在顶部时，右键 → 位置与显示 → 顶部悬挂样式，可直接切换。")
    form = card(stack,"作息与陪伴")
    switch(form,"routine","按时段活动、离开后迎接")
    switch(form,"context","解锁、深夜与低电量时问候")
    form = card(stack,"减少打扰")
    switch(form,"fullscreen","全屏时自动隐藏")
    switch(form,"soft_fullscreen","全屏时减少打扰")
    def fullscreen_state(on):
        boxes["soft_fullscreen"].setEnabled(not on)
        boxes["soft_fullscreen"].setText("全屏时减少打扰"+("（已优先隐藏）" if on else ""))
    boxes["fullscreen"].toggled.connect(fullscreen_state)
    fullscreen_state(boxes["fullscreen"].isChecked())
    switch(form,"busy_mode","连续输入时减少打扰")
    form = card(stack,"系统与性能")
    auto = Switch("登录 Windows 时启动")
    try:
        original = startup()
        auto.setChecked(original)
        auto.setEnabled(WINDOWS and "--smoke-test" not in sys.argv)
    except OSError:
        original = False
        auto.setEnabled(False)
    form.addRow(auto)
    switch(form,"economy","节能模式 · 降低帧率并关闭环境光")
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
    note.setWordWrap(True)
    size = slider_row(form,"size","桌宠大小",160,400,pet.pet_size," px")
    preview = QLabel()
    preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
    form.addRow(preview)
    def render_preview():
        canvas = QPixmap(720,268)
        canvas.setDevicePixelRatio(2)
        canvas.fill(Qt.GlobalColor.transparent)
        painter = QPainter(canvas)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        height = min(130,size.value()*.37)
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
    size.valueChanged.connect(render_preview)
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
    heading(form,"智能对话 · DeepSeek")
    import chat
    config_button = QPushButton("设置 API Key 和模型")
    form.addRow(config_button)
    key_status = note_row(form,"")
    def show_api_status():
        state = "已保存密钥" if pet.settings.contains(chat.SECRET) else "尚未设置密钥"
        key_status.setText(f"{state} · {pet.chat.model()}。对话配置单独保存。点击气泡或右键「陪她玩 → 和流萤聊聊」开始聊天。")
    def api_settings():
        chat.configure(pet,dialog)
        show_api_status()
    config_button.clicked.connect(api_settings)
    show_api_status()
    import chat_memory
    memory_button = QPushButton("管理称呼、风格与记忆")
    memory_button.clicked.connect(lambda:chat_memory.edit(pet.chat,dialog))
    form.addRow(memory_button)
    switch(form,"chat_gestures","聊天时配合已有动作")
    combo(form,"topics","主动聊聊",["关闭","每 30 分钟","每 60 分钟","每 120 分钟"])
    note_row(form,"主动话题由本地选择，点击气泡后自行发送才会联网。聊天与记忆单独保存，跨会话记忆默认关闭。")
    heading(form,"对话与习惯")
    switch(form,"learn","在本机记录作息与专注习惯")
    slider_row(form,"talk_gap","自动对话最短间隔",0,600,pet.options["talk_gap"]," 秒")
    note_row(form,"设为 0 关闭动作台词，保留提醒。习惯记录包含启动和互动时段、上次在线时间与专注统计。")
    lines=boxes["lines"]=QLineEdit(dialog)
    lines.setMaxLength(262144)
    lines.setText(pet.options["lines"])
    lines.hide()
    loader=QPushButton("载入对话包")
    clear_lines=QPushButton("使用内置台词")
    def pick_lines():
        path,_=QFileDialog.getOpenFileName(dialog,"载入对话包","","JSON (*.json)")
        if not path:
            return
        try:
            lines.setText(load_lines(Path(path),NAMES))
        except (ValueError,TypeError,RecursionError,OSError):
            QMessageBox.warning(dialog,"载入失败","请检查动作编号与台词格式，每句最多 36 字。")
    loader.clicked.connect(pick_lines)
    clear_lines.clicked.connect(lambda:lines.setText("{}"))
    form.addRow(loader,clear_lines)
    detail=note_row(form,"")
    def line_count():
        detail.setText(f"自定义台词覆盖 {len(json.loads(lines.text()))} 项动作。其余动作使用内置台词。")
    lines.textChanged.connect(line_count)
    line_count()
    switch(form,"weather","联网获取天气提示（Open-Meteo）")
    coords=boxes["coords"]=QLineEdit(pet.options["coords"])
    coords.setPlaceholderText("纬度,经度  如 39.9,116.4")
    coords.setMaxLength(40)
    form.addRow("天气坐标",coords)
    note_row(form,"仅在开启后每小时向 Open-Meteo 发送一次保留一位小数的坐标。无自动定位。来源 open-meteo.com，CC BY 4.0。")
    gallery_page=gallery(pet,hanging)
    tabs.addTab(gallery_page,"动作图鉴")
    def show_hang():
        tabs.setCurrentWidget(gallery_page)
        gallery_page.preview_hang()
    preview_hang.clicked.connect(show_hang)
    form = section("外观")
    theme = combo(form,"theme","界面主题",["跟随系统","月光白","星夜蓝","晨曦","暮色","星海","森林"])
    accent = combo(form,"accent","强调色",["萤火青","星海蓝","鸢尾紫","琥珀金","自定义"])
    custom=boxes["custom_color"]=QLineEdit(pet.options["custom_color"])
    custom.setReadOnly(True)
    pick=QPushButton("选择颜色")
    def pick_accent():
        color=QColorDialog.getColor(QColor(custom.text()),dialog,"选择强调色")
        if color.isValid():
            custom.setText(color.name())
            accent.setCurrentIndex(4)
    pick.clicked.connect(pick_accent)
    form.addRow(pick,custom)
    slider_row(form,"opacity","桌宠不透明度",30,100,pet.options["opacity"],"%")
    switch(form,"ambient","柔光与自适应描边")
    switch(form,"bubbles","显示对话和提醒气泡")
    combo(form,"bubble_style","气泡主题",["跟随界面","月光白","星夜蓝","暖茶金"])
    switch(form,"typing","逐字显示对话")
    slider_row(form,"bubble_alpha","气泡不透明度",30,100,pet.options["bubble_alpha"],"%")
    slider_row(form,"font_px","气泡字号",12,19,pet.options["font_px"]," px")
    bubble = QLabel()
    bubble.setAlignment(Qt.AlignmentFlag.AlignCenter)
    form.addRow(bubble)
    def sample_bubble():
        on = boxes["bubbles"].isChecked()
        for k in ("bubble_alpha","bubble_style","typing","font_px"):
            boxes[k].setEnabled(on and (k!="typing" or not getattr(dialog,"reduced",False)))
        bubble.setText("今天也一起加油吧！" if on else "气泡已关闭")
        alpha = boxes["bubble_alpha"].value()
        px = boxes["font_px"].value()
        from panel import bubble_colors
        bg,fg,edge = bubble_colors(dict(theme=theme.currentIndex(),accent=accent.currentIndex(),bubble_style=boxes["bubble_style"].currentIndex(),custom_color=custom.text()))
        color = ",".join(map(str,QColor(bg).getRgb()[:3]))
        bubble.setStyleSheet(f"background:rgba({color},{alpha}%);color:{fg};font-size:{px}px;padding:14px;border:1px solid {edge};border-radius:16px")
    boxes["bubble_style"].currentIndexChanged.connect(sample_bubble)
    for key in ("bubble_alpha","font_px"):
        boxes[key].valueChanged.connect(sample_bubble)
    boxes["bubbles"].toggled.connect(sample_bubble)
    note_row(form,"长句会自动缩小字号。关闭气泡后，专注照常统计，喝水和活动提醒也将静音。")
    heading(form,"互动特效")
    switch(form,"reduce_motion","减少动态效果与界面过渡")
    dialog.reduced = boxes["reduce_motion"].isChecked()
    boxes["reduce_motion"].toggled.connect(lambda on:setattr(dialog,"reduced",on))
    slider_row(form,"particles","特效强度",0,100,pet.options["particles"],"%")
    boxes["reduce_motion"].toggled.connect(sample_bubble)
    for key,label in [("trail","拖动星光尾迹"),("affection","摸头爱心"),("sleep_fx","睡眠符号"),
                      ("burst","星光粒子"),("night","夜间减弱环境光")]:
        switch(form,key,label)
    def effects_state(on):
        for key in ("affection","trail","sleep_fx","burst"):
            boxes[key].setEnabled(not on)
    boxes["reduce_motion"].toggled.connect(effects_state)
    effects_state(dialog.reduced)
    form = section("陪伴档案")
    from journal import journal
    journal(pet,form,heading,note_row,(mood,companion_time,meter))
    form = section("互动偏好")
    shortcuts = {}
    for key,text in [("hotkey","唤回并取消穿透"),("action_key","摸摸头"),("feed_key","投喂蛋糕")]:
        shortcut = shortcuts[key] = Choice()
        shortcut.addItems(["关闭"]+["Ctrl + Alt + "+chr(i) for i in range(65,91)])
        shortcut.setCurrentIndex(ord(pet.options[key])-64 if pet.options[key] else 0)
        form.addRow(text,shortcut)
    heading(form,"圆盘快捷操作")
    note_row(form,"点击对应方位更换操作。设置与图鉴也可从右键菜单打开。")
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
        x,y = [(1,0),(2,0),(2,1),(2,2),(1,2),(0,2),(0,1),(0,0)][i]
        field.setAccessibleName(["上","右上","右","右下","下","左下","左","左上"][i])
        field.setMinimumWidth(70)
        grid.addWidget(field,y,x)
    center = QLabel("圆盘")
    center.setAlignment(Qt.AlignmentFlag.AlignCenter)
    center.setObjectName("tile")
    grid.addWidget(center,1,1)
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

    form = section("声音与桌面")
    switch(form,"audio","开启声音")
    switch(form,"mute_night","夜间静音（22:00 至次日 07:00）")
    slider_row(form,"volume","互动音量",0,100,pet.options["volume"],"%")
    switch(form,"soft_sounds","使用轻柔互动音效")
    effects_preview = QComboBox()
    effects_preview.addItems(["圆盘","摸头","投喂","收藏","成就","专注","提起","落地","戳脸","掌心","流星","变身"])
    test_sound = QPushButton("试听音效")
    def preview_sound():
        from soundscape import NOTES
        if not (pet.quiet or pet.busy) and pet.isVisible():
            pet.sounds.play(list(NOTES)[effects_preview.currentIndex()],
                            (boxes["volume"].value(),boxes["soft_sounds"].isChecked()))
    test_sound.clicked.connect(preview_sound)
    form.addRow(test_sound,effects_preview)
    heading(form,"流萤语音")
    switch(form,"voice","互动时播放流萤中文语音")
    slider_row(form,"voice_volume","语音音量",0,100,pet.options["voice_volume"],"%")
    slider_row(form,"voice_gap","语音间隔",0,180,pet.options["voice_gap"]," 秒")
    from voices import controls as voice_controls
    voice_controls(pet,dialog,form,boxes,note_row)
    note_row(form,"右键「流萤语音」可分类点播、收藏。自动播放需同时开启声音和互动语音，仅可选择四条日常原声。来源为米游社「开拓者笔记」流萤图鉴。")
    heading(form,"环境声")
    combo(form,"ambience","环境声",["关闭","星光轻鸣","白噪声"])
    slider_row(form,"ambient_volume","环境音量",0,100,pet.options["ambient_volume"],"%")
    note_row(form,"安静模式、忙碌或隐藏时静音。互动音效优先使用本地 WAV，其次使用轻柔音效，关闭轻柔音效后可用 Windows 音效。")
    heading(form,"桌面活动范围")
    switch(form,"per_display","切换屏幕时恢复上次位置和大小")
    switch(form,"avoid","鼠标在旁边的窗口停留时自动让开")
    switch(form,"limit_area","限制自主移动范围")
    for k,label,lo,hi in [("area_left","左边界",0,90),("area_right","右边界",10,100),
                          ("area_top","上边界",0,90),("area_bottom","下边界",10,100)]:
        slider_row(form,k,label,lo,hi,pet.options[k],"%")
        boxes[k].setEnabled(boxes["limit_area"].isChecked())
        boxes["limit_area"].toggled.connect(boxes[k].setEnabled)
    from workspace import AreaEditor
    editor = AreaEditor(boxes,pet.screen().availableGeometry())
    editor.setEnabled(boxes["limit_area"].isChecked())
    boxes["limit_area"].toggled.connect(editor.setEnabled)
    form.addRow(editor)
    note_row(form,"在上图拖出矩形，或用滑块微调。按工作区从左至右、从上至下的百分比计算。区域过小时按桌宠窗口大小扩展。手动拖动不受限。")
    switch(form,"battery_saver","使用电池供电时自动节能")
    form = section("使用指南")
    import releases
    switch(form,"updates","每天检查 GitHub 正式版本")
    latest = getattr(pet,"latest_version","")
    release_button = QPushButton(f"新版本 {latest} · GitHub" if latest else "前往 GitHub 发布页")
    release_button.clicked.connect(releases.open_releases)
    form.addRow(release_button)
    note_row(form,"开启后每日最多请求一次 GitHub API，仅提示新版本。GitHub 会收到 IP 地址等常规连接信息。")
    from soundscape import media_dir
    sound_path=note_row(form,"本地音效目录（可选）\n"+str(media_dir()))
    from PySide6.QtWidgets import QSizePolicy
    sound_path.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Preferred)
    sound_path.setToolTip(str(media_dir()))
    sound_path.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    for title_text,description in [
        ("摸头与戳脸","单击头部摸头，站立时点脸颊。连续戳三次后，再摸摸头试试。"),
        ("打开圆盘","双击脸颊以外的位置打开圆盘。右键可找到全部功能。"),
        ("拖动与吸附","按住角色拖向左右边缘可探头，顶部中央可悬挂，底部可坐下。"),
        ("找回流萤","单击托盘图标恢复显示并关闭鼠标穿透。右键 → 位置与显示，可回到主屏幕。"),
        ("保存与备份","收藏、专注和桌面播放即时生效。其他设置需要保存。更多菜单可单独导入偏好或恢复陪伴档案。"),
        ("流萤桌宠  ·  1.9.0","在记忆与提醒配置 DeepSeek，右键「流萤语音」分类点播。联网天气默认关闭。非官方同人作品。")]:
        heading(form,title_text)
        note_row(form,description)
    from home import dashboard
    home=dashboard(pet,tabs,section,card,note_row)
    navigation = QButtonGroup(dialog)
    for index in [home,*range(home)]:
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
    rail.addWidget(companion_time)
    def apply_theme():
        palette=colors(accent.currentIndex(),custom.text())
        dialog.accent=palette[0]
        dialog.setStyleSheet(style(theme.currentIndex(),accent.currentIndex(),custom.text()))
        for i in range(tabs.count()):
            navigation.button(i).setIcon(symbol(tabs.tabText(i),palette[int(dark(theme.currentIndex()))]))
        render_preview()
        sample_bubble()
    custom.textChanged.connect(apply_theme)
    accent.currentIndexChanged.connect(apply_theme)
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
        for k,field in shortcuts.items():
            result[k] = field.currentText()[-1] if field.currentIndex() else ""
        result["weights"] = json.dumps({k:w.currentIndex() for k,w in weights.items() if w.currentIndex()!=1})
        result["ring"] = " ".join(list(ring_keys)[w.currentIndex()] for w in rings)
        return result
    initial = snapshot()
    from PySide6.QtWidgets import QMenu,QCompleter,QGraphicsOpacityEffect,QSizePolicy
    from PySide6.QtCore import QPropertyAnimation
    import archive
    more = QPushButton("更多")
    menu = QMenu(more)
    more.setMenu(menu)
    reset = menu.addAction("恢复默认")
    pending = None
    def defaults():
        nonlocal pending
        pending = None
        for key,widget in boxes.items():
            if key in ("birthday","nickname"):
                continue
            value = DEFAULTS.get(key,260)
            if isinstance(widget,QCheckBox):
                widget.setChecked(value)
            elif isinstance(widget,QButtonGroup):
                widget.button(value).setChecked(True)
            elif isinstance(widget,QLineEdit):
                widget.setText(value)
            elif isinstance(widget,QComboBox):
                widget.setCurrentIndex(value)
            else:
                widget.setValue(value)
        for field,key in zip(rings,DEFAULTS["ring"].split()):
            field.setCurrentIndex(list(ring_keys).index(key))
        for field in weights.values():
            field.setCurrentIndex(1)
        for field in shortcuts.values():
            field.setCurrentIndex(0)
        render_preview()
    reset.triggered.connect(defaults)
    def export_config(full=False):
        from PySide6.QtWidgets import QFileDialog
        from PySide6.QtCore import QSaveFile, QIODevice
        path,_ = QFileDialog.getSaveFileName(dialog,"备份档案" if full else "导出设置","流萤完整备份.json" if full else "流萤设置.json","JSON (*.json)")
        if not path:
            return
        target = QSaveFile(path)
        data = {"version":1,"options":snapshot()}
        try:
            store.validate(data["options"],dict(DEFAULTS,size=260))
        except (ValueError,TypeError,KeyError):
            QMessageBox.warning(dialog,"无法导出","请先检查生日、天气坐标和活动范围。")
            return
        if data["options"]["birthday"]:
            try:
                datetime.strptime("2000-"+data["options"]["birthday"],"%Y-%m-%d")
            except ValueError:
                QMessageBox.warning(dialog,"请检查生日","请先填写有效的月日，例如 03-07。")
                return
        if full:
            try:
                data["journal"] = archive.collect(pet)
            except (ValueError,TypeError,KeyError,OverflowError,RecursionError):
                QMessageBox.warning(dialog,"备份失败","档案含无效记录，请检查本地数据。")
                return
        payload = json.dumps(data,ensure_ascii=False,indent=2).encode()
        if (not target.open(QIODevice.OpenModeFlag.WriteOnly) or target.write(payload)!=len(payload)
                or not target.commit()):
            QMessageBox.warning(dialog,"导出失败",target.errorString())

    def import_config(mode="settings",backup=None):
        nonlocal pending
        from PySide6.QtWidgets import QFileDialog
        path = None
        if backup is None:
            path,_ = QFileDialog.getOpenFileName(dialog,"导入设置","","JSON (*.json)")
        if not path and backup is None:
            return
        try:
            if path and Path(path).stat().st_size > 16*1024*1024:
                raise ValueError
            data = json.loads(backup if backup is not None else Path(path).read_text(encoding="utf-8-sig"))
            if data["version"]!=1 or not isinstance(data["options"],dict):
                raise ValueError
            if mode!="settings":
                archive.validate(data["journal"],{a for a,_,_ in pet.bond.achievements()})
                if pet.due["focus"] or pet.focus_paused:
                    QMessageBox.warning(dialog,"正在专注","请先结束本次专注，再恢复档案。")
                    return
            values = dict(initial)
            values.update(data["options"])
            if "context" in data["options"] and "busy_mode" not in data["options"]:
                values["busy_mode"] = values["context"]
            if any(type(values[k]) is not type(v) for k,v in initial.items()):
                raise ValueError
            store.validate(values,dict(DEFAULTS,size=260))
            choices = values["ring"].split()
            rates = active_weights(values["weights"])
            if (len(choices)!=8 or any(key not in ring_keys for key in choices)
                    or any(k not in weights or type(v)!=int or v not in range(4) for k,v in rates.items())
                    or any(values[k] not in [""]+[chr(i) for i in range(65,91)] for k in shortcuts)
                    or len(values["nickname"])>12):
                raise ValueError
            if values["birthday"]:
                datetime.strptime("2000-"+values["birthday"],"%Y-%m-%d")
            for k,w in boxes.items():
                if isinstance(w,(QSlider,QSpinBox)) and not w.minimum()<=values[k]<=w.maximum():
                    raise ValueError
                if isinstance(w,QComboBox) and values[k] not in range(w.count()):
                    raise ValueError
                if isinstance(w,QButtonGroup) and w.button(values[k]) is None:
                    raise ValueError
        except (ValueError,TypeError,KeyError,OSError,RecursionError,OverflowError):
            QMessageBox.warning(dialog,"导入失败","请检查文件格式或设置范围。原有设置未改变。")
            return
        if mode=="settings":
            pending = None
            update_status()
        if mode!="settings":
            pending = data["journal"]
            update_status()
            if mode=="journal":
                QMessageBox.information(dialog,"档案已载入","保存设置时确认替换档案。关闭可放弃。")
                return
        for k,w in boxes.items():
            if isinstance(w,QCheckBox):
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
        for k,field in shortcuts.items():
            field.setCurrentIndex(ord(values[k])-64 if values[k] else 0)
        render_preview()
        QMessageBox.information(dialog,"设置已载入","请检查修改，点击保存设置后生效。")

    for label,callback in [("导出设置",lambda:export_config()),("导入设置",lambda:import_config()),
                           ("完整备份",lambda:export_config(True)),("恢复完整备份",lambda:import_config("all")),
                           ("仅恢复陪伴档案和收藏",lambda:import_config("journal"))]:
        menu.addAction(label,callback)
    history=menu.addMenu("历史设置")
    for i,label in enumerate(("最近保存","前一次保存","更早一次保存")):
        raw=pet.settings.value(f"restore/{i}","")
        if raw:
            history.addAction(label,lambda checked=False,s=raw:import_config(backup=s))
    dialog.dirty = lambda: pending is not None or snapshot()!=initial or auto.isChecked()!=original

    def validate():
        value = boxes["birthday"].text().strip()
        if value:
            try:
                birthday = datetime.strptime("2000-"+value, "%Y-%m-%d")
                boxes["birthday"].setText(birthday.strftime("%m-%d"))
            except ValueError:
                QMessageBox.warning(dialog, "请检查生日", "请填写有效的月日，例如 03-07。")
                return
        values = snapshot()
        try:
            store.validate(values,dict(DEFAULTS,size=260))
        except (ValueError,TypeError,KeyError):
            QMessageBox.warning(dialog,"请检查设置","活动区域的左、上边界须小于右、下边界。天气坐标请填写有效的纬度和经度。")
            return
        if values["updates"] and not initial["updates"]:
            if QMessageBox.question(dialog,"开启版本检查？","每天最多连接一次 GitHub 检查新版本。确定启用吗？",
                                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                    QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:
                return
        if values["weather"] and (not initial["weather"] or initial["coords"]!=values["coords"]):
            if QMessageBox.question(dialog,"开启天气提示？","每小时向 Open-Meteo 发送一次保留一位小数的坐标。确定启用吗？",
                                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                    QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:
                return
        if pending is not None:
            if pet.due["focus"] or pet.focus_paused:
                QMessageBox.warning(dialog,"正在专注","请先结束专注。")
                return
            if QMessageBox.question(dialog,"确认恢复档案","将替换本机陪伴记录、成就、收藏和专注统计。建议先完整备份。确定继续吗？",
                                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                    QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:
                return
        if any(values[k]!=initial[k] for k in shortcuts) and not pet.bind_all(values):
            pet.bind_all(initial)
            QMessageBox.warning(dialog,"快捷键冲突","请使用不同且未被占用的组合键。")
            return
        if pending is not None:
            try:
                archive.restore(pet,pending)
            except (OSError,ValueError,TypeError,KeyError,OverflowError,RecursionError) as exc:
                pet.bind_all(initial)
                QMessageBox.warning(dialog,"恢复失败",str(exc) or "本地档案异常，请检查备份。")
                return
        dialog.accept()
    buttons.accepted.connect(validate)
    buttons.rejected.connect(dialog.reject)
    footer = QHBoxLayout()
    footer.addWidget(more)
    status = QLabel()
    status.setObjectName("note")
    footer.addWidget(status,1)
    footer.addWidget(buttons)
    root.addLayout(footer)
    save = buttons.button(QDialogButtonBox.StandardButton.Save)
    def update_status():
        dirty = dialog.dirty and dialog.dirty()
        save.setEnabled(bool(dirty))
        status.setText("待确认恢复档案" if pending is not None else "有未保存的修改" if dirty else
                       "收藏、专注与播放即时生效" if dialog.width()>690 else "设置已保存")
    # Keep state current even for programmatic changes (presets and imports).
    for widget in [*boxes.values(),*rings,*weights.values(),auto,*shortcuts.values()]:
        signal = (widget.toggled if isinstance(widget,QCheckBox) else widget.textChanged if isinstance(widget,QLineEdit)
                  else widget.idToggled if isinstance(widget,QButtonGroup) else widget.currentIndexChanged if isinstance(widget,QComboBox)
                  else widget.valueChanged)
        signal.connect(update_status)
    menu.triggered.connect(update_status)
    update_status()
    targets = {}
    for i in range(tabs.count()):
        page = tabs.widget(i)
        targets[tabs.tabText(i)] = (i,None)
        if isinstance(page,QScrollArea):
            for widget in page.findChildren(QWidget):
                if isinstance(widget,Switch) or isinstance(widget,QLabel) and not widget.wordWrap():
                    text = widget.text()
                    if text and len(text)<=28 and "<" not in text and widget.objectName()!="tile":
                        targets.setdefault(text,(i,widget))
    completer = QCompleter(list(targets),dialog)
    completer.setFilterMode(Qt.MatchFlag.MatchContains)
    search.setCompleter(completer)
    def jump(text):
        if not text:
            return
        match = text if text in targets else next((t for t in targets if text in t),None)
        if match is None:
            status.setText("没有找到相关设置")
            return
        index,widget = targets[match]
        tabs.setCurrentIndex(index)
        if widget is not None:
            tabs.widget(index).ensureWidgetVisible(widget,0,80)
        search.clear()
    completer.activated.connect(jump)
    search.returnPressed.connect(lambda:jump(search.text()))
    effect = QGraphicsOpacityEffect(tabs)
    effect.setOpacity(1.)
    effect.setEnabled(False)
    tabs.setGraphicsEffect(effect)
    fade = QPropertyAnimation(effect,b"opacity",tabs)
    fade.setDuration(150)
    fade.setStartValue(.62)
    fade.setEndValue(1.)
    fade.finished.connect(lambda:effect.setEnabled(False))
    def transition():
        if dialog.isVisible() and not dialog.reduced:
            fade.stop()
            effect.setEnabled(True)
            fade.start()
    tabs.currentChanged.connect(transition)
    def adapt():
        compact = dialog.height()<715
        avatar.setVisible(not compact)
        title.setVisible(dialog.height()>=510)
        mood.setVisible(dialog.height()>=510)
        companion_time.setVisible(dialog.height()>=555)
        rail.setSpacing(2 if compact else 5)
        for btn in navigation.buttons():
            btn.setFixedHeight(30 if compact else 37)
        for frm in forms:
            frm.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        preview.setMinimumWidth(0)
        preview.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Preferred)
        update_status()
    dialog.adapt = adapt
    adapt()
    for btn in dialog.findChildren(QPushButton):
        btn.setAutoDefault(False)
    tabs.setCurrentIndex(3 if show_gallery else home)
    dialog.resize(QSize(960,720).boundedTo(pet.screen().availableSize()-QSize(18,54)))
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
        if values["topics"]!=initial["topics"]:
            pet.habits.topic_since = time.monotonic()
        if values["updates"]!=initial["updates"]:
            pet.update_at = 0
            if not values["updates"] and getattr(pet,"update_reply",None) is not None:
                pet.update_reply.abort()
        if not values["windows"] or (not values["auto_perch"] and pet.auto_ledge==pet.ledge):
            pet.ledge = pet.auto_ledge = None
        if values["hang_style"]!=initial["hang_style"]:
            pet.set_hang_style(values["hang_style"])
        if not pet.options["edge_motion"] and pet.hanging:
            pet.interact("land")
        pet.checkpoint()
        pet.dialogue.pack=json.loads(pet.options["lines"])
        if values["coords"]!=initial["coords"] or values["weather"]!=initial["weather"]:
            pet.habits.weather=""
            pet.habits.next_request=0
            if pet.habits.pending is not None:
                pet.habits.pending.abort()
        if not pet.options["learn"]:
            pet.habits.absent=0
        if pet.options["limit_area"] and not initial["limit_area"] and not (pet.docked or pet.hanging or pet.peek_side or pet.ledge):
            from workspace import clamp,area
            pet.move(clamp(area(pet),pet.pos(),pet.size()))
        pet.sounds.sync()
        store.snapshot(pet.settings,dict(pet.options,size=pet.pet_size))
        pet.apply_theme()
        pet.weights = json.loads(pet.options["weights"])
        pet.setWindowOpacity(pet.options["opacity"]/100)
        if not pet.options["bubbles"]:
            pet.message = ""
            pet.pending_awards.clear()
            pet.intro_tips.clear()
        pet.timer.setInterval(round(1000/pet.options["fps"]))
        pet.next_idle = time.monotonic() + pet.idle_delay()
        if not pet.options["windows"]:
            pet.ledge = None
    dialog.deleteLater()
