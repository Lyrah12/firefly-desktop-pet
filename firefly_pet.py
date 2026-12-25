"""A small, offline Firefly companion. Run with Python + PySide6."""

import math
import json
import ctypes
import random
import sys
import time
from datetime import date
import desktop
import releases
import details
import suspension
from collections import deque
from bond import Bond, UNLOCKS
from panel import Ring, MENU, INK, PAPER, LINE, dark
from dialogue import Dialogue
from habits import Habits
from rhythm import Rhythm, Carry
from soundscape import Sounds
from workspace import Workspace, area as activity_area, clamp
import preferences_store as store

from PySide6.QtCore import QPoint, QPointF, QRectF, QSettings, Qt, QTimer, QTemporaryDir
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPainterPath
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon, QWidget


from PySide6.QtGui import QCursor, QRadialGradient, QPen, QActionGroup
from motion import Motion, load_frames, ROOT, EXTRAS, ALIGN, smooth, envelope, faces_right
from companion import migrate_actions, editing, battery_low, DEFAULTS, REMINDERS, fullscreen, idle_seconds, preferences


class FireflyPet(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("流萤桌宠")
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint
                            | Qt.WindowType.WindowStaysOnTopHint
                            | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setMouseTracking(True)
        self.carry = Carry()
        self.frames = load_frames()
        self.dark_wall = dark(0)
        if sys.platform == "win32" and "--smoke-test" not in sys.argv:
            from PySide6.QtGui import QImageReader
            from PySide6.QtCore import QSize
            path = ctypes.create_unicode_buffer(32768)
            if ctypes.windll.user32.SystemParametersInfoW(0x73,len(path),path,0) and path.value:
                reader = QImageReader(path.value)
                reader.setScaledSize(QSize(1,1))
                sample = reader.read()
                if not sample.isNull():
                    self.dark_wall = sample.pixelColor(0,0).lightness() < 128
        if "--smoke-test" in sys.argv:
            self.profile = QTemporaryDir()
            if not self.profile.isValid():
                raise RuntimeError("无法创建临时测试配置")
            self.settings = QSettings(self.profile.filePath("test.ini"), QSettings.Format.IniFormat)
        else:
            self.settings = QSettings("FireflyPet", "FireflyPet")
        self.repaired = store.recover(self.settings,dict(DEFAULTS,size=260))
        self.pet_size = int(self.settings.value("size", 260))
        self.started = time.monotonic()
        self.bond = Bond(self.settings, self.started)
        self.pending_awards = deque(maxlen=4)
        self.intro_tips = deque()
        self.award_stamp = None
        self.auto_ledge = None
        self.ledge = self.peek_origin = None
        self.travel = None
        self.edge_flip = False
        self.peek_side = 0
        self.hanging = False
        self.corner = 0
        self.retreat = self.peek_shift = self.head_turn = 0.
        self.entered_edge = self.started-2
        self.exit_shift = 0
        self.trail = deque(maxlen=20)
        self.blink_again = False
        self.blink_depth = 1.
        self.busy = self.low_power = self.unlocked = False
        self.next_warning = self.started+600
        self.working_until = self.surprise_until = 0.
        self.last_checkpoint = self.last_power = self.started
        self.edit_seconds = 0
        self.cursor_last = QCursor.pos()
        self.breeze = 0.
        self.track_at = self.started
        self.click_wait = QTimer(self)
        self.click_wait.setSingleShot(True)
        self.click_wait.timeout.connect(lambda: self.interact(self.pending_click))
        self.options = {k: self.settings.value(k, v, type=type(v)) for k, v in DEFAULTS.items()}
        if not self.settings.contains("busy_mode"):
            self.options["busy_mode"] = self.options["context"]
        if "--smoke-test" not in sys.argv:
            from PySide6.QtCore import QStandardPaths
            folder = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation)
            if releases.backup(self,folder) is False:
                self.intro_tips.append("升级备份失败，请从陪伴设置手动备份。")
        self.check_awards(silent=True)
        self.due = {k: self.started + 60*self.options[k] if self.options[k] else 0 for k in ("water", "break")}
        self.due["focus"] = 0
        self.focus_paused = 0
        self.focus_total = self.options["focus"]*60
        self.focus_notice = False
        self.weights = migrate_actions(self.options, self.settings)
        self.setWindowOpacity(self.options["opacity"]/100)
        self.auto_hidden = self.away = self.auto_sleep = False
        self.last_poke = self.last_feed = -100
        self.near_since = None
        self.next_look = self.started + 5
        self.pokes = self.meals = 0
        self.gaze = QPointF()
        self.tilt = self.speed = self.hair_angle = self.hair_velocity = 0.
        self.last_tick = self.started
        self.docked = self.settings.value("docked", False, type=bool)
        self.motion = Motion(self.started)
        self.pose, self.phase = "stand", 0
        self.next_idle = self.started + self.idle_delay()
        self.next_blink = self.started + random.uniform(3, 6)
        self.lids = 0.
        self.run_origin = None
        self.run_distance = 0
        self.habits = Habits(self)
        self.dialogue = Dialogue(self)
        self.rhythm = Rhythm(self.started)
        from chat import Chat
        self.chat = Chat(self)
        self.sounds = Sounds(self)
        self.on_battery = False
        self.power_at = 0
        self.workspace = Workspace(self)
        store.snapshot(self.settings,dict(self.options,size=self.pet_size))
        self.message = ""
        self.message_until = 0.0
        self.quiet = self.settings.value("quiet", False, type=bool)
        self.press_pos = None
        self.dragging = False
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.timeout.connect(self.tick)
        self.resize_pet(self.pet_size)
        screen = QApplication.primaryScreen().availableGeometry()
        self.move(int(self.settings.value("x", screen.right() - self.width() - 30)),
                  int(self.settings.value("y", screen.bottom() - self.height() - 20)))
        self.keep_on_screen()
        if self.docked:
            self.motion.rest = self.pose = "perch"
            self.place_on_edge()
        else:
            saved = self.settings.value("rest", "stand")
            if saved == "cuddle":  # Migrate the retired sleep pose.
                saved = "sleep"
            if saved in ("sit","perch","sleep"):
                self.motion.rest = self.pose = saved
                self.auto_sleep = self.settings.value("automaticSleep", False, type=bool)
                self.away = self.auto_sleep
        side = self.settings.value("peekSide", 0, type=int)
        if side in (-1,1) and not self.docked and self.motion.rest == "stand":
            self.pin_peek(side, self.screen().availableGeometry())
        if self.options["edge_motion"] and self.settings.value("hanging",False,type=bool):
            self.pin_top(self.screen().availableGeometry())
        self.menu = self.make_menu()
        self.apply_theme()
        QApplication.styleHints().colorSchemeChanged.connect(self.apply_theme)
        self.tray = None
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray = QSystemTrayIcon(self.windowIcon(), self)
            self.tray.setToolTip("流萤 · 右键打开菜单")
            self.tray.setContextMenu(self.menu)
            self.tray.activated.connect(self.tray_activated)
            self.tray.show()
        self.poll = QTimer(self)
        self.poll.timeout.connect(self.housekeeping)
        if "--smoke-test" not in sys.argv:
            self.poll.start(1000)
            if sys.platform=="win32":
                ctypes.windll.wtsapi32.WTSRegisterSessionNotification(ctypes.c_void_p(int(self.winId())),0)
            self.resume_checkpoint()
            if self.repaired and self.tray:
                self.tray.showMessage("流萤","已从可用备份或默认值修复异常设置。")
            if not self.bind_all(self.options):
                self.options["hotkey"] = self.options["action_key"] = self.options["feed_key"] = ""
                if self.tray:
                    self.tray.showMessage("流萤","唤回快捷键已被占用，请在互动偏好中重新选择。")
            if not self.settings.value("introduced", False, type=bool) and not self.quiet:
                self.message = "点点头或脸颊，双击打开圆盘。"
                self.intro_tips.extend(["拖到屏幕边缘，看看会发生什么。","右键进入陪伴设置，使用指南里还有更多玩法。"])
                self.message_until = self.started + 7
                self.settings.setValue("introduced", True)
            elif self.habits.absent>=86400 and not self.quiet and self.options["routine"]:
                self.message = self.address(f"好久不见，已经有 {self.habits.absent//86400} 天啦。")
                self.message_until=self.started+6

    def check_awards(self, silent=False):
        b = self.bond
        stamp = (b.day, int(b.seconds//60), b.interactions, b.total_focus, bool(b.log["seconds"]))
        if stamp != self.award_stamp or silent:
            self.award_stamp = stamp
            earned = b.awards()
            if earned and not silent and not self.quiet and self.options["bubbles"]:
                self.pending_awards.append("解锁成就 · "+"、".join(earned))

    def reset_position(self, persist=True):
        self.motion = Motion(time.monotonic())
        self.pose, self.phase = "stand", 0
        self.ledge = self.peek_origin = self.run_origin = self.travel = None
        self.hanging = self.docked = self.away = self.auto_sleep = False
        self.peek_side = self.retreat = self.peek_shift = self.exit_shift = self.corner = 0
        screen = QApplication.primaryScreen().availableGeometry()
        self.move(screen.right()-self.width()-30,screen.bottom()-self.height()-20)
        self.recover()
        if persist:
            self.save_position()

    def apply_theme(self):
        css = MENU
        if dark(self.options["theme"]):
            css = css.replace(PAPER,"#193440").replace(INK,"#e1f5ef").replace("#d2f1e8","#28655e").replace(LINE,"#50777a")
        self.menu.setStyleSheet(css)
        self.update()

    def make_menu(self):
        menu = QMenu(self)
        menu.setStyleSheet(MENU)
        fun = menu.addMenu("陪她玩")
        fun.addAction("和流萤聊聊",self.chat.open)
        fun.addSeparator()
        fun.addAction("摸摸头", lambda: self.interact("pet"))
        fun.addAction("喂橡木蛋糕卷", lambda: self.interact("feed"))
        fun.addSeparator()
        for label, key in [("晃晃腿", "swing"), ("看萤火虫", "glow"), ("挥挥手", "wave"),
                           ("整理头发", "hair"), ("戳脸", "pout"), ("拍照动作", "photo"),
                           ("对星星许愿", "wish")]:
            fun.addAction(label, lambda checked=False, a=key: self.interact(a))
        secret = fun.addAction("默契暗号",self.secret_gesture)
        def refresh_secret():
            score = self.bond.level()[1]
            secret.setEnabled(score>=20)
            secret.setText("知己 · 互赠星光" if score>=80 else "熟悉 · 眨眼暗号" if score>=20 else "眨眼暗号（20 点解锁）")
        fun.aboutToShow.connect(refresh_secret)
        refresh_secret()
        daily = menu.addMenu("日常动作")
        for label, action in [("坐下休息", "sit"), ("站起来", "stand"),
                              ("伸懒腰", "stretch"), ("小跑几步", "run")]:
            daily.addAction(label, lambda checked=False, key=action: self.interact(key))
        sleep = daily.addAction("睡觉", lambda: self.interact("wake" if self.motion.rest=="sleep" else "sleep"))
        daily.aboutToShow.connect(lambda: sleep.setText("叫醒" if self.motion.rest=="sleep" else "睡觉"))
        menu.addAction("动作图鉴", lambda: self.open_panel(True))
        from voices import add_voice_menu
        self.voice_menu = add_voice_menu(menu,self)
        menu.addSeparator()
        self.focus = menu.addAction("开始专注", self.toggle_focus)
        from PySide6.QtGui import QAction
        self.pause_action = QAction("暂停专注", self)
        self.pause_action.triggered.connect(self.pause_focus)
        self.pause_action.setVisible(False)
        quiet = menu.addAction("安静模式")
        quiet.setCheckable(True)
        quiet.setChecked(self.quiet)
        quiet.toggled.connect(self.set_quiet)
        display = menu.addMenu("位置与显示")
        display.addAction("坐到任务栏上", self.dock)
        display.addAction("从屏幕边缘探头", self.peek_edge)
        styles = display.addMenu("顶部悬挂样式")
        self.hang_group = QActionGroup(styles)
        for i,label in enumerate(("双手抓环","腰绳悬挂")):
            item=styles.addAction(label)
            item.setCheckable(True)
            item.setChecked(self.options["hang_style"]==i)
            self.hang_group.addAction(item)
            item.triggered.connect(lambda checked=False,index=i:self.set_hang_style(index))
        display.aboutToShow.connect(lambda:styles.setEnabled(self.options["edge_motion"]))
        next_screen = display.addAction("去下一块屏幕", self.next_screen)
        display.aboutToShow.connect(lambda: next_screen.setVisible(len(QApplication.screens())>1))
        display.addAction("回到主屏幕右下角", lambda: self.reset_position())
        display.addAction("记住休息位置",lambda:self.workspace.save(True))
        home=display.addAction("回到休息位置",lambda:self.workspace.go())
        display.aboutToShow.connect(lambda:home.setEnabled(bool(self.workspace.get())))
        display.addSeparator()
        sizes = display.addMenu("桌宠大小")
        group = self.size_group = QActionGroup(sizes)
        for label, size in [("小", 200), ("中", 260), ("大", 330)]:
            item = sizes.addAction(label, lambda checked=False, s=size: self.resize_pet(s))
            item.setCheckable(True)
            item.setData(size)
            item.setChecked(self.pet_size==size)
            group.addAction(item)
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.passthrough = display.addAction("鼠标穿透（托盘可关闭）")
            self.passthrough.setCheckable(True)
            self.passthrough.toggled.connect(self.toggle_input)
        menu.addAction("陪伴设置…", lambda: self.open_panel(False))
        menu.addSeparator()
        if QSystemTrayIcon.isSystemTrayAvailable():
            visibility = menu.addAction("隐藏到托盘", lambda: self.manual_hide() if self.isVisible() else self.restore())
            menu.aboutToShow.connect(lambda: visibility.setText("隐藏到托盘" if self.isVisible() else "显示桌宠"))
        menu.addAction("退出", QApplication.instance().quit)
        return menu

    def secret_gesture(self):
        score = self.bond.level()[1]
        if score>=20:
            self.interact("stars" if score>=80 else "wink")
            self.motion.queue.append("wish" if score>=80 else "wave")
            self.motion.heart_until = time.monotonic()+.92

    def open_panel(self, gallery=False):
        preferences(self, gallery)

    def idle_delay(self):
        return self.options["interval"] * random.uniform(.72,1.28) * (1.75,1,.64)[self.options["intensity"]]

    def set_hang_style(self,index):
        self.options["hang_style"]=index
        self.hang_group.actions()[index].setChecked(True)
        self.settings.setValue("hang_style",index)
        store.snapshot(self.settings,dict(self.options,size=self.pet_size))
        if self.hanging:
            self.pose="drowsy" if index else "stretch"
            self.entered_edge=time.monotonic()-.45
            self.update()

    def pin_top(self,area):
        self.hanging = True
        self.peek_side = 0
        self.peek_shift = 0
        self.pose = "drowsy" if self.options["hang_style"] else "stretch"
        self.move(max(area.left(),min(self.x(),area.right()+1-self.width())),area.top())
        self.entered_edge = time.monotonic()
        self.update()

    def peek_offset(self):
        # Leave the fingertips visible just inside the screen edge.
        return round(self.peek_side*(self.width()/2-self.pet_size*.245+self.retreat*self.pet_size*.105)
                     +self.peek_shift)

    def pin_peek(self, side, area):
        self.peek_side = side
        self.hanging = False
        self.corner = -1 if self.y() <= area.top()+10 else 1 if self.geometry().bottom() >= area.bottom()-10 else 0
        self.edge_flip = side > 0
        self.pose = "peek"
        x = area.left() if side < 0 else area.right()+1-self.width()
        self.move(x, max(area.top(), min(self.y(), area.bottom()+1-self.height())))
        self.update()

    def carry_reaction(self, mood, key):
        now = time.monotonic()
        self.bond.feeling, self.bond.mood_since, self.bond.until = mood, now, now+8
        if self.quiet or self.busy or self.concentrating or now < self.message_until:
            return
        line = self.dialogue.choose(key,now,False,self.options["intensity"])
        if line:
            self.message = self.address(line)
            self.message_until = now+2.6

    def finish_drag(self, point):
        screen = QApplication.screenAt(point) or self.screen()
        area = screen.availableGeometry()
        center = self.geometry().center().x()
        # Ignore the transparent margins. A cursor at the edge also counts
        # when the user grabbed the far side of the character.
        left = min(center-area.left()-self.pet_size*.40, point.x()-area.left())
        right = min(area.right()-center-self.pet_size*.40, area.right()-point.x())
        side = -1 if left < right else 1
        bottom = self.options["snap"] and self.geometry().bottom() >= area.bottom()-15
        self.move(max(area.left(), min(self.x(),area.right()+1-self.width())),
                  max(area.top(), min(self.y(),area.bottom()+1-self.height())))
        now = time.monotonic()
        drift = self.carry.release(now,area.bottom()-self.geometry().bottom(),self.pet_size)
        self.interact("land")
        top = point.y()-area.top() <= 18 or self.y() <= area.top()+2
        if self.options["edge_motion"] and top and min(left,right)>16:
            self.pin_top(area)
        elif min(left,right) <= 16 and not (bottom and area.bottom()-point.y() <= 16):
            self.interact("peek", automatic=True)
            self.entered_edge = time.monotonic()
            self.pin_peek(side, area)
        elif bottom:
            self.dock()
        elif self.options["windows"]:
            anchor = self.geometry().center()
            anchor.setY(self.geometry().bottom()-20-round(self.pet_size*.16))
            self.ledge = desktop.find_ledge(anchor)
            if self.ledge:
                self.interact("perch")
                desktop.follow(self)
        if drift and not self.hanging and self.motion.action=="land" and not self.options["reduce_motion"]:
            self.carry.coast = (now,self.pos(),clamp(area,self.pos()+drift,self.size()))
        self.save_position()

    def peek_edge(self, automatic=False):
        if self.motion.rest == "sleep":
            self.motion = Motion(time.monotonic())
        self.interact("peek", automatic)
        if self.peek_origin is None:
            self.peek_origin = self.pos()
        area = self.screen().availableGeometry()
        self.edge_flip = self.geometry().center().x() >= area.center().x()
        # Keep the window on the chosen screen, even at an internal monitor edge.
        self.peek_destination = area.right()+1-self.width() if self.edge_flip else area.left()

    def next_screen(self):
        screens = QApplication.screens()
        if len(screens) < 2:
            self.message = "" if self.quiet else "目前只有一块屏幕。"
            self.message_until = time.monotonic()+3
            return
        target=screens[(screens.index(self.screen())+1)%len(screens)]
        self.workspace.save()
        if self.options["per_display"] and self.workspace.go(target):
            return
        area = target.availableGeometry()
        self.hanging = False
        self.peek_side = 0
        self.ledge = self.peek_origin = self.run_origin = None
        src = self.screen().availableGeometry()
        self.motion = Motion(time.monotonic())
        direction = area.center()-src.center()
        horizontal = abs(direction.x()) >= abs(direction.y())
        def at_edge(bounds, sign):
            if horizontal:
                return bounds.topLeft()+QPoint(
                    bounds.width()-self.width() if direction.x()*sign>0 else 0,
                    max(0,bounds.height()-self.height()))
            return bounds.topLeft()+QPoint((bounds.width()-self.width())//2,
                bounds.height()-self.height() if direction.y()*sign>0 else 0)
        self.travel = (time.monotonic()+.18, self.pos(), at_edge(src,1), at_edge(area,-1),
                       area.center()-self.rect().center(), self.docked)
        self.docked = False
        self.motion.play("run",time.monotonic())

    def advance_travel(self, now):
        start, origin, exit_at, enter_at, destination, docked = self.travel
        u = max(0,(now-start)/1.68)
        if u >= 1:
            self.travel = None
            self.move(destination)
            self.keep_on_screen()
            if docked:
                self.dock()
            else:
                self.interact("wave")
                self.save_position()
            return
        a,b = (origin,exit_at) if u<.5 else (enter_at,destination)
        self.run_distance = b.x()-a.x()
        self.move(a+(b-a)*((u*2)%1))

    def set_quiet(self, value):
        self.quiet = value
        self.sounds.sync()
        self.settings.setValue("quiet", value)
        if value:
            self.intro_tips.clear()
            self.pending_awards.clear()
            self.message = ""
            self.message_until = 0

    def toggle_input(self, enabled):
        visible = self.isVisible()
        self.setWindowFlag(Qt.WindowType.WindowTransparentForInput, enabled)
        if sys.platform=="win32" and "--smoke-test" not in sys.argv:
            ctypes.windll.wtsapi32.WTSRegisterSessionNotification(ctypes.c_void_p(int(self.winId())),0)
        self.bind_all(self.options)
        if visible:
            self.show()

    def manual_hide(self):
        self.auto_hidden = False
        self.hide()

    def recover(self):
        if hasattr(self, "passthrough"):
            self.passthrough.setChecked(False)
        self.restore()

    def bind_all(self, options):
        keys = [options[k] for k in ("hotkey","action_key","feed_key")]
        active = [k for k in keys if k]
        if len(set(active))!=len(active):
            return False
        if sys.platform != "win32" or "--smoke-test" in sys.argv:
            return True
        user = ctypes.windll.user32
        hwnd = ctypes.c_void_p(int(self.winId()))
        for slot in range(71,74):
            user.UnregisterHotKey(hwnd,slot)
        for slot,key in enumerate(keys,71):
            if key and not user.RegisterHotKey(hwnd,slot,0x4003,ord(key)):
                for previous in range(71,slot):
                    user.UnregisterHotKey(hwnd,previous)
                return False
        return True

    def nativeEvent(self, kind, message):
        if sys.platform == "win32":
            from ctypes.wintypes import MSG
            msg = MSG.from_address(int(message))
            if msg.message == 0x2B1 and msg.wParam == 8:
                self.unlocked = True
            if (msg.message==0x84 and getattr(self,"options",{}).get("precise")
                    and getattr(self,"press_pos",None) is None and not getattr(self,"dragging",False)):
                pos = self.mapFromGlobal(QCursor.pos())
                if not self.solid_at(pos):
                    return True, -1
            if msg.message == 0x312 and msg.wParam in (72,73):
                action = "pet" if msg.wParam==72 else "feed"
                if self.isVisible() and not QApplication.activeModalWidget():
                    QTimer.singleShot(0,lambda: self.interact(action))
                return True, 0
            if msg.message == 0x312 and msg.wParam == 71:
                QTimer.singleShot(0, self.recover)
                return True, 0
        return super().nativeEvent(kind, message)

    def solid_at(self, pos):
        """Keep the translucent aura and trails out of the mouse target."""
        if self.on_bubble(pos):
            return True
        if not hasattr(self,"hit_map"):
            return True
        inverse, mask = self.hit_map
        local = inverse.map(QPointF(pos))
        x,y = round(local.x()),round(local.y())
        return any(mask.valid(x+dx,y+dy) and mask.pixelColor(x+dx,y+dy).alpha()>24
                   for dx,dy in ((0,0),(3,0),(-3,0),(0,3),(0,-3)))

    def checkpoint(self):
        remaining = self.focus_paused or max(0,self.due["focus"]-time.monotonic())
        if remaining and self.options["recovery"]:
            self.settings.setValue("pendingFocus",json.dumps([self.focus_total,remaining]))
        else:
            self.settings.remove("pendingFocus")

    def resume_checkpoint(self):
        raw = self.settings.value("pendingFocus","")
        if raw and self.options["recovery"]:
            try:
                total,left = json.loads(raw)
                if 0 < left <= total <= 14400:
                    self.focus_total = int(total)
                    self.focus_paused = left
                    self.update_focus(time.monotonic())
            except (ValueError, TypeError):
                self.settings.remove("pendingFocus")

    def shutdown(self):
        self.chat.clear()
        self.sounds.voice.stop()
        self.settings.remove("pendingFocus")
        self.habits.save()
        self.check_awards(silent=True)
        if sys.platform=="win32":
            ctypes.windll.wtsapi32.WTSUnRegisterSessionNotification(ctypes.c_void_p(int(self.winId())))
        self.save_position()

    @property
    def concentrating(self):
        return bool(self.due["focus"] and not self.focus_paused)

    def toggle_focus(self):
        now = time.monotonic()
        self.update_focus(now)
        if self.due["focus"] or self.focus_paused:
            self.due["focus"] = self.focus_paused = 0
        else:
            self.focus_total = self.options["focus"]*60
            self.due["focus"] = now + self.focus_total
            self.focus_notice = False
        self.update_focus(now)
        self.checkpoint()

    def pause_focus(self):
        now = time.monotonic()
        self.update_focus(now)
        if self.focus_paused:
            self.due["focus"] = now + self.focus_paused
            self.focus_paused = 0
        elif self.due["focus"]:
            self.focus_paused = self.due["focus"] - now
            self.due["focus"] = 0
        self.update_focus(now)
        self.checkpoint()

    def update_focus(self, now):
        if self.due["focus"] and now >= self.due["focus"]:
            self.due["focus"] = 0
            self.settings.remove("pendingFocus")
            self.bond.complete(self.focus_total//60)
            self.habits.completed(self.focus_total//60)
            self.focus_notice = True
        left = math.ceil(self.focus_paused or max(0, self.due["focus"] - now))
        if getattr(self,"_clock_state",None)==(left,bool(self.focus_paused)):
            return
        self._clock_state=(left,bool(self.focus_paused))
        self.focus.setText(f"结束专注 · {left//60:02d}:{left%60:02d}" if left else "开始专注")
        if left and self.pause_action not in self.menu.actions():
            self.menu.insertAction(self.focus,self.pause_action)
        elif not left:
            self.menu.removeAction(self.pause_action)
        self.pause_action.setVisible(bool(left))
        self.pause_action.setText("继续专注" if self.focus_paused else "暂停专注")
        self.update(0,0,self.width(),46)

    def housekeeping(self):
        now = time.monotonic()
        if now-self.bond.last>10:
            self.workspace.adjust()
            self.last_tick=now
            self.next_idle=now+self.idle_delay()
        if "--smoke-test" not in sys.argv and now>=getattr(self,"update_at",0):
            releases.check(self)
            self.update_at = now+3600
        self.bond.record(now, self.isVisible())
        self.update_focus(now)
        self.check_awards()
        if now-self.last_checkpoint>=15:
            self.checkpoint()
            self.last_checkpoint = now
        if not self.auto_hidden and not self.isVisible():
            return
        environment = self.options["context"] and "--smoke-test" not in sys.argv
        entire = "--smoke-test" not in sys.argv and (self.options["fullscreen"] or self.options["soft_fullscreen"]) and fullscreen(int(self.winId()))
        monitor_busy = self.options["busy_mode"] and "--smoke-test" not in sys.argv
        self.edit_seconds = self.edit_seconds+1 if monitor_busy and idle_seconds()<2 and editing() else 0
        if self.edit_seconds>=8:
            self.working_until = now+10
        self.busy = bool((self.options["soft_fullscreen"] and (entire or ("--smoke-test" not in sys.argv and desktop.presenting())))
                         or (self.options["busy_mode"] and now<self.working_until))
        if now>=self.power_at:
            self.power_at=now+60
            status=(ctypes.c_ubyte*12)()
            self.on_battery=bool(sys.platform=="win32" and "--smoke-test" not in sys.argv
                                 and ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(status)) and status[0]==0)
        if self.efficient() and self.outlines:
            self.outlines.clear()
        self.sounds.sync()
        if self.options["fullscreen"] and entire and not self.dragging:
            self.auto_hidden = True
            self.hide()
            return
        if self.auto_hidden:
            self.restore()
        now = time.monotonic()
        if self.docked and not self.dragging:
            self.place_on_edge()
        elif (self.hanging or self.peek_side) and not self.dragging:
            area = self.screen().availableGeometry()
            if not area.contains(self.geometry()) or (self.peek_side>0 and self.geometry().right()!=area.right()):
                self.keep_on_screen()
        self.workspace.check(now)
        self.habits.update(now)
        if self.quiet or self.busy or self.press_pos is not None or QApplication.activePopupWidget() or QApplication.activeModalWidget():
            return
        if self.chat.reply is not None or now<self.chat.busy_until or self.sounds.voice.preview:
            return
        if self.focus_notice:
            self.focus_notice = False
            self.sounds.play("focus")
            self.sounds.voice.cue("focus",now)
            self.message, self.message_until = REMINDERS["focus"], now+6
            return
        if self.pending_awards and now>=self.message_until and not self.concentrating and not self.motion.action:
            self.sounds.play("badge")
            self.sounds.voice.cue("badge",now)
            self.message, self.message_until = self.pending_awards.popleft(), now+5
            return
        if self.intro_tips and now>=self.message_until+2 and not self.concentrating and not self.motion.action:
            self.message, self.message_until = self.intro_tips.popleft(), now+5
            return
        if environment and not self.concentrating and now >= self.message_until:
            notice = ""
            if self.unlocked:
                self.unlocked = self.away = False
                notice = "欢迎回来，刚才休息得好吗？"
            elif now-self.last_power > 60:
                self.last_power = now
                low = battery_low()
                if low and not self.low_power:
                    notice = "电量不多了，记得接上电源。"
                self.low_power = low
            elif time.localtime().tm_hour < 5 and now>self.next_warning and idle_seconds()<5:
                self.next_warning = now+4*3600
                notice = "夜深了，别忘了休息呀。"
            if notice:
                self.message,self.message_until = notice,now+5
                return
        if (not self.hanging and not self.peek_side and not self.concentrating and not self.motion.action and self.motion.rest != "sleep"
                and now >= self.message_until):
            if self.options["holidays"]:
                line = self.bond.occasion(date.today(), self.options["birthday"])
                if line:
                    self.interact("meteor" if self.docked or self.ledge else "palm", automatic=True)
                    self.message = self.address(line)
                    self.message_until = now+6
                    return
            if not self.docked and not self.ledge:
                gift = self.bond.milestone()
                if gift:
                    self.interact(gift[0], automatic=True)
                    self.message = self.address(gift[1])
                    return
            if self.options["routine"]:
                line = self.bond.greeting(time.localtime().tm_hour)
                if line:
                    clip = self.sounds.voice.cue("wave",now)
                    self.message = clip["subtitle"] if clip else self.address(line)
                    self.message_until = now+6
                    return
        for key in ("water", "break"):
            due = self.due[key]
            if due and now >= due and now >= self.message_until:
                self.due[key] = now + self.options[key]*60
                self.message, self.message_until = REMINDERS[key], now + 6
                return
        if not self.hanging and not self.peek_side and self.options["routine"] and not self.concentrating:
            idle = idle_seconds()
            if idle >= 300:
                if not self.away:
                    self.away_since = now-idle
                self.away = True
            elif self.away and idle < 5:
                self.away = False
                if self.auto_sleep or (not self.motion.action and self.motion.rest != "sleep"):
                    self.interact("glow" if self.docked or self.ledge else "wave", automatic=True)
                    self.message = self.address("早上好！" if 5 <= time.localtime().tm_hour < 11 else "好久不见，欢迎回来！" if now-getattr(self,"away_since",now)>3600 else "欢迎回来！")
                self.auto_sleep = False
            start, end = self.options["sleep_from"], self.options["sleep_to"]
            if (idle >= 600 and (time.localtime().tm_hour-start)%24 < (end-start)%24
                    and not self.motion.action and self.motion.rest != "sleep" and not self.docked and not self.ledge):
                self.interact("sleep", automatic=True)
                self.auto_sleep = True

        topic = self.habits.topic(now,time.localtime().tm_hour)
        if topic:
            self.message,self.message_until = topic,now+12
            self.habits.feel("好奇",now,12)
            self.next_idle = max(self.next_idle,now+12)

    def place_on_edge(self):
        area = self.screen().availableGeometry()
        overhang = min(round(self.pet_size * .16), self.screen().geometry().bottom() - area.bottom() - 3)
        self.move(max(area.left(), min(self.x(), area.right()+1-self.width())),
                  area.bottom()+1-self.height()+20+overhang)

    def dock(self):
        self.ledge = self.peek_origin = None
        self.docked = True
        self.place_on_edge()
        self.interact("perch")
        self.save_position()

    def resize_pet(self, size):
        if hasattr(self, "size_group"):
            for item in self.size_group.actions():
                item.setChecked(item.data() == size)
        self.pet_size = size
        self.scaled = {}
        self.outlines = {}
        screen = self.screen()
        self.setFixedSize(size + 40, round(size * 793 / 661) + 88)
        if self.peek_side and screen:
            self.pin_peek(self.peek_side,screen.availableGeometry())
        self.settings.setValue("size", size)
        self.keep_on_screen()
        if self.docked:
            self.place_on_edge()

    def keep_on_screen(self):
        screen = QApplication.screenAt(self.frameGeometry().center()) or QApplication.primaryScreen()
        area = screen.availableGeometry()
        if self.hanging:
            self.pin_top(area)
            return
        if self.peek_side:
            self.pin_peek(self.peek_side, area)
            return
        self.move(max(area.left(), min(self.x(), area.right() - self.width() + 1)),
                  max(area.top(), min(self.y(), area.bottom() - self.height() + 1)))

    def restore(self):
        self.auto_hidden = False
        self.keep_on_screen()
        if self.docked:
            self.place_on_edge()
        self.show()
        self.raise_()

    def tray_activated(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self.recover()

    def address(self, text):
        name = self.options["nickname"]
        return f"{name}，{text}" if name else text

    def interact(self, action, automatic=False):
        now = time.monotonic()
        self.travel = None
        if (self.hanging or self.peek_side) and action=="stand" and not self.motion.action:
            action = "land"
        self.carry.coast = None
        if action=="drag":
            self.auto_ledge = None
            self.carry.begin(now)
        dropping = self.hanging and action=="land"
        if action=="stepout":
            self.exit_shift = self.peek_offset() if self.peek_side else 0
        self.hanging = False
        self.retreat = self.peek_shift = self.peek_side = self.corner = 0
        if self.peek_origin is not None and action != "peek":
            if action != "drag":
                self.move(self.peek_origin)
            self.peek_origin = None
        self.auto_sleep = False
        if action == "pout":
            self.pokes = self.pokes + 1 if now-self.last_poke < 2 else 1
            self.last_poke = now
            if self.pokes >= 3:
                self.pokes, action = 0, "sulk"
        if action in ("wave","wish","photo","hair","stretch","glow","feed") and self.motion.action==action:
            return
        if action == "feed" and self.motion.action != "feed":
            self.meals = self.meals + 1 if now-self.last_feed < 45 else 1
            self.last_feed = now
            if self.meals >= 3:
                self.meals, action = 0, "full"
        if self.motion.rest == "sleep" and action == "pet":
            action = "wake"
        if action == "pet" and self.motion.action in ("feed","sneak"):
            self.motion.heart_until = now+.9
            return
        response = self.bond.respond(action, now)
        if response != "reconcile" or self.motion.rest == "stand":
            action = response
        if action not in ("perch", "pet", "glow", "swing", "feed", "wake", "meteor", "chin"):
            self.ledge = self.auto_ledge = None
        if self.docked and action not in ("perch", "pet", "glow", "swing", "feed", "wake", "meteor", "chin"):
            self.docked = False
            if action != "drag":
                self.keep_on_screen()
                self.save_position()
        if action in ("run","chase"):
            self.run_origin = None
        if action == "wake" and self.motion.rest != "sleep":
            return
        if action in ("sit", "stand") and action == self.motion.rest and not self.motion.action:
            return
        if not automatic and action != "land":
            self.bond.remember("drag" if action == "lift" else action)
            self.habits.react(action,now)
            if action in ("pet","sit_pet","feed","reconcile"):
                self.sounds.play("feed" if action=="feed" else "touch")
        if not automatic and action in ("drag","land","transform","palm","meteor","pout"):
            self.sounds.play(action)
        self.motion.play(action, now)
        if action=="land" and not dropping and self.motion.action=="land" and not self.options["reduce_motion"] and self.pose=="drag":
            if self.carry.impact>.66:
                self.motion.sequence = [("squat",.14),("bend",.18),("lower",.18)]
            elif self.carry.impact<.3:
                self.motion.sequence = [("lower",.2)]
        if dropping and self.motion.action=="land":
            release = "drowsy" if self.options["hang_style"] else "stretch"
            self.motion.sequence = [(release,.38),*self.motion.sequence]
        if action in ("pet","sit_pet","reconcile"):
            self.motion.heart_until = now+.92
        self.next_idle = now + self.idle_delay()
        if self.bond.mood(now) != "平静" and self.options["intensity"] > 0:
            self.next_idle = min(self.next_idle, now+self.options["interval"]*.60)
        voice = self.sounds.voice
        clip = voice.cue(action,now) if not automatic and not self.quiet else None
        preserve = (action=="land" and self.dragging or voice.current is not None) and now<self.message_until
        if clip:
            self.message = clip["subtitle"]
            self.message_until = now+clip["seconds"]+.4
        elif not preserve and (not automatic or now >= self.message_until):
            line = self.dialogue.choose(action, now, automatic, self.options["intensity"])
            self.message = self.address(line) if line and not self.quiet else ""
            self.message_until = now + max(3.4, len(self.message)*.08+2.2) if self.message else 0
        self.tick()

    def tick(self):
        if not self.isVisible():
            return
        now = time.monotonic()
        dt = min(.1, now - self.last_tick)
        self.last_tick = now
        target = QPointF()
        cursor = QCursor.pos()
        self.breeze *= math.exp(-dt*5)
        if self.options["follow"] and not self.quiet and not self.concentrating and not self.busy:
            offset = self.mapFromGlobal(cursor) - self.rect().center()
            if offset.manhattanLength() < self.pet_size*2.4:
                target = QPointF(offset) / max(65, math.hypot(offset.x(), offset.y()))
                dx = (cursor-self.cursor_last).x()
                if abs(dx)/max(.01,dt)>550:
                    self.breeze = max(-5,min(5,dx*.075))
                    if (self.options["context"] and abs(dx)>45 and offset.manhattanLength()<self.pet_size*.7
                            and self.press_pos is None and now>self.surprise_until+6):
                        self.surprise_until = now+.38
        self.cursor_last = cursor
        target=self.rhythm.idle(self,now,dt,target)
        self.workspace.step(now)
        if self.carry.coast:
            start, origin, end = self.carry.coast
            u = min(1,max(0,(now-start)/.21))
            self.move(origin+(end-origin)*(1-(1-u)**3))
            if u>=1:
                self.carry.coast = None
                self.save_position()
        if self.dragging and self.motion.action=="drag":
            mood = self.carry.held(now)
            if mood:
                self.carry_reaction(mood,"held" if mood=="好奇" else "tired")
        self.gaze += (target-self.gaze)*(1-math.exp(-dt*9))
        self.head_turn += (self.gaze.x()-self.head_turn)*(1-math.exp(-dt*4))
        self.tilt += (self.speed-self.tilt)*(1-math.exp(-dt*10))
        self.speed *= math.exp(-dt*6)
        # Damped follow-through of the loose hair, integrated in short steps.
        steps = max(1, math.ceil(dt/.016))
        goal = self.breeze + self.tilt*.48 + self.gaze.x()*1.1 + .85*math.sin(now*1.8)
        for _ in range(steps):
            self.hair_velocity += (76*(goal-self.hair_angle)-10*self.hair_velocity)*dt/steps
            self.hair_angle += self.hair_velocity*dt/steps
        m = self.motion
        previous = self.pose
        self.pose, self.phase = m.sample(now)
        if now >= self.next_blink+.2:
            self.blink_again = not self.blink_again and random.random()<.17
            self.next_blink = now+(.13 if self.blink_again else self.rhythm.blink(self.bond.mood(now)))
            self.blink_depth = .63 if random.random()<.14 else 1.
        self.lids = self.blink_depth*min(1,max(0,(now-self.next_blink)*16),max(0,(self.next_blink+.2-now)*14))
        if self.peek_side:
            self.pose = "peek"
            responsive = self.options["edge_motion"] and not (self.quiet or self.busy or self.concentrating)
            point = self.mapFromGlobal(cursor)
            eye = self.sprite_rect().center()+QPointF(self.peek_offset(),0)
            distance = (QPointF(point)-eye).manhattanLength()/self.pet_size
            shy = max(0,min(1,(.86-distance)*2)) if responsive and self.press_pos is None else 0
            self.retreat += (shy-self.retreat)*(1-math.exp(-dt*(7 if shy>self.retreat else 3)))
            self.peek_shift = -self.peek_side*self.pet_size*.22*max(0,1-(now-self.entered_edge)/.34)**2 if responsive else 0
        elif self.hanging:
            self.pose = "drowsy" if self.options["hang_style"] else "stretch"
        elif m.action=="stepout":
            self.peek_shift = self.exit_shift*(1-smooth((now-m.started)/.82))
        else:
            self.peek_shift = 0
        if self.pose != previous:
            self.rhythm.change(previous,self.pose,now,self.tilt,self.carry.impact)
            self.pose_since = now
            if self.pose in ("stand","perch","sit") and previous not in ("blink","stand"):
                self.hair_velocity += 8 if self.head_turn>0 else -8
        if self.ledge and now >= self.track_at:
            desktop.follow(self)
            self.track_at = now+.05
        elif self.ledge and getattr(self,"side_peek",False) and not m.action:
            self.pose = "peek"
        if self.peek_origin is not None and m.action=="peek" and hasattr(self,"peek_destination"):
            age = now-m.started
            duration = sum(seconds for _,seconds in m.sequence)
            margin = min(age,duration-age)
            travel = smooth(margin/.32)
            side = 1 if self.edge_flip else -1
            # Turn around when hidden behind the screen edge, then lean out.
            shift = (self.width()/2+self.pet_size*.45)*smooth((margin-.12)/.20)
            shift -= self.pet_size*.69*smooth((margin-.32)/.29)
            self.peek_shift = side*shift
            self.move(round(self.peek_origin.x()+(self.peek_destination-self.peek_origin.x())*travel),self.peek_origin.y())
        if self.peek_origin is not None and m.action not in ("peek","wake") and "peek" not in m.queue:
            self.move(self.peek_origin)
            self.peek_origin = None
            self.peek_shift = 0
        if self.run_origin is not None and m.action not in ("run","chase"):
            self.run_origin = None
            self.keep_on_screen()
            self.save_position()
        if self.travel:
            self.advance_travel(now)
        elif m.action in ("run","chase"):
            if self.run_origin is None:
                self.run_origin = self.x()
                area = activity_area(self)
                if self.options["limit_area"]:
                    self.move(clamp(area,self.pos(),self.size()))
                    self.run_origin=self.x()
                left = self.x() - area.left()
                right = area.right() + 1 - self.width() - self.x()
                self.run_distance = min(self.options["radius"], max(0,left,right))
                if left > right:
                    self.run_distance *= -1
            u = min(1, max(0, (now - m.started - .18) / 1.68))
            self.move(round(self.run_origin + (u - .055*math.sin(2*math.pi*u)) * self.run_distance), self.y())
        if self.chat.reply is None and not self.sounds.voice.preview and not self.busy and not self.hanging and not self.peek_side and not self.concentrating and not m.action and self.press_pos is None and not QApplication.activePopupWidget() and not QApplication.activeModalWidget():
            if target.isNull() or m.rest != "stand":
                self.near_since = None
            elif self.near_since is None:
                self.near_since = now
            elif self.weights.get("hair",1) and now > self.next_look and now-self.near_since > 2.5:
                self.next_look = now + 75
                self.interact("hair", automatic=True)
                return
            if now >= self.next_idle and not self.quiet and m.rest != "sleep":
                if (m.rest=="stand" and self.options["auto_perch"] and self.options["windows"]
                        and not self.travel and not self.workspace.dodge and now>=getattr(self,"seek_at",0)):
                    self.seek_at = now+180
                    anchor = desktop.nearby_ledge(self,activity_area(self))
                    if anchor:
                        self.auto_ledge = self.ledge = anchor
                        self.interact("perch",automatic=True)
                        return
                evening = self.options["routine"] and time.localtime().tm_hour >= 17
                choices = ["stretch", "sit", "hair", "photo", "wish" if evening else "hair"]
                if evening:
                    choices.extend(["doze", "glow"])
                if m.rest == "perch":
                    choices = ["swing", "glow"] if evening else ["swing", "swing", "glow"]
                    choices.append("chin")
                if m.rest == "perch" and not self.docked and not self.ledge:
                    choices.append("stand")
                if m.rest == "stand":
                    if random.random()<.38:
                        choices = [key for key in EXTRAS if key not in ("stepout","hang","climb","jealous","sad")]
                        if self.options["routine"] and idle_seconds()>120:
                            choices += ["nap","yawn","eyes"]
                    mood = self.bond.mood(now)
                    choices += {"开心":["wave"], "满足":["stretch"], "好奇":["photo"],"期待":["wave"],"安心":["stretch"],"无聊":["hair"],
                                "困倦":["doze"], "害羞":["hair"], "闹别扭":["sulk","jealous","sad"]}.get(mood,[])
                    if random.random() < .23:
                        choices = ["sneak"]+[a for s,(a,_) in UNLOCKS.items() if self.bond.seconds >= s]
                        if self.options["wander"]:
                            choices.append("chase")
                            if not self.options["limit_area"] and random.random()<.25:
                                choices.append("peek")
                elif m.rest == "perch" and self.bond.seconds >= 7200:
                    choices.append("meteor")
                choices = ["stand"] if m.rest == "sit" else choices
                if self.options["limit_area"]:
                    choices=[k for k in choices if k!="peek"]
                pool = [key for key in choices for _ in range(self.weights.get(key, 1))]
                self.next_idle = now + self.idle_delay()
                if pool:
                    if self.options["learn"]:
                        common=[k for k in set(pool) if self.settings.value("plays/"+k,0,type=int)>=5]
                        pool.extend(common)
                    key = random.choice(pool)
                    if key == "peek":
                        self.peek_edge(automatic=True)
                    else:
                        self.interact(key, automatic=True)
                    return
        active = (m.action or self.sounds.voice.current is not None or self.workspace.dodge or now<self.surprise_until or now-self.entered_edge<.4 or self.ledge or now < self.message_until or self.lids or
                  self.next_blink-now < .12 or abs(self.breeze)>.2 or
                  (target-self.gaze).manhattanLength()>.04 or now < m.heart_until)
        fps = self.options["fps"] if active else min(self.options["fps"], 6 if m.rest=="sleep" else 12)
        if self.busy and not self.dragging:
            fps = min(fps, 6)
        if self.efficient():
            fps = min(fps, 18 if active else 5)
        if self.hanging and not self.dragging and not self.motion.action:
            fps = min(fps,12)
        if self.efficient() and self.motion.rest == "sleep" and not active:
            fps = 3
        interval = round(1000/fps)
        if self.timer.interval() != interval:
            self.timer.setInterval(interval)
        self.update()

    def efficient(self):
        return self.options["economy"] or (self.options["battery_saver"] and self.on_battery)

    def showEvent(self, event):
        super().showEvent(event)
        self.timer.start(round(1000/self.options["fps"]))

    def hideEvent(self, event):
        self.sounds.sync()
        self.timer.stop()
        self.click_wait.stop()
        super().hideEvent(event)

    @property
    def message(self):
        return self._message

    @message.setter
    def message(self, value):
        self.bubble_box = QRectF()
        self._message = value if self.options["bubbles"] else ""
        self.spoken_at = time.monotonic()

    def on_bubble(self,pos):
        return bool(getattr(self,"_message","") and time.monotonic()<self.message_until and self.bubble_box.contains(QPointF(pos)))

    def draw_bubble(self, painter, now, rect):
        elapsed = max(0, now-self.spoken_at)
        painter.save()
        painter.setOpacity(self.options["bubble_alpha"]/100*min(1.,elapsed/.14,(self.message_until-now)/.38))
        visible_width = self.screen().availableGeometry().intersected(self.geometry()).width()
        width = max(96,visible_width-16)
        font = QFont("Microsoft YaHei UI")
        text = self.message
        rows = [text]
        for px in range(self.options["font_px"], 9, -1):
            font.setPixelSize(px)
            painter.setFont(font)
            metrics = painter.fontMetrics()
            if metrics.horizontalAdvance(text)<=width-24:
                break
            # Wrap the complete line before revealing it so earlier text stays put.
            splits = [i for i in range(1,len(text)) if text[i] not in "，。！？、…"
                      and max(metrics.horizontalAdvance(text[:i]),metrics.horizontalAdvance(text[i:])) <= width-24]
            if splits:
                mid = min(splits,key=lambda i: (text[i-1] not in "，。！？、…",abs(len(text)-2*i)))
                rows = [text[:mid],text[mid:]]
                break
        if len(rows)==1 and metrics.horizontalAdvance(text)>width-24:
            rows = []
            while text:
                n = len(text)
                while n>1 and metrics.horizontalAdvance(text[:n])>width-24:
                    n -= 1
                rows.append(text[:n])
                text = text[n:]
        width = min(width, max(96, max(map(metrics.horizontalAdvance,rows))+28))
        height = max(38 if len(rows)==1 else 56, metrics.height()*len(rows)+10)
        y = max(5, rect.top()-height-13) + 3*max(0,1-elapsed/.18) + 1.4*math.sin(elapsed*2)
        if self.options["reduce_motion"]:
            y = rect.top()-height-13
        if self.hanging:
            y = self.height()-height-9
        box = QRectF((self.width()-width)/2,max(5,min(y,self.height()-height-9)),width,height)
        self.bubble_box = painter.worldTransform().mapRect(box)
        tail = QPainterPath()
        x = box.center().x()
        base, sign = (box.top(),-1) if self.hanging else (box.bottom(),1)
        tail.moveTo(x-8,base-2*sign)
        tail.quadTo(x-2,base+7*sign,x+4,base+8*sign)
        tail.lineTo(x+7,base-2*sign)
        tail.closeSubpath()
        body = QPainterPath()
        body.addRoundedRect(box,14,14)
        shape = body.united(tail)
        painter.setPen(Qt.PenStyle.NoPen)
        for dy in (2,3,5):
            painter.fillPath(shape.translated(0,dy),QColor(18,57,53,16))
        from panel import bubble_colors
        bg,fg,edge = bubble_colors(self.options)
        if self.message.startswith("解锁成就") or any(s in self.message for s in ("生日","纪念","快乐","相遇的第")):
            bg,fg,edge = "#fff5db","#604525","#cd9a43"
        elif self.message in REMINDERS.values():
            bg,fg,edge = "#eaf4ff","#1b4263","#70aada"
        painter.setBrush(QColor(bg))
        painter.setPen(QPen(QColor(edge),1.2))
        painter.drawPath(shape)
        painter.setPen(QColor(fg))
        count = len(self.message) if self.options["reduce_motion"] or not self.options["typing"] else 1+int(elapsed/.058)
        baseline = box.center().y() + (metrics.ascent()-metrics.descent()-(len(rows)-1)*metrics.height())/2
        for row in rows:
            if count<=0:
                break
            painter.drawText(QPointF(box.center().x()-metrics.horizontalAdvance(row)/2,baseline),row[:count])
            count -= len(row)
            baseline += metrics.height()
        painter.restore()

    def sprite_rect(self, pose=None):
        pose = pose or self.pose
        pix, cx, ground, zoom = self.frames["stand" if pose == "blink" else pose]
        scale = self.pet_size / 480 * zoom
        return QRectF(self.width()/2 - cx*scale, self.height()-20-ground*scale,
                      pix.width()*scale, pix.height()*scale)

    def draw_layers(self, painter, rect, pix, pose):
        source = QRectF(pix.rect())
        if pose not in ("stand", "blink", "drag", "perch"):
            painter.drawPixmap(rect, pix, source)
            return
        painter.save()
        painter.translate(rect.topLeft())
        painter.scale(rect.width(), rect.height())
        frame = QRectF(0, 0, 1, 1)
        # Isolate the two hanging locks beneath the shoulders, outside the sleeves.
        upper, edge, right = (.59, .26, .78) if pose == "drag" else (.52, .3, .76)
        if pose == "perch":
            upper, edge, right = .51, .26, .81
        layers = [(QRectF(0, upper, edge, 1-upper), self.hair_angle),
                  (QRectF(right, upper, 1-right, 1-upper), self.hair_angle*.86)]
        if pose == "stand":
            # Keep the shoes on the ground while the bow, skirt and bangs settle.
            layers += [(QRectF(.833,.126,.16,.133), self.hair_angle*.38),
                       (QRectF(.33,.63,.404,.12), self.hair_angle*-.24),
                       (QRectF(.45,.182,.148,.118), self.hair_angle*.19)]
        if pose == "perch":
            swing = 6*math.sin(time.monotonic()*4.2)
            layers += [(QRectF(.41, .83, .14, .17), swing),
                       (QRectF(.55, .83, .14, .17), -swing)]
        base = QPainterPath()
        base.addRect(frame)
        for part, angle in layers:
            # Leave a narrow overlap at the hair roots and the inside seam.
            coverage = QRectF(part)
            if part.left()==0 or part.right()>=.999:
                overlap = abs(math.sin(math.radians(angle)))*.32+.005
                if part.left() == 0:
                    coverage.adjust(0, .012, -overlap, 0)
                else:
                    coverage.adjust(overlap, .012, 0, 0)
            else:
                coverage.adjust(.004,.006,-.004,-.004)
            base.addRect(coverage)
            painter.save()
            pin = QPointF(part.center().x(), part.top())
            painter.translate(pin)
            painter.rotate(angle)
            painter.translate(-pin)
            painter.setClipRect(part.adjusted(0, -.006, 0, 0))
            painter.drawPixmap(frame, pix, source)
            painter.restore()
        painter.setClipPath(base)
        painter.drawPixmap(frame, pix, source)
        painter.restore()

    def draw_gaze(self, painter, rect, pix, pose):
        if self.gaze.manhattanLength() < .02:
            return
        painter.save()
        eyes = QPainterPath()
        if pose == "peek":
            regions = [(49,116,39,37),(101,143,39,37)]
            w, h = 246,335
        elif pose == "stand":
            regions = [(165, 171, 42, 34), (245, 155, 33, 31)]
            w, h = 370, 510
        else:
            regions = [(127, 126, 34, 26), (187, 125, 32, 26)]
            w, h = 315, 340
        for x, y, width, height in regions:
            eyes.addEllipse(QRectF(rect.x()+rect.width()*x/w, rect.y()+rect.height()*y/h,
                                   width*rect.width()/w, height*rect.height()/h))
        painter.setClipPath(eyes)
        direction = QPointF(self.gaze)
        if pose=="peek" and self.edge_flip:
            direction.setX(-direction.x())
        painter.drawPixmap(rect.translated(direction*(self.pet_size*.007)),pix,QRectF(pix.rect()))
        painter.restore()

    def expression(self, painter, rect, now, pose, phase, action):
        standing = pose in ("stand","blink")
        mood = self.bond.mood(now)
        wink = action=="wink" and pose=="stand"
        lids = (envelope(phase,.29,.32) if pose=="blink" else
                envelope((phase-.32)/.24,.35,.45) if wink else self.lids)
        painter.save()
        painter.translate(rect.topLeft())
        if standing:
            painter.scale(rect.width()/370, rect.height()/510)
            regions = [(146,156,68,59),(230,132,62,65)]
            eyes = self.frames["blink"][0]
            area = QRectF(-22,5,404,500)
            cheeks, mouth = [(173,211),(266,190)], (238,215)
        else:
            painter.scale(rect.width()/315, rect.height()/340)
            regions = [(114,111,58,48),(184,111,49,48)]
            eyes = self.frames["kick_l"][0]
            area = QRectF(0,0,315,340)
            cheeks, mouth = [(138,154),(209,153)], (174,162)
        strength = min(smooth((now-self.bond.mood_since)/.45),smooth((self.bond.until-now)/2.4))
        if not self.options["reduce_motion"] and not wink and pose!="blink" and mood in ("困倦","无聊","满足","闹别扭","好奇"):
            if not hasattr(self,"face_cache"):
                self.face_cache = {}
            cache_key = (pose,mood)
            if cache_key not in self.face_cache:
                self.face_cache[cache_key] = details.face_layer(self.frames[pose][0],standing,mood)
            painter.setOpacity(strength)
            painter.drawPixmap(0,0,self.face_cache[cache_key])
            painter.setOpacity(1)
        if lids:
            painter.save()
            clip = QPainterPath()
            for region in regions[:1] if wink else regions:
                clip.addEllipse(QRectF(*region))
            painter.setClipPath(clip)
            painter.setOpacity(lids)
            painter.drawPixmap(area, eyes, QRectF(eyes.rect()))
            painter.restore()
        painter.setOpacity(strength)
        if mood in ("开心","害羞","满足"):
            painter.setPen(Qt.PenStyle.NoPen)
            for x,y in cheeks:
                glow = QRadialGradient(x,y,19)
                glow.setColorAt(0,QColor(250,119,132,100 if mood == "害羞" else 58))
                glow.setColorAt(1,QColor(255,150,133,0))
                painter.setBrush(glow)
                painter.drawEllipse(QPointF(x,y),19,9)
            if mood == "开心":
                x,y = mouth
                painter.setBrush(QColor("#c57870"))
                painter.drawEllipse(QPointF(x,y+1),6,2.4+math.sin(now*5))
        x,y = mouth
        if mood=="闹别扭" and strength and not self.options["reduce_motion"]:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#ffe6da"))
            painter.drawEllipse(QPointF(x,y),12,6)
            painter.setPen(QPen(QColor("#b96967"),1.8))
            painter.drawArc(QRectF(x-7,y-1,14,7),20*16,140*16)
        age = now-self.spoken_at
        level = self.sounds.voice.mouth()
        if level is not None and not self.options["reduce_motion"]:
            if level>.05:
                painter.setOpacity(1)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor("#ffe6da"))
                painter.drawEllipse(QPointF(x,y),12,6)
                painter.setBrush(QColor("#ac5759"))
                painter.drawEllipse(QPointF(x,y+1),5+level*2,1.6+5*level)
        elif (self.message and now<self.message_until and not self.options["reduce_motion"]
                and 0<=age<max(.6,len(self.message)*.11)):
            ch = self.message[min(len(self.message)-1,int(age/.11))]
            if ch not in " ，。？！……、":
                painter.setOpacity(1)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor("#ffe6da"))
                painter.drawEllipse(QPointF(x,y),12,6)
                painter.setBrush(QColor("#ac5759"))
                painter.drawEllipse(QPointF(x,y+1),6,2+4*math.sin(age*22)**2)
        painter.restore()

    def draw_ground(self, painter, rect, pose, dy):
        painter.save()
        painter.setPen(Qt.PenStyle.NoPen)
        center = QPointF(rect.center().x(), rect.bottom()+3)
        if pose not in ("drag","perch","kick_l","kick_r","glow","sky","peek","chin"):
            painter.save()
            painter.translate(center)
            painter.scale(max(.5,1+dy/60), .14)
            painter.setOpacity(max(.35,1+dy/50))
            radius = rect.width()*(.42 if pose in ("sleep","sit") else .29)
            shadow = QRadialGradient(0,0,radius)
            shadow.setColorAt(0,QColor(13,35,45,78))
            shadow.setColorAt(1,QColor(13,35,45,0))
            painter.setBrush(shadow)
            painter.drawEllipse(QPointF(),radius,radius)
            painter.restore()
        if self.options["ambient"] and not self.efficient():
            radius = rect.height()*.58
            aura = QRadialGradient(rect.center(),radius)
            night = self.options["night"] and (time.localtime().tm_hour>=21 or time.localtime().tm_hour<6)
            aura.setColorAt(.35,QColor(98,238,202,25 if night else 48))
            aura.setColorAt(1,QColor(98,238,202,0))
            painter.setBrush(aura)
            painter.drawEllipse(rect.center(),radius,radius)
        painter.restore()

    def draw_clock(self, painter, now):
        left = math.ceil(self.focus_paused or max(0,self.due["focus"]-now))
        if not left or not self.options["show_clock"]:
            return
        painter.save()
        painter.translate(self.width()/2-49, 6)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(17,43,52,220))
        painter.drawRoundedRect(0,0,98,31,15,15)
        painter.setPen(QPen(QColor("#52716e"),2))
        painter.drawEllipse(9,6,18,18)
        painter.setPen(QPen(QColor("#ffdb93" if self.focus_paused else "#78ebcb"),2))
        painter.drawArc(9,6,18,18,1440,-round(5760*(1-left/self.focus_total)))
        if self.focus_paused:
            painter.drawLine(16,12,16,18)
            painter.drawLine(20,12,20,18)
        painter.setPen(QColor("#ffe2a7" if self.focus_paused else "#e6fff9"))
        painter.setFont(QFont("Segoe UI",10,QFont.Weight.DemiBold))
        painter.drawText(32,0,63,31,Qt.AlignmentFlag.AlignCenter,f"{left//60:02d}:{left%60:02d}")
        painter.restore()

    def draw_lights(self, painter, rect, pose, t, action=None):
        action = action or self.motion.action
        painter.save()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setOpacity(self.options["particles"]/100)
        for i in range(self.options["effects"]):
            a = t*(4.4+.84*(i%5)) + i*2.1
            x, y, radius = .5+.41*math.sin(a), .18+.16*math.cos(a*1.4), 12+4*math.sin(a)
            if pose == "photo":
                if i or abs(t-.46) > .065:
                    continue
                x, y, radius = .435, .38, 48*(1-abs(t-.46)/.065)
            elif pose == "perch":
                x, y = .14+.72*t, .32-.2*math.sin(t*math.pi)
                if i:
                    continue
            elif pose == "glow" and not i:
                x, y = .77, .41
            elif pose == "armor":
                x, y = (.34 if i%2 else .67), .74-.27*((t*3+i*.41)%1)
            elif pose == "spark":
                x, y = .55+.07*math.sin(a), .56+.05*math.cos(a)
            elif pose == "release":
                x, y = .5+(-1 if i%2 else 1)*(.28+.17*t), .54-.5*t+.12*math.cos(a)
            elif action == "chase" and pose in ("stride","leap","pass1","pass2"):
                x = .92 if self.run_distance>0 else .08
                y = .22+.06*math.sin(time.monotonic()*5+i)
            center = QPointF(rect.left()+x*rect.width(), rect.top()+y*rect.height())
            radius *= self.pet_size/260*(.88+.15*math.sin(t*11+i*2))
            glow = QRadialGradient(center, radius)
            glow.setColorAt(0, QColor(255,255,215,255))
            glow.setColorAt(.2, QColor(152,255,220,185))
            glow.setColorAt(1, QColor(84,241,201,0))
            painter.setBrush(glow)
            painter.drawEllipse(center, radius, radius)
        if pose == "sky" and self.options["effects"]:
            progress = min(1,max(0,(t-.14)*1.6))
            head = QPointF(rect.left()+rect.width()*progress, rect.top()-25+progress*33)
            for i in range(26):
                painter.setBrush(QColor(255,238,159,round(245*(1-i/26)*math.sin(progress*math.pi))))
                painter.drawEllipse(head-QPointF(i*2.3,i*.45), 3-i*.1, 3-i*.1)
        painter.restore()

    def paintEvent(self, event):
        now = time.monotonic()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        rect = self.sprite_rect()
        amount = 0 if self.options["reduce_motion"] else self.options["particles"]/100
        while self.trail and now-self.trail[0][0]>.48:
            self.trail.popleft()
        if self.trail and self.options["trail"] and not self.efficient() and amount:
            painter.setPen(Qt.PenStyle.NoPen)
            for when,point in self.trail:
                u = (now-when)/.48
                if 0<=u<1:
                    painter.setBrush(QColor(109,244,214,round(amount*215*(1-u))))
                    painter.drawEllipse(QPointF(self.mapFromGlobal(point))+QPointF(0,14*u),3*(1-u),3*(1-u))
        painter.save()
        painter.translate(self.peek_offset(),0)
        self.draw_character(painter,now,self.pose,self.phase,"hang" if self.hanging else self.motion.action)
        painter.restore()
        if amount and self.options["affection"] and now < self.motion.heart_until:
            u = max(0,1-(self.motion.heart_until-now)/.92)
            for i in range(3):
                details.heart(painter,self.width()*(.62+.085*i)+6*math.sin(6*u+i),
                              rect.top()+15-42*u+8*i,8+2*i,amount*math.sin(math.pi*u))
        if self.pose=="sleep" and self.options["sleep_fx"] and amount:
            painter.setOpacity(amount)
            details.sleepy(painter,rect,now)
            painter.setOpacity(1)
        if self.message and now < self.message_until:
            painter.save()
            visible = self.screen().availableGeometry().intersected(self.geometry())
            if visible.width() >= 90 and visible.width()<self.width():
                painter.translate(visible.center().x()-self.geometry().center().x(),0)
            self.draw_bubble(painter, now, rect)
            painter.restore()
        else:
            self.draw_clock(painter,now)
        painter.end()

    def draw_character(self, painter, now, pose, t, action, preview=False, hang_style=None):
        falling=action=="land" and pose=="drowsy"
        if hang_style is None:
            hang_style=self.options["hang_style"]
        if falling or (action=="hang" and hang_style and pose in ("stretch","drowsy")):
            pinned=self.hanging and not preview
            age=max(0,now-self.entered_edge) if pinned or falling else t*2.92
            reduced=self.options["reduce_motion"]
            if falling:
                strength=1-smooth(t)
            elif pinned:
                strength=1 if reduced else smooth(age/.32)
            else:
                strength=envelope(t)
            frame=self.frames["drowsy"][0]
            inverse=suspension.waist(painter,frame,self.pet_size,self.width(),self.height(),age,strength,reduced,preview)
            if not preview and self.options["precise"]:
                if getattr(self,"hit_key",None)!=frame.cacheKey():
                    self.hit_image=frame.toImage()
                    self.hit_key=frame.cacheKey()
                self.hit_map=inverse,self.hit_image
            return
        if action=="land" and pose=="stretch":
            # Reuse just the release part of a timed hang.
            action,t = "hang", .76+.24*t
        rect = self.sprite_rect(pose)
        key = "stand" if pose == "blink" else pose
        if getattr(self, "pixel_ratio", None) != self.devicePixelRatioF():
            self.pixel_ratio = self.devicePixelRatioF()
            self.scaled.clear()
            self.outlines.clear()
        if key not in self.scaled:
            pix = self.frames[key][0]
            width = round(rect.width() * self.devicePixelRatioF())
            while len(self.scaled)>=(8 if self.efficient() else 18):
                old = next(iter(self.scaled))
                self.scaled.pop(old)
                self.outlines.pop(old,None)
            self.scaled[key] = pix.scaledToWidth(width, Qt.TransformationMode.SmoothTransformation)
        pix = self.scaled[key]
        beat = math.sin(math.pi * t)
        scale_y = 1 + .005 * math.sin((now-self.started)*1.95 if preview else self.rhythm.phase)
        angle = dy = 0
        dx = ALIGN.get(pose,0)*self.pet_size/260
        if not preview and not self.options["reduce_motion"]:
            dx=self.rhythm.lateral(pose,now)*self.pet_size/260
            scale_y -= .042*self.rhythm.settle(now)
        pinned = self.hanging and not preview
        flipped = faces_right(action,pose,0 if preview else self.run_distance,0 if preview else self.exit_shift)
        if pose=="peek" and not preview:
            flipped = self.edge_flip
        if action=="peek" and not preview and pose in ("profile","quarter"):
            flipped = self.edge_flip if now-self.motion.started<.5 else not self.edge_flip
        if flipped:
            dx = -dx
        if pose in ("happy", "smile", "nuzzle"):
            angle = 3 * beat
            scale_y += .018 * beat
        elif pose == "blink" and action == "pet":
            scale_y -= .027 * beat
        elif pose == "bend":
            if action in ("sit","sleep"):
                scale_y += .058-.12*smooth(t)
            elif action in ("stand","wake"):
                scale_y += .12*smooth(t)-.062
            elif action in ("perch","glow","meteor","chin","swing"):
                scale_y += .078*(1-smooth(t))
            elif action in ("hang","climb","land","lift"):
                scale_y += .095-.13*beat
            else:
                scale_y += .047-.085*beat
        elif pose=="squat":
            if action in ("sit","stand"):
                scale_y += .083-.04*beat
            else:
                scale_y += .065*(1-smooth(t) if action=="sleep" else smooth(t) if action=="wake" else .4)
        elif pose=="side":
            if action=="sleep":
                scale_y -= .052*smooth(t)
            elif action=="wake":
                scale_y -= .052*(1-smooth(t))
            elif action=="nap":
                scale_y -= .048
        elif pose in ("stride", "leap"):
            dy = -self.pet_size*(.024+.035*beat if pose=="stride" else .066+.037*beat)
        elif pose == "drag":
            if not preview and not self.options["reduce_motion"]:
                velocity = self.carry.current(now)
                dx -= max(-.065,min(.065,velocity.x()*.000045))*self.pet_size
                scale_y += max(-.055,min(.055,-velocity.y()*.00004))
            angle = 0 if self.options["reduce_motion"] else self.tilt + 1.3 * math.sin(t*5)
            dy = -self.pet_size*.05*(envelope(t) if action=="lift" else 1)
        elif pose == "stretch":
            scale_y += .045 * beat
        elif pose == "chew":
            scale_y -= .018 * math.sin(3*math.pi*t)**2 * (1-t*.6)
        elif pose == "sleep":
            scale_y = 1 + .013 * math.sin(t*1.6)
        elif pose in ("wave", "hair", "pout", "full"):
            angle = 2.4 * beat
        elif pose == "stand":
            angle = self.head_turn*2.15+.6*math.sin(now*.82)
            if not preview and self.options["follow"] and not self.options["reduce_motion"] and self.press_pos is None:
                dx -= self.head_turn*self.pet_size*.022
            if self.surprise_until>now and not self.options["reduce_motion"]:
                dy = -self.pet_size*.047*math.sin((self.surprise_until-now)*math.pi/.38)
        if pose=="peek" and not preview and self.peek_side and self.options["edge_motion"] and not self.options["reduce_motion"]:
            angle = self.peek_side*(1.65*math.sin(now*1.57)+self.corner*4.2)+self.head_turn*1.7
            dy = self.pet_size*.012*math.sin(now*2.3)
            if self.corner:
                dy -= self.corner*self.pet_size*.065*envelope((now-self.entered_edge)/1.1)
            elif self.retreat>.05:
                angle += self.peek_side*5*self.retreat
        if pose=="stretch" and action in ("hang","climb"):
            # Hold the grip for a persistent top-edge hang. A timed gesture
            # instead releases the rings and returns to ground before landing.
            strength = smooth((now-self.entered_edge)/.32) if pinned else envelope(t,.16,.24)
            rise = .105
            sway = math.sin(now*2.7) if pinned else math.sin(math.tau*2*t)
            if action=="climb":
                # Solve the body lift and roll together so one grip bears
                # weight while the other advances. Wrist spacing is 267/480.
                left = .077*(smooth((t-.12)/.12)+smooth((t-.40)/.12))
                right = .077*(smooth((t-.26)/.12)+smooth((t-.54)/.12))
                rise = .032+(left+right)/2
                angle = math.degrees(math.atan2(left-right,267/480))*strength
                sway = 0.
            else:
                angle = 2.1*sway*strength
            dy = -self.pet_size*strength*(rise+.009*sway)
            scale_y = 1+.007*strength*sway
        elif pose=="sky":
            angle = -1.8*beat
            dx += self.pet_size*.02*(1-beat)
        elif pose=="chin":
            dy = -self.pet_size*(.16+.016*(1-beat))
        elif pose=="perch" and action=="chin":
            scale_y -= .045*beat
        elif pose=="lower":
            if action in ("sit","perch","glow","meteor","chin","swing"):
                scale_y -= .061*smooth(t)
            elif action in ("stand","land","lift"):
                scale_y -= .042*(1-smooth(t))
            elif action in ("feed","share","nap"):
                scale_y -= .036+.016*beat
            else:
                scale_y -= .03*beat
        elif pose=="lean":
            if action=="sleep":
                scale_y += .064-.105*smooth(t)
            elif action=="wake":
                scale_y += .105*smooth(t)-.041
            else:
                scale_y += .043-.08*beat
        elif pose=="peek" and action=="peek" and not self.peek_side:
            dy = -self.pet_size*.058*(1-beat)
        painter.save()
        anchor = QPointF(self.width()/2, self.height()-20)
        if pose=="stretch" and action in ("hang","climb"):
            anchor = rect.topLeft()+QPointF(rect.width()*187.5/370,rect.height()*107.5/498)
        elif pose=="peek":
            anchor.setY(rect.center().y())
        elif pose == "drag":
            anchor.setY(rect.top()+rect.height()*.25)
        elif pose in ("perch", "kick_l", "kick_r", "glow", "sky"):
            anchor.setY(rect.top()+rect.height()*.80)
        if pose!="stretch" or action not in ("hang","climb"):
            self.draw_ground(painter,rect.translated(dx,0),pose,dy)
        painter.translate(anchor + QPointF(dx, dy))
        elapsed = now-getattr(self, "pose_since", 0)
        if not preview and 0 <= elapsed < .11 and pose not in ("drag","leap","stride","pass1","pass2"):
            scale_y -= .012*math.sin(math.pi*elapsed/.11)
        painter.rotate(angle)
        painter.scale(-1 if flipped else 1, scale_y)
        painter.translate(-anchor)
        if self.options["ambient"] and not self.efficient():
            if key not in self.outlines:
                edge = pix.copy()
                tint = QPainter(edge)
                tint.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
                tint.fillRect(edge.rect(), QColor("#d7fff3" if self.dark_wall else "#194c50"))
                tint.end()
                self.outlines[key] = edge
            painter.setOpacity(.16)
            for edge_x, offset in ((-1,0),(1,0),(0,-1),(0,1)):
                painter.drawPixmap(rect.translated(edge_x,offset), self.outlines[key], QRectF(pix.rect()))
            painter.setOpacity(1)
        if not preview and self.options["precise"]:
            transform = painter.worldTransform()
            transform.translate(rect.left(),rect.top())
            transform.scale(rect.width()/pix.width(),rect.height()/pix.height())
            if getattr(self,"hit_key",None)!=pix.cacheKey():
                self.hit_image = pix.toImage()
                self.hit_key = pix.cacheKey()
            self.hit_map = transform.inverted()[0],self.hit_image
        self.draw_layers(painter, rect, pix, key)
        if pose in ("stand", "perch","peek"):
            self.draw_gaze(painter, rect, pix, pose)
        if pose in ("stand","blink","perch","kick_r"):
            self.expression(painter,rect,now,pose,t,action)
        if pose=="peek" and self.lids:
            painter.save()
            painter.translate(rect.topLeft())
            painter.scale(rect.width()/246,rect.height()/335)
            painter.setOpacity(self.lids)
            for x,y in ((67,135),(120,161)):
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor("#ffdccb"))
                painter.drawEllipse(QPointF(x,y),22,20)
                details.line(painter,"#663c43",4,(x-15,y-6),(x-2,y+3),(x+14,y+5))
            painter.restore()
        if action in EXTRAS:
            details.accessories(painter,rect,pose,action,t,now,pinned)
        painter.restore()
        rect = rect.translated(dx,dy)
        if (self.options["burst"] and not self.options["reduce_motion"] and not self.efficient() and
                (pose in ("release","armor") or (pose=="spark" and action=="stars"))):
            details.sparks(painter,rect,action,t,self.options["particles"]/100)
        if pose in ("glow", "wish", "photo","spark","release","sky","armor") or (pose == "perch" and action == "glow") or action=="chase":
            self.draw_lights(painter, rect, pose, t, action)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.click_wait.stop()
            self.press_pos = None
            self.setCursor(Qt.CursorShape.OpenHandCursor)
            if (getattr(self, "pending_click", "") == "pout"
                    and time.monotonic()-self.last_poke < QApplication.doubleClickInterval()/1000
                    and (event.position()-self.press_local).manhattanLength() < 12):
                self.interact("pout")
                return
            self.sounds.play("menu")
            self.ring = Ring(self, event.globalPosition().toPoint())
            self.ring.show()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            if self.carry.coast:
                self.carry.coast = None
                self.save_position()
            self.bubble_press = self.on_bubble(event.position())
            self.press_pos = event.globalPosition().toPoint()
            self.press_local = event.position()
            self.window_origin = self.pos()+QPoint(self.peek_offset(),0)
            self.previous_mouse = self.press_pos
            self.previous_time = time.monotonic()
            self.dragging = False
            self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseMoveEvent(self, event):
        if self.press_pos is not None:
            delta = event.globalPosition().toPoint() - self.press_pos
            if not self.dragging and delta.manhattanLength() >= QApplication.startDragDistance():
                self.click_wait.stop()
                self.dragging = True
                self.interact("drag")
                self.carry.sampled = self.previous_time
            if self.dragging:
                now = time.monotonic()
                mouse = event.globalPosition().toPoint()
                if self.carry.move(mouse-self.previous_mouse,now):
                    self.surprise_until = now+.38
                    self.carry_reaction("好奇","flick")
                vx = self.carry.velocity.x()
                self.speed = max(-13, min(13, vx*.012))
                self.previous_mouse = mouse
                destination = self.window_origin+delta
                if self.options["edge_motion"]:
                    screen = QApplication.screenAt(mouse) or self.screen()
                    area = screen.availableGeometry()
                    for edge in (area.left(),area.right()+1-self.width()):
                        distance = edge-destination.x()
                        if abs(distance)<38:
                            destination.setX(destination.x()+round(distance*(1-abs(distance)/38)**2))
                self.move(destination)
                if self.options["trail"] and not self.options["reduce_motion"] and not self.efficient():
                    self.trail.append((now, self.geometry().center()))
        else:
            self.setCursor(Qt.CursorShape.PointingHandCursor
                           if self.on_bubble(event.position()) or self.is_head(event.position()) else Qt.CursorShape.OpenHandCursor)

    def is_head(self, position):
        rect = self.sprite_rect().translated(self.peek_offset(),0)
        if self.pose in ("sleep", "rise"):
            rect.setWidth(rect.width() * .59)
        elif self.pose != "chin":
            rect.setHeight(rect.height() * .56)
        return rect.contains(position)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.press_pos is not None:
            if self.dragging:
                self.finish_drag(event.globalPosition().toPoint())
            elif getattr(self,"bubble_press",False):
                self.chat.open()
                if self.message and self.message==self.habits.previous_topic:
                    self.chat.invitation(self.message)
            elif self.peek_side:
                self.interact("stepout")
                self.save_position()
            elif self.hanging:
                self.interact("land")
                self.save_position()
            elif self.is_head(self.press_local):
                rect = self.sprite_rect()
                cheek = self.pose in ("stand", "blink", "pout") and .40 < (self.press_local.y()-rect.top())/rect.height() < .49
                self.pending_click = "pout" if cheek else "pet"
                if cheek or self.options["quick"]:
                    self.interact(self.pending_click)
                else:
                    self.click_wait.start(QApplication.doubleClickInterval())
            self.press_pos = None
            self.dragging = False
            self.setCursor(Qt.CursorShape.OpenHandCursor)

    def contextMenuEvent(self, event):
        self.menu.popup(event.globalPos())

    def save_position(self):
        self.bond.save()
        self.workspace.save()
        self.settings.setValue("rest", self.motion.rest)
        self.settings.setValue("automaticSleep", self.auto_sleep)
        self.settings.setValue("docked", self.docked)
        self.settings.setValue("peekSide", self.peek_side)
        self.settings.setValue("hanging", self.hanging)
        pos = self.peek_origin if self.peek_origin is not None else self.pos()
        self.settings.setValue("x", pos.x())
        self.settings.setValue("y", pos.y())
        self.settings.sync()


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("流萤桌宠")
    app.setQuitOnLastWindowClosed(False)
    if "--smoke-test" not in sys.argv:
        from PySide6.QtCore import QLockFile, QStandardPaths, QDir
        folder = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation)
        QDir().mkpath(folder)
        lock = QLockFile(folder+"/firefly.lock")
        lock.setStaleLockTime(0)
        if not lock.tryLock(0):
            from PySide6.QtWidgets import QMessageBox
            QMessageBox.information(None, "流萤", "已有桌宠在运行或配置目录不可写，请检查托盘和目录权限。")
            return 1
        store.log_errors(folder)
    pet = FireflyPet()
    icon = QIcon(str(ROOT.parent/"Firefly.ico"))
    app.setWindowIcon(icon)
    pet.setWindowIcon(icon)
    if pet.tray:
        pet.tray.setIcon(icon)
    app.aboutToQuit.connect(pet.shutdown)
    pet.show()
    if "--smoke-test" in sys.argv:
        from PySide6.QtTest import QTest
        app.processEvents()
        pet.timer.stop()
        QTest.mouseClick(pet, Qt.MouseButton.LeftButton,
                         pos=QPointF(pet.width()/2, pet.sprite_rect().top()+72).toPoint())
        QTest.qWait(QApplication.doubleClickInterval()+100)
        assert pet.motion.action == "pet"
        for size in (200, 260, 330):
            pet.meals = 0
            pet.resize_pet(size)
            for action in ("sit", "pet", "stand", "feed", "stretch", "run",
                           "sleep", "wake", "drag", "land"):
                pet.interact(action)
                assert pet.motion.action == ("sit_pet" if action == "pet" else action)
                if action == "drag":
                    assert pet.pose == "drag"
                    continue
                for _ in range(55):
                    pet.motion.started -= .1
                    pet.tick()
                    assert not pet.grab().isNull()
                    if pet.pose == "chew" and not pet.motion.heart_until:
                        pet.interact("pet")
                        assert pet.pose == "chew"
                    if not pet.motion.action:
                        break
                assert not pet.motion.action, action
                assert pet.motion.rest == {"sit":"sit", "pet":"sit", "sleep":"sleep"}.get(action, "stand")
        pet.set_quiet(True)
        pet.interact("feed")
        assert not pet.message
        m = Motion(0)
        m.play("sit", 0)
        assert m.sample(1)[0] == "sit"
        m.play("feed", 1)
        assert m.sample(1.4)[0] == "take"
        m.play("pet", 1.4)
        assert m.sample(1.5)[0] == "take" and m.heart_until > 1.5
        assert m.sample(6)[0] == "sit"
        m.play("sleep", 6)
        assert m.sample(9)[0] == "sleep"
        m.play("run", 9)
        assert m.sample(9.1)[0] == "rise"
        assert m.sample(11.26)[0] == "pass1"
        assert m.sample(14)[0] == "stand"
        m.play("pet", 14)
        m.play("pet", 14.5)
        assert m.started == 14 and m.sample(14.6)[0] == "happy"
        pet.set_quiet(False)
        pet.motion = Motion(time.monotonic())
        pet.meals = 0
        for n in range(3):
            pet.interact("feed")
            assert pet.motion.action == ("full" if n == 2 else "feed")
            pet.motion.started -= 6
            pet.tick()
        for _ in range(3):
            pet.interact("pout")
        assert pet.motion.action == "sulk"
        pet.dock()
        pet.motion.started -= 1
        pet.tick()
        assert pet.docked and pet.pose == "perch"
        pet.interact("pet")
        assert pet.motion.action == "swing"
        for action in ("glow", "swing", "wave", "hair", "photo", "wish", "doze", "sulk"):
            pet.interact(action)
            for _ in range(56):
                pet.motion.started -= .1
                pet.tick()
                assert not pet.grab().isNull()
            assert not pet.motion.action
        assert not pet.docked
        pet.toggle_input(True)
        assert pet.windowFlags() & Qt.WindowType.WindowTransparentForInput
        pet.toggle_input(False)
        pet.toggle_focus()
        assert pet.due["focus"]
        pet.due["focus"] = pet.message_until = time.monotonic()-1
        pet.housekeeping()
        assert not pet.due["focus"] and pet.message == REMINDERS["focus"]
        QTimer.singleShot(10, lambda: app.activeModalWidget().reject())
        preferences(pet)
        pet.pin_top(pet.screen().availableGeometry())
        for index,expected in ((1,"drowsy"),(0,"stretch")):
            pet.set_hang_style(index)
            pet.tick()
            assert pet.hanging and pet.pose==expected and not pet.grab().isNull()
        if getattr(sys,"frozen",False):
            from voices import CATALOG,levels
            assert len(CATALOG)==41 and all(max(levels(i))>0 for i in CATALOG)
            pet.chat.open()
            assert pet.chat.window.isVisible()
            pet.chat.window.close()
            from PySide6.QtMultimedia import QSoundEffect
            from PySide6.QtNetwork import QNetworkAccessManager
            import wave
            for kind in (1,2):
                with wave.open(str(ROOT.parent/f"ambience-{kind}.wav"),"rb") as wav:
                    assert wav.getnframes()==176400
        print("PASS: dock, gestures, full stomach, click-through flags, timer, preferences")
        print("SMOKE TEST PASSED: 3 sizes, animation, input, reset, quiet mode")
        return 0
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
