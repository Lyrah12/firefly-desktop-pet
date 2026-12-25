"""Read-only views over the local companionship journal."""
from datetime import date, timedelta
import time
from PySide6.QtCore import QDate, QTimer, Qt
from PySide6.QtGui import QTextCharFormat, QColor, QPainter, QPen
from PySide6.QtWidgets import (QLabel, QProgressBar, QHBoxLayout, QPushButton,
                               QGridLayout, QCalendarWidget)
from panel import NAMES, symbol
from bond import UNLOCKS


class Calendar(QCalendarWidget):
    def paintCell(self, painter, rect, day):
        if day != self.selectedDate():
            super().paintCell(painter, rect, day)
            return
        # Native Windows can paint white selection text on an inactive white viewport.
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setBrush(QColor(getattr(self.window(), "accent", "#176b60")))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(rect.adjusted(2,1,-2,-1),7,7)
        painter.setPen(QColor("white"))
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, str(day.day()))
        painter.restore()


class Medal(QLabel):
    """Small, scalable category seal with a progress arc."""
    def __init__(self, icon):
        super().__init__()
        self.icon_name = icon
        self.percent = 0.
        self.earned = False
        self.setObjectName("tile")
        self.setContentsMargins(40,2,2,2)
        self.setAlignment(Qt.AlignmentFlag.AlignVCenter)
        self.stamps = [symbol(icon, color) for color in ("#588d8a","#986521")]

    def paintEvent(self,event):
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.translate(24,self.height()//2)
        p.setBrush(QColor("#fff1cc" if self.earned else "#dceae8"))
        p.setPen(QPen(QColor("#e6c16e" if self.earned else "#a5c9c4"),1))
        p.drawEllipse(-15,-15,30,30)
        p.setPen(QPen(QColor("#cc9839" if self.earned else "#279684"),2))
        p.drawArc(-15,-15,30,30,1440,-round(5760*self.percent))
        self.stamps[int(self.earned)].paint(p,-10,-10,20,20)
        p.end()


def journal(pet, form, heading, note, sidebar):
    b = pet.bond
    overview = QGridLayout()
    overview.setSpacing(8)
    form.addRow(overview)
    tiles = []
    for i in range(4):
        tile = QLabel()
        tile.setObjectName("tile")
        tile.setAlignment(Qt.AlignmentFlag.AlignCenter)
        overview.addWidget(tile, i//2, i%2)
        tiles.append(tile)
    intimacy = QProgressBar()
    form.addRow("好感度", intimacy)
    info = note(form, "")
    heading(form, "今日专注")
    daily = note(form,"")
    stats = QLabel()
    stats.setWordWrap(True)
    form.addRow(stats)
    controls = QHBoxLayout()
    controls.setSpacing(8)
    start, pause = QPushButton(), QPushButton()
    start.setObjectName("primary")
    start.clicked.connect(pet.toggle_focus)
    pause.clicked.connect(pet.pause_focus)
    for button in (start,pause):
        controls.addWidget(button)
    form.addRow(controls)
    heading(form, "随机动作解锁")
    bars = {}
    for seconds, (key, _) in UNLOCKS.items():
        progress = bars[seconds] = QProgressBar()
        progress.setRange(0, seconds//60)
        progress.setFormat("%v / %m 分钟")
        form.addRow(NAMES[key], progress)
    heading(form, "陪伴日历")
    week = note(form, "")
    calendar = Calendar()
    calendar.setVerticalHeaderFormat(QCalendarWidget.VerticalHeaderFormat.NoVerticalHeader)
    calendar.setGridVisible(False)
    calendar.setMinimumHeight(244)
    form.addRow(calendar)
    note(form, "色块由浅到深代表有记录、陪伴满 30 分钟、1 小时、2 小时。")
    summary = note(form, "")
    heading(form, "我们的回忆")
    memories = note(form, "")
    heading(form, "成就徽章")
    note(form, "日期为首次记录达成的时间。旧版累计成就在升级后首次记录。")
    badges = QGridLayout()
    badges.setSpacing(8)
    form.addRow(badges)
    labels = []
    for i, (title, _, _) in enumerate(b.achievements()):
        icon = ("feed","pet","日常","动作","pet","palm","陪伴档案","feed","palm","meteor",
                "动作","陪伴档案","记忆与提醒","动作","pet","pet","日常","日常")[i]
        label = Medal(icon)
        labels.append(label)
        badges.addWidget(label, i//2, i%2)

    def day_summary():
        day = calendar.selectedDate().toPython()
        entry = b.log if day == b.day else b.history(day)
        names = "、".join(f"{NAMES.get(k,'历史互动')} × {v}" for k,v in entry["actions"].items())
        summary.setText(f"{day}   ·   陪伴 {int(entry['seconds']//60)} 分钟   ·   专注 {entry['minutes']} 分钟"
                        + ("\n"+names if names else "   ·   暂无互动"))

    def paint_day(day, entry):
        if not any(entry.values()):
            return
        badge = QTextCharFormat()
        index = sum(entry["seconds"] >= seconds for seconds in (1800,3600,7200))
        badge.setBackground(QColor(["#dbf4ef","#9fdfd2","#338975","#175d56"][index]))
        badge.setForeground(QColor("#163e3b" if index<2 else "#ffffff"))
        calendar.setDateTextFormat(QDate(day.year,day.month,day.day),badge)

    records = b.records()
    for day, entry in records.items():
        paint_day(day, entry)
    calendar.selectionChanged.connect(day_summary)
    last = None

    def refresh():
        nonlocal last
        now = time.monotonic()
        pet.update_focus(now)
        b.rollover()
        count, total = b.today()
        stats.setText(f"完成 {count} 次    ·    累计 {total} 分钟   ·   操作即时生效")
        start.setText(pet.focus.text())
        pause.setText(pet.pause_action.text())
        pause.setEnabled(pet.pause_action.isVisible())
        minutes = int(b.seconds//60)
        level, score = b.level()
        goal = 20 if score < 20 else 80
        mood, clock, meter = sidebar
        mood.setText(b.mood(now)+"    ·    "+level)
        meter.setToolTip(f"{level}  ·  好感度 {score} 点")
        meter.setRange(0,goal)
        meter.setValue(min(score,goal))
        clock.setText(f"已陪伴 {minutes//60} 小时 {minutes%60} 分钟")
        stamp = (minutes, b.interactions, total, b.day, int(b.log["seconds"]//60),bool(b.log["seconds"]))
        if stamp == last:
            return
        last = stamp
        records[b.day] = b.log
        days = (b.day-date.fromisoformat(b.first)).days+1
        today = sum(b.log["actions"].values())
        daily.setText(f"今日小目标    陪伴 {min(stamp[4],15)}/15 分钟    ·    互动 {min(today,3)}/3 次"
                      + ("    ✓ 已完成" if stamp[4]>=15 and today>=3 else ""))
        for tile,(caption,value) in zip(tiles,[("相遇",f"第 {days} 天"),("累计陪伴",f"{minutes//60} 小时 {minutes%60} 分钟"),
                                               ("今日陪伴",f"{stamp[4]} 分钟"),("今日互动",f"{today} 次")]):
            tile.setText(f"{caption}<br><b>{value}</b>")
        intimacy.setRange(0,goal)
        intimacy.setValue(min(goal,score))
        next_level = f"距{'熟悉' if goal==20 else '知己'}还差 {goal-score} 点" if score<goal else "最高阶段"
        intimacy.setFormat(f"{level}  ·  {score} 点  ·  {next_level}")
        recent = pet.settings.value("recent","")
        info.setText(f"每次互动或陪伴 10 分钟增加 1 点。累计互动 {b.interactions} 次，摸头 {pet.settings.value('count/pet',0)} 次，投喂 {pet.settings.value('count/feed',0)} 次。最近一次为{NAMES.get(recent,'完成专注' if recent=='focus' else '暂无记录')}。")
        for seconds, bar in bars.items():
            bar.setValue(min(minutes,seconds//60))
        paint_day(b.day,b.log)
        day_summary()
        entries = [records[b.day-timedelta(days=i)] for i in range(b.day.weekday()+1) if b.day-timedelta(days=i) in records]
        week.setText(f"本周   ·   陪伴 {int(sum(e['seconds'] for e in entries)//60)} 分钟   ·   互动 {sum(sum(e['actions'].values()) for e in entries)} 次   ·   专注 {sum(e['minutes'] for e in entries)} 分钟")
        monday = b.day-timedelta(days=b.day.weekday())
        prior = [records[monday-timedelta(days=i)] for i in range(1,8) if monday-timedelta(days=i) in records]
        if prior:
            hits = sum(e["seconds"]>=900 and sum(e["actions"].values())>=3 for e in prior)
            week.setText(week.text()+f"\n上周   ·   陪伴 {int(sum(e['seconds'] for e in prior)//60)} 分钟   ·   互动 {sum(sum(e['actions'].values()) for e in prior)} 次   ·   专注 {sum(e['minutes'] for e in prior)} 分钟   ·   达标 {hits} 天")
        lines = [f"{b.first}    初次相遇"]
        for day,entry in records.items():
            if day.isoformat()!=b.first and any(entry.values()):
                stamp = day.isoformat()[5:]
                label = {"01-01":"一起迎接新年","12-25":"一起过圣诞节","12-31":"一起跨年"}.get(stamp)
                if stamp==b.first[5:]:
                    label = "相遇周年"
                if label:
                    lines.append(f"{day}    {label}")
        for n in (7,30,100,365):
            if days>=n:
                lines.append(f"{date.fromisoformat(b.first)+timedelta(days=n-1)}    相遇第 {n} 天")
        for text,match in [("首次记录投喂",lambda e:e["actions"].get("feed")),("首次记录专注",lambda e:e["minutes"])]:
            first = min((d for d,e in records.items() if match(e)),default=None)
            if first:
                lines.append(f"{first}    {text}")
        pet.check_awards()
        for i, (label,(title,value,target)) in enumerate(zip(labels,b.achievements())):
            earned = pet.settings.value("awards/"+title,"")
            if earned:
                lines.append(f"{earned}    获得「{title}」")
            unit = " 分钟" if i in (3,8,9,10,11,12,13) else ""
            status = earned or f"{value} / {target}{unit}"
            label.percent = min(1,value/target)
            label.earned = bool(earned)
            label.setText(f"<b>{title}</b><br>{status}")
        memories.setText("\n".join(sorted(lines)))
    ticker = QTimer(form.parentWidget())
    ticker.timeout.connect(refresh)
    ticker.start(1000)
    refresh()
    start.clicked.connect(refresh)
    pause.clicked.connect(refresh)
