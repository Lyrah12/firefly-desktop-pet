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
from panel import STYLE, gallery

from PySide6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QFormLayout,
                               QMessageBox, QSpinBox)

WINDOWS = sys.platform == "win32"
DEFAULTS = {"follow": True, "snap": True, "routine": True, "fullscreen": False,
            "windows": False, "wander": False, "holidays": False, "nickname": "", "birthday": "",
            "interval": 50, "radius": 420, "fps": 30, "effects": 3, "intensity": 1,
            "water": 0, "break": 0, "focus": 25}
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
            row.addWidget(spin,1)
    minus, plus = row.itemAt(0).widget(), row.itemAt(2).widget()
    def update(value):
        minus.setEnabled(value>spin.minimum())
        plus.setEnabled(value<spin.maximum())
    spin.valueChanged.connect(update)
    update(spin.value())
    form.addRow(label,row)


def preferences(pet, show_gallery=False):
    dialog = QDialog(pet)
    dialog.setWindowTitle("流萤 · 陪伴设置")
    dialog.setStyleSheet(STYLE)
    layout = QVBoxLayout(dialog)
    layout.setContentsMargins(20,16,20,16)
    title = QLabel("流萤   ·   "+pet.bond.mood(time.monotonic()))
    title.setObjectName("title")
    layout.addWidget(title)
    minutes = int(pet.bond.seconds/60)
    summary = QLabel(f"初见于 {pet.bond.first}     ·     已陪伴 {minutes//60} 小时 {minutes%60} 分钟")
    summary.setObjectName("note")
    layout.addWidget(summary)
    tabs = QTabWidget()
    layout.addWidget(tabs)
    def section(name):
        page = QWidget()
        tabs.addTab(page, name)
        form = QFormLayout(page)
        form.setContentsMargins(18,14,18,14)
        form.setHorizontalSpacing(26)
        form.setVerticalSpacing(13)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        return form
    form = section("日常")
    boxes = {}
    for key, label in [("follow", "视线跟随附近的鼠标"), ("snap", "拖到底部自动坐下"),
                       ("windows", "拖到普通窗口上沿时跟随窗口"), ("wander", "允许偶尔追萤火虫和探头"),
                       ("routine", "按时段活动、离开后迎接"), ("fullscreen", "全屏时自动隐藏")]:
        box = boxes[key] = QCheckBox(label)
        box.setChecked(pet.options[key])
        form.addRow(box)
    auto = QCheckBox("登录 Windows 时启动")
    try:
        original = startup()
        auto.setChecked(original)
        auto.setEnabled(WINDOWS and "--smoke-test" not in sys.argv)
    except OSError:
        original = False
        auto.setEnabled(False)
    form.addRow(auto)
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
    form = section("记忆与提醒")
    for key, label, placeholder in [("nickname","希望她怎么称呼你","可留空"),("birthday","生日","MM-DD，例如 03-07")]:
        edit = boxes[key] = QLineEdit(pet.options[key])
        edit.setMaxLength(12 if key=="nickname" else 5)
        edit.setPlaceholderText(placeholder)
        form.addRow(label,edit)
    holidays = boxes["holidays"] = QCheckBox("生日、纪念日与节日问候")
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
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
    buttons.button(QDialogButtonBox.StandardButton.Save).setText("保存设置")
    buttons.button(QDialogButtonBox.StandardButton.Save).setObjectName("primary")
    buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("关闭")
    def validate():
        value = boxes["birthday"].text().strip()
        if value:
            try:
                birthday = datetime.strptime("2000-"+value, "%Y-%m-%d")
                boxes["birthday"].setText(birthday.strftime("%m-%d"))
            except ValueError:
                QMessageBox.warning(dialog, "请检查生日", "请填写有效的月日，例如 03-07。")
                return
        dialog.accept()
    buttons.accepted.connect(validate)
    buttons.rejected.connect(dialog.reject)
    layout.addWidget(buttons)
    tabs.addTab(gallery(pet), "动作图鉴")
    if show_gallery:
        tabs.setCurrentIndex(3)
    dialog.resize(604, 530)
    if dialog.exec():
        if auto.isEnabled() and original != auto.isChecked():
            try:
                startup(auto.isChecked())
            except OSError as error:
                QMessageBox.warning(pet, "无法修改启动设置", str(error))
        for key, widget in boxes.items():
            if isinstance(widget, QCheckBox):
                value = widget.isChecked()
            elif isinstance(widget, QLineEdit):
                value = widget.text().strip()
            elif isinstance(widget, QButtonGroup):
                value = widget.checkedId()
            else:
                value = widget.value()
            if key in ("water", "break") and value != pet.options[key]:
                pet.due[key] = time.monotonic() + value*60 if value else 0
            pet.options[key] = value
            pet.settings.setValue(key, value)
        pet.timer.setInterval(round(1000/pet.options["fps"]))
        pet.next_idle = time.monotonic() + pet.idle_delay()
        if not pet.options["windows"]:
            pet.ledge = None
    dialog.deleteLater()
