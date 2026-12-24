"""A small, offline Firefly companion. Run with Python + PySide6."""

import math
import random
import sys
import time
from datetime import date
import desktop
from bond import Bond, UNLOCKS
from panel import Ring, MENU, INK, PAPER, LINE
from dialogue import Dialogue

from PySide6.QtCore import QPoint, QPointF, QRectF, QSettings, Qt, QTimer, QTemporaryDir
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPainterPath
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon, QWidget


from PySide6.QtGui import QCursor, QRadialGradient, QPen, QActionGroup
from motion import Motion, load_frames, ROOT
from companion import DEFAULTS, REMINDERS, fullscreen, idle_seconds, preferences


class FireflyPet(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("流萤桌宠")
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint
                            | Qt.WindowType.WindowStaysOnTopHint
                            | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setMouseTracking(True)
        self.frames = load_frames()
        if "--smoke-test" in sys.argv:
            self.profile = QTemporaryDir()
            if not self.profile.isValid():
                raise RuntimeError("无法创建临时测试配置")
            self.settings = QSettings(self.profile.filePath("test.ini"), QSettings.Format.IniFormat)
        else:
            self.settings = QSettings("FireflyPet", "FireflyPet")
        self.pet_size = int(self.settings.value("size", 260))
        self.started = time.monotonic()
        self.bond = Bond(self.settings, self.started)
        self.ledge = self.peek_origin = None
        self.travel = None
        self.edge_flip = False
        self.cursor_last = QCursor.pos()
        self.breeze = 0.
        self.track_at = self.started
        self.click_wait = QTimer(self)
        self.click_wait.setSingleShot(True)
        self.click_wait.timeout.connect(lambda: self.interact(self.pending_click))
        self.options = {k: self.settings.value(k, v, type=type(v)) for k, v in DEFAULTS.items()}
        self.due = {k: self.started + 60*self.options[k] if self.options[k] else 0 for k in ("water", "break")}
        self.due["focus"] = 0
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
        self.dialogue = Dialogue()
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
        self.menu = self.make_menu()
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

    def make_menu(self):
        menu = QMenu(self)
        menu.setStyleSheet(MENU)
        fun = menu.addMenu("陪她玩")
        fun.addAction("摸摸头", lambda: self.interact("pet"))
        fun.addAction("喂橡木蛋糕卷", lambda: self.interact("feed"))
        fun.addSeparator()
        for label, key in [("晃晃腿", "swing"), ("看萤火虫", "glow"), ("挥挥手", "wave"),
                           ("整理头发", "hair"), ("戳脸", "pout"), ("拍照动作", "photo"),
                           ("对星星许愿", "wish")]:
            fun.addAction(label, lambda checked=False, a=key: self.interact(a))
        daily = menu.addMenu("日常动作")
        for label, action in [("坐下休息", "sit"), ("站起来", "stand"),
                              ("伸懒腰", "stretch"), ("小跑几步", "run")]:
            daily.addAction(label, lambda checked=False, key=action: self.interact(key))
        sleep = daily.addAction("睡觉", lambda: self.interact("wake" if self.motion.rest=="sleep" else "sleep"))
        daily.aboutToShow.connect(lambda: sleep.setText("叫醒" if self.motion.rest=="sleep" else "睡觉"))
        menu.addAction("动作图鉴", lambda: self.open_panel(True))
        menu.addSeparator()
        self.focus = menu.addAction("开始专注", self.toggle_focus)
        quiet = menu.addAction("安静模式")
        quiet.setCheckable(True)
        quiet.setChecked(self.quiet)
        quiet.toggled.connect(self.set_quiet)
        display = menu.addMenu("位置与显示")
        display.addAction("坐到任务栏上", self.dock)
        display.addAction("从屏幕边缘探头", self.peek_edge)
        next_screen = display.addAction("去下一块屏幕", self.next_screen)
        display.aboutToShow.connect(lambda: next_screen.setVisible(len(QApplication.screens())>1))
        display.addSeparator()
        sizes = display.addMenu("桌宠大小")
        group = QActionGroup(sizes)
        for label, size in [("小", 200), ("中", 260), ("大", 330)]:
            item = sizes.addAction(label, lambda checked=False, s=size: self.resize_pet(s))
            item.setCheckable(True)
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

    def open_panel(self, gallery=False):
        preferences(self, gallery)

    def idle_delay(self):
        return self.options["interval"] * random.uniform(.72,1.28) * (1.75,1,.64)[self.options["intensity"]]

    def peek_edge(self):
        if self.motion.rest == "sleep":
            self.motion = Motion(time.monotonic())
        self.interact("peek")
        if self.peek_origin is None:
            self.peek_origin = self.pos()
        area = self.screen().availableGeometry()
        self.edge_flip = self.geometry().center().x() >= area.center().x()
        offset = round(self.width()/2 - self.pet_size*.21)
        self.move(area.right()-self.width()+offset if self.edge_flip else area.left()-offset, self.y())

    def next_screen(self):
        screens = QApplication.screens()
        if len(screens) < 2:
            self.message = "" if self.quiet else "目前只有一块屏幕。"
            self.message_until = time.monotonic()+3
            return
        area = screens[(screens.index(self.screen())+1)%len(screens)].availableGeometry()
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
        self.settings.setValue("quiet", value)
        if value:
            self.message = ""

    def toggle_input(self, enabled):
        visible = self.isVisible()
        self.setWindowFlag(Qt.WindowType.WindowTransparentForInput, enabled)
        if visible:
            self.show()

    def manual_hide(self):
        self.auto_hidden = False
        self.hide()

    def toggle_focus(self):
        self.due["focus"] = 0 if self.due["focus"] else time.monotonic() + self.options["focus"]*60
        self.update_focus(time.monotonic())

    def update_focus(self, now):
        left = max(0, math.ceil(self.due["focus"] - now))
        self.focus.setText(f"结束专注 · {left//60:02d}:{left%60:02d}" if left else "开始专注")

    def housekeeping(self):
        self.bond.record(time.monotonic(), self.isVisible())
        if not self.auto_hidden and not self.isVisible():
            return
        if self.options["fullscreen"] and fullscreen(int(self.winId())) and not self.dragging:
            self.auto_hidden = True
            self.hide()
            return
        if self.auto_hidden:
            self.restore()
        now = time.monotonic()
        if self.docked and not self.dragging:
            self.place_on_edge()
        self.update_focus(now)
        if self.quiet or self.press_pos is not None or QApplication.activePopupWidget() or QApplication.activeModalWidget():
            return
        if (not self.motion.action and self.motion.rest != "sleep"
                and now >= self.message_until):
            if self.options["holidays"]:
                line = self.bond.occasion(date.today(), self.options["birthday"])
                if line:
                    self.interact("meteor" if self.docked or self.ledge else "palm")
                    self.message = self.address(line)
                    self.message_until = now+6
                    return
            if not self.docked and not self.ledge:
                gift = self.bond.milestone()
                if gift:
                    self.interact(gift[0])
                    self.message = self.address(gift[1])
                    return
        for key, due in self.due.items():
            if due and now >= due and now >= self.message_until:
                self.due[key] = 0 if key == "focus" else now + self.options[key]*60
                self.message, self.message_until = REMINDERS[key], now + 6
                return
        if self.options["routine"]:
            idle = idle_seconds()
            if idle >= 300:
                self.away = True
            elif self.away and idle < 5:
                self.away = False
                if self.auto_sleep or (not self.motion.action and self.motion.rest != "sleep"):
                    self.interact("glow" if self.docked or self.ledge else "wave")
                    self.message = self.address("早上好！" if 5 <= time.localtime().tm_hour < 11 else "欢迎回来！")
                self.auto_sleep = False
            if (idle >= 600 and time.localtime().tm_hour in (23, 0, 1, 2, 3, 4)
                    and not self.motion.action and self.motion.rest != "sleep" and not self.docked and not self.ledge):
                self.interact("sleep")
                self.auto_sleep = True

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
        self.pet_size = size
        self.scaled = {}
        self.setFixedSize(size + 40, round(size * 793 / 661) + 88)
        self.settings.setValue("size", size)
        self.keep_on_screen()
        if self.docked:
            self.place_on_edge()

    def keep_on_screen(self):
        screen = QApplication.screenAt(self.frameGeometry().center()) or QApplication.primaryScreen()
        area = screen.availableGeometry()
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
            self.restore()

    def address(self, text):
        name = self.options["nickname"]
        return f"{name}，{text}" if name else text

    def interact(self, action, automatic=False):
        now = time.monotonic()
        self.travel = None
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
            self.ledge = None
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
        self.motion.play(action, now)
        self.next_idle = now + self.idle_delay()
        if self.bond.mood(now) != "平静" and self.options["intensity"] > 0:
            self.next_idle = min(self.next_idle, now+self.options["interval"]*.60)
        if not automatic or now >= self.message_until:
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
        if self.options["follow"] and not self.quiet:
            offset = self.mapFromGlobal(cursor) - self.rect().center()
            if offset.manhattanLength() < self.pet_size*2.4:
                target = QPointF(offset) / max(65, math.hypot(offset.x(), offset.y()))
                dx = (cursor-self.cursor_last).x()
                if abs(dx)/max(.01,dt)>550:
                    self.breeze = max(-5,min(5,dx*.075))
        self.cursor_last = cursor
        self.gaze += (target-self.gaze)*(1-math.exp(-dt*9))
        self.tilt += (self.speed-self.tilt)*(1-math.exp(-dt*10))
        self.speed *= math.exp(-dt*6)
        # Damped follow-through of the loose hair, integrated in short steps.
        steps = max(1, math.ceil(dt/.016))
        goal = self.breeze + self.tilt*.48 + self.gaze.x()*1.1 + .85*math.sin(now*1.8)
        for _ in range(steps):
            self.hair_velocity += (76*(goal-self.hair_angle)-10*self.hair_velocity)*dt/steps
            self.hair_angle += self.hair_velocity*dt/steps
        m = self.motion
        self.pose, self.phase = m.sample(now)
        if now >= self.next_blink+.2:
            self.next_blink = now + random.uniform(3, 6)
        self.lids = min(1,max(0,(now-self.next_blink)*16),max(0,(self.next_blink+.2-now)*14))
        if self.ledge and now >= self.track_at:
            desktop.follow(self)
            self.track_at = now+.05
        elif self.ledge and getattr(self,"side_peek",False) and not m.action:
            self.pose = "peek"
        if self.peek_origin is not None and m.action not in ("peek","wake") and "peek" not in m.queue:
            self.move(self.peek_origin)
            self.peek_origin = None
        if self.run_origin is not None and m.action not in ("run","chase"):
            self.run_origin = None
            self.keep_on_screen()
            self.save_position()
        if self.travel:
            self.advance_travel(now)
        elif m.action in ("run","chase"):
            if self.run_origin is None:
                self.run_origin = self.x()
                area = self.screen().availableGeometry()
                left = self.x() - area.left()
                right = area.right() + 1 - self.width() - self.x()
                self.run_distance = min(self.options["radius"], max(0,left,right))
                if left > right:
                    self.run_distance *= -1
            u = min(1, max(0, (now - m.started - .18) / 1.68))
            self.move(round(self.run_origin + (u - .055*math.sin(2*math.pi*u)) * self.run_distance), self.y())
        if not m.action and self.press_pos is None and not QApplication.activePopupWidget() and not QApplication.activeModalWidget():
            if target.isNull() or m.rest != "stand":
                self.near_since = None
            elif self.near_since is None:
                self.near_since = now
            elif now > self.next_look and now-self.near_since > 2.5:
                self.next_look = now + 75
                self.interact("hair", automatic=True)
                return
            if now >= self.next_idle and not self.quiet and m.rest != "sleep":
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
                    mood = self.bond.mood(now)
                    choices += {"开心":["wave"], "满足":["stretch"], "好奇":["photo"],
                                "困倦":["doze"], "害羞":["hair"], "闹别扭":["sulk"]}.get(mood,[])
                    if random.random() < .23:
                        choices = ["sneak"]+[a for s,(a,_) in UNLOCKS.items() if self.bond.seconds >= s]
                        if self.options["wander"]:
                            choices.append("chase")
                            if random.random()<.25:
                                self.peek_edge()
                                return
                elif m.rest == "perch" and self.bond.seconds >= 7200:
                    choices.append("meteor")
                self.interact("stand" if m.rest == "sit" else random.choice(choices), automatic=True)
                return
        active = (m.action or self.ledge or now < self.message_until or self.lids or
                  self.next_blink-now < .12 or abs(self.breeze)>.2 or
                  (target-self.gaze).manhattanLength()>.04 or now < m.heart_until)
        fps = self.options["fps"] if active else min(self.options["fps"], 6 if m.rest=="sleep" else 12)
        interval = round(1000/fps)
        if self.timer.interval() != interval:
            self.timer.setInterval(interval)
        self.update()

    def showEvent(self, event):
        super().showEvent(event)
        self.timer.start(round(1000/self.options["fps"]))

    def hideEvent(self, event):
        self.timer.stop()
        self.click_wait.stop()
        super().hideEvent(event)

    @property
    def message(self):
        return self._message

    @message.setter
    def message(self, value):
        self._message = value
        self.spoken_at = time.monotonic()

    def draw_bubble(self, painter, now, rect):
        elapsed = max(0, now-self.spoken_at)
        painter.save()
        painter.setOpacity(min(1.,elapsed/.14,(self.message_until-now)/.38))
        width = self.width()-24
        font = QFont("Microsoft YaHei UI")
        text = self.message
        rows = [text]
        for px in (15,14,13,12,11):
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
        width = min(width, max(96, max(map(metrics.horizontalAdvance,rows))+28))
        height = 38 if len(rows)==1 else 56
        y = max(5, rect.top()-height-13) + 3*max(0,1-elapsed/.18)
        box = QRectF((self.width()-width)/2,y,width,height)
        tail = QPainterPath()
        x = box.center().x()
        tail.moveTo(x-8,box.bottom()-2)
        tail.quadTo(x-2,box.bottom()+7,x+4,box.bottom()+8)
        tail.lineTo(x+7,box.bottom()-2)
        tail.closeSubpath()
        body = QPainterPath()
        body.addRoundedRect(box,14,14)
        shape = body.united(tail)
        painter.setPen(Qt.PenStyle.NoPen)
        for dy in (2,3,5):
            painter.fillPath(shape.translated(0,dy),QColor(18,57,53,16))
        painter.setBrush(QColor(PAPER))
        painter.setPen(QColor(LINE))
        painter.drawPath(shape)
        painter.setPen(QColor(INK))
        count = 1+int(elapsed/.058)
        baseline = box.center().y() + (metrics.ascent()-metrics.descent()-(len(rows)-1)*metrics.height())/2
        for row in rows:
            if count<=0:
                break
            painter.drawText(QPointF(box.center().x()-metrics.horizontalAdvance(row)/2,baseline),row[:count])
            count -= len(row)
            baseline += metrics.height()
        painter.restore()

    def sprite_rect(self):
        pix, cx, ground, zoom = self.frames["stand" if self.pose == "blink" else self.pose]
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

    def draw_gaze(self, painter, rect, pix):
        if self.gaze.manhattanLength() < .02:
            return
        painter.save()
        eyes = QPainterPath()
        if self.pose == "stand":
            regions = [(165, 171, 42, 34), (245, 155, 33, 31)]
            w, h = 370, 510
        else:
            regions = [(127, 126, 34, 26), (187, 125, 32, 26)]
            w, h = 315, 340
        for x, y, width, height in regions:
            eyes.addEllipse(QRectF(rect.x()+rect.width()*x/w, rect.y()+rect.height()*y/h,
                                   width*rect.width()/w, height*rect.height()/h))
        painter.setClipPath(eyes)
        painter.drawPixmap(rect.translated(self.gaze * (self.pet_size*.007)), pix, QRectF(pix.rect()))
        painter.restore()

    def expression(self, painter, rect, now):
        standing = self.pose in ("stand","blink")
        mood = self.bond.mood(now)
        lids = 1 if self.pose == "blink" else self.lids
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
        if lids:
            painter.save()
            clip = QPainterPath()
            for region in regions:
                clip.addEllipse(QRectF(*region))
            painter.setClipPath(clip)
            painter.setOpacity(lids)
            painter.drawPixmap(area, eyes, QRectF(eyes.rect()))
            painter.restore()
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
        if mood in ("好奇","闹别扭"):
            painter.setPen(QPen(QColor(115,70,65,150),1.8))
            for i,(x,y,w,h) in enumerate(regions):
                center = x+w*.52
                slope = (1 if i==0 else -1)*(3 if mood=="闹别扭" else -1.5)
                painter.drawLine(QPointF(center-8,y+2-slope),QPointF(center+8,y+2+slope))
        painter.restore()

    def draw_lights(self, painter, rect, pose, t):
        painter.save()
        painter.setPen(Qt.PenStyle.NoPen)
        for i in range(self.options["effects"]):
            a = t*5 + i*2.1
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
            elif self.motion.action == "chase" and pose in ("stride","leap","pass1","pass2"):
                x = .92 if self.run_distance>0 else .08
                y = .22+.06*math.sin(time.monotonic()*5+i)
            center = QPointF(rect.left()+x*rect.width(), rect.top()+y*rect.height())
            radius *= self.pet_size/260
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
        pose, t = self.pose, self.phase
        key = "stand" if pose == "blink" else pose
        if key not in self.scaled:
            pix = self.frames[key][0]
            width = round(rect.width() * self.devicePixelRatioF())
            self.scaled[key] = pix.scaledToWidth(width, Qt.TransformationMode.SmoothTransformation)
        pix = self.scaled[key]
        beat = math.sin(math.pi * t)
        scale_y = 1 + .005 * math.sin((now-self.started)*1.95)
        angle = dy = 0
        if pose in ("happy", "smile", "nuzzle"):
            angle = 3 * beat
            scale_y += .018 * beat
        elif pose == "blink" and self.motion.action == "pet":
            scale_y -= .027 * beat
        elif pose == "bend":
            scale_y -= .06 * beat
        elif pose in ("stride", "leap"):
            dy = -self.pet_size * .055 * beat
        elif pose == "drag":
            angle = self.tilt + 1.3 * math.sin(t*5)
            dy = -self.pet_size * .05
        elif pose == "stretch":
            scale_y += .045 * beat
        elif pose == "chew":
            scale_y -= .018 * math.sin(3*math.pi*t)**2 * (1-t*.6)
        elif pose == "sleep":
            scale_y = 1 + .013 * math.sin(t*1.6)
        elif pose in ("wave", "hair", "pout", "full"):
            angle = 2.4 * beat
        elif pose == "stand":
            angle = self.gaze.x()*1.8
        painter.save()
        anchor = QPointF(self.width()/2, self.height()-20)
        if pose == "drag":
            anchor.setY(rect.top()+rect.height()*.25)
        elif pose in ("perch", "kick_l", "kick_r", "glow", "sky"):
            anchor.setY(rect.top()+rect.height()*.80)
        elif pose == "chin" and (self.docked or self.ledge):
            dy = -.16*self.pet_size
        elif pose == "peek" and self.motion.action == "peek":
            dy = -beat*self.pet_size*.06
        painter.translate(anchor + QPointF(0, dy))
        painter.rotate(angle)
        flipped = (self.motion.action in ("run","chase") and self.run_distance>0 and
                   pose in ("stride","leap","pass1","pass2")) or (pose=="peek" and self.edge_flip)
        painter.scale(-1 if flipped else 1, scale_y)
        painter.translate(-anchor)
        self.draw_layers(painter, rect, pix, key)
        if pose in ("stand", "perch"):
            self.draw_gaze(painter, rect, pix)
        if pose in ("stand","blink","perch","kick_r"):
            self.expression(painter, rect, now)
        painter.restore()
        if pose in ("glow", "wish", "photo","spark","release","sky","armor") or (pose == "perch" and self.motion.action == "glow") or self.motion.action=="chase":
            self.draw_lights(painter, rect, pose, t)
        if now < self.motion.heart_until:
            remaining = self.motion.heart_until - now
            painter.setPen(QColor("#ec789b"))
            painter.setFont(QFont("Segoe UI Symbol", 16))
            painter.drawText(QPointF(self.width()*.72, rect.top()+40*remaining), "♥")
        if self.message and now < self.message_until:
            self.draw_bubble(painter, now, rect)
        painter.end()

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.click_wait.stop()
            self.press_pos = None
            self.setCursor(Qt.CursorShape.OpenHandCursor)
            self.ring = Ring(self, event.globalPosition().toPoint())
            self.ring.show()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.press_pos = event.globalPosition().toPoint()
            self.press_local = event.position()
            self.window_origin = self.pos()
            self.previous_mouse = self.press_pos
            self.previous_time = time.monotonic()
            self.dragging = False
            self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseMoveEvent(self, event):
        if self.press_pos is not None:
            delta = event.globalPosition().toPoint() - self.press_pos
            if not self.dragging and delta.manhattanLength() >= QApplication.startDragDistance():
                self.dragging = True
                self.interact("drag")
            if self.dragging:
                now = time.monotonic()
                mouse = event.globalPosition().toPoint()
                vx = (mouse.x()-self.previous_mouse.x()) / max(.01, now-self.previous_time)
                self.speed = max(-13, min(13, vx*.012))
                self.previous_mouse, self.previous_time = mouse, now
                self.move(self.window_origin + delta)
        else:
            self.setCursor(Qt.CursorShape.PointingHandCursor
                           if self.is_head(event.position()) else Qt.CursorShape.OpenHandCursor)

    def is_head(self, position):
        rect = self.sprite_rect()
        if self.pose in ("sleep", "rise"):
            rect.setWidth(rect.width() * .59)
        elif self.pose != "chin":
            rect.setHeight(rect.height() * .56)
        return rect.contains(position)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.press_pos is not None:
            if self.dragging:
                area = self.screen().availableGeometry()
                snap = self.options["snap"] and self.geometry().bottom() >= area.bottom()-15
                self.keep_on_screen()
                self.interact("land")
                if snap:
                    self.dock()
                elif self.options["windows"]:
                    point = self.geometry().center()
                    point.setY(self.geometry().bottom()-20-round(self.pet_size*.16))
                    self.ledge = desktop.find_ledge(point)
                    if self.ledge:
                        self.interact("perch")
                        desktop.follow(self)
                self.save_position()
            elif self.is_head(self.press_local):
                rect = self.sprite_rect()
                cheek = self.pose in ("stand", "blink", "pout") and .40 < (self.press_local.y()-rect.top())/rect.height() < .49
                self.pending_click = "pout" if cheek else "pet"
                self.click_wait.start(QApplication.doubleClickInterval())
            self.press_pos = None
            self.dragging = False
            self.setCursor(Qt.CursorShape.OpenHandCursor)

    def contextMenuEvent(self, event):
        self.menu.popup(event.globalPos())

    def save_position(self):
        self.bond.save()
        self.settings.setValue("rest", self.motion.rest)
        self.settings.setValue("automaticSleep", self.auto_sleep)
        self.settings.setValue("docked", self.docked)
        pos = self.peek_origin if self.peek_origin is not None else self.pos()
        self.settings.setValue("x", pos.x())
        self.settings.setValue("y", pos.y())
        self.settings.sync()


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("流萤桌宠")
    app.setQuitOnLastWindowClosed(False)
    pet = FireflyPet()
    icon = QIcon(str(ROOT.parent/"Firefly.ico"))
    app.setWindowIcon(icon)
    pet.setWindowIcon(icon)
    if pet.tray:
        pet.tray.setIcon(icon)
    app.aboutToQuit.connect(pet.save_position)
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
        print("PASS: dock, gestures, full stomach, click-through flags, timer, preferences")
        print("SMOKE TEST PASSED: 3 sizes, animation, input, reset, quiet mode")
        return 0
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
