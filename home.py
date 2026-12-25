"""Companion dashboard, updated only while visible."""
from datetime import date,datetime
import time
import math

from PySide6.QtCore import Qt,QTimer,QRectF,QPointF
from PySide6.QtGui import QPainter,QColor,QRadialGradient,QPen
from PySide6.QtWidgets import QWidget,QLabel,QPushButton,QHBoxLayout,QGridLayout,QProgressBar
from panel import NAMES,symbol


class Sky(QWidget):
    def __init__(self,pet):
        super().__init__()
        self.pet=pet
        self.setMinimumSize(132,202)
        self.setMaximumWidth(272)
        self.setAccessibleName("流萤 · 陪伴立绘")

    def paintEvent(self,event):
        p=QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing|QPainter.RenderHint.SmoothPixmapTransform)
        w,h=self.width(),self.height()
        p.translate(w*.50,h*.5)
        halo=QRadialGradient(0,0,min(w,h)*.55)
        halo.setColorAt(0,QColor(115,228,199,134))
        halo.setColorAt(1,QColor(117,211,196,0))
        p.fillRect(QRectF(-w/2,-h/2,w,h),halo)
        r=min(w,h)*.43
        p.save()
        p.rotate(-16)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(179,154,87,125),1))
        p.drawEllipse(QPointF(0,0),r,r*.65)
        p.restore()
        p.setPen(Qt.PenStyle.NoPen)
        for i in range(15):
            a=i*math.tau/15
            p.save()
            p.translate(math.cos(a)*r,math.sin(a)*r*.92)
            p.setBrush(QColor("#d7aa58" if i%3 else "#48b599"))
            s=4 if i%4==0 else 1.5
            p.drawEllipse(QPointF(),s,s*.32)
            p.drawEllipse(QPointF(),s*.32,s)
            p.restore()
        b=self.pet.bond
        key={"开心":"happy","困倦":"drowsy","好奇":"cupped","害羞":"shy","满足":"savor"}.get(b.mood(time.monotonic()),"greet")
        pix=self.pet.frames.get(key,self.pet.frames["stand"])[0]
        scale=min((h-12)/pix.height(),w*.9/pix.width())
        x,y=pix.width()*scale,pix.height()*scale
        p.drawPixmap(QRectF(-x/2,-y/2,x,y),pix,QRectF(pix.rect()))
        p.end()


def dashboard(pet,tabs,section,card,note):
    form=section("陪伴首页")
    stack=form.parentWidget().parentWidget().layout()
    hero=QHBoxLayout()
    sky=Sky(pet)
    hero.addWidget(sky,5)
    details=QGridLayout()
    details.setVerticalSpacing(10)
    hello=QLabel()
    hello.setTextFormat(Qt.TextFormat.PlainText)
    hello.setWordWrap(True)
    hello.setObjectName("title")
    state=QLabel()
    state.setWordWrap(True)
    progress=QProgressBar()
    progress.setObjectName("meter")
    progress.setTextVisible(False)
    for row,w in enumerate((hello,state,progress)):
        details.addWidget(w,row,0,1,2)
    for i,(label,key) in enumerate([("摸摸头","pet"),("投喂","feed"),("图鉴","gallery"),("专注","focus")]):
        btn=QPushButton(label)
        if key=="gallery":
            btn.clicked.connect(lambda:tabs.setCurrentIndex(3))
        elif key=="focus":
            btn.clicked.connect(lambda:tabs.setCurrentIndex(5))
        else:
            def act(_,action=key):
                if not pet.isVisible():
                    pet.restore()
                pet.interact(action)
                refresh()
            btn.clicked.connect(act)
        details.addWidget(btn,3+i//2,i%2)
    details.setHorizontalSpacing(8)
    hero.addLayout(details,6)
    form.addRow(hero)
    form=card(stack,"今天")
    tiles=QHBoxLayout()
    tiles.setSpacing(8)
    fields=[]
    for _ in range(3):
        field=QLabel()
        field.setAlignment(Qt.AlignmentFlag.AlignCenter)
        field.setObjectName("tile")
        tiles.addWidget(field,1)
        fields.append(field)
    form.addRow(tiles)
    habits=note(form,"")
    form=card(stack,"最近的回忆")
    recent=note(form,"")
    badge=QLabel()
    badge.setObjectName("tile")
    badge.setWordWrap(True)
    form.addRow(badge)
    open_log=QPushButton("查看陪伴档案")
    open_log.clicked.connect(lambda:tabs.setCurrentIndex(5))
    form.addRow(open_log)
    page=tabs.widget(tabs.count()-1)
    last=None
    def refresh():
        nonlocal last
        if tabs.currentWidget()!=page:
            return
        b=pet.bond
        b.rollover()
        now=datetime.now()
        mood=b.mood(time.monotonic())
        stamp=(b.day,now.hour,mood,int(b.log["seconds"]//60),b.interactions,b.total_focus,b.level())
        if stamp==last:
            return
        last=stamp
        sky.update()
        text="早安" if 5<=now.hour<11 else "中午好" if 11<=now.hour<14 else "下午好" if 14<=now.hour<18 else "晚上好" if now.hour>=18 else "夜深了"
        hello.setText(text+("，"+pet.options["nickname"] if pet.options["nickname"] else "，今天也一起吧"))
        days=(date.today()-date.fromisoformat(b.first)).days+1
        level,score=b.level()
        state.setText(f"相遇第 {days} 天    ·    {mood}\n{level}    ·    好感度 {score}")
        goal=20 if score<20 else 80
        progress.setRange(0,goal)
        progress.setValue(min(score,goal))
        for tile,label,value in zip(fields,["陪伴","互动","专注"],[f"{stamp[3]} 分钟",f"{sum(b.log['actions'].values())} 次",f"{b.today()[1]} 分钟"]):
            tile.setText(f"{label}<br><b>{value}</b>")
        habits.setText(pet.habits.summary())
        action=pet.settings.value("recent","")
        recent.setText("上次互动    ·    "+NAMES.get(action,"完成专注" if action=="focus" else "还没有记录"))
        pet.check_awards()
        awards=[(pet.settings.value("awards/"+title,""),title) for title,_,_ in b.achievements()]
        day,title=max(awards)
        badge.setText(f"最新成就    ·    {title}     {day}" if day else "试试摸摸头，解锁第一枚互动徽章。")
    timer=QTimer(page)
    timer.timeout.connect(refresh)
    timer.start(1000)
    tabs.currentChanged.connect(refresh)
    return tabs.count()-1

