"""Small accessories and short-lived effects, in local sprite coordinates."""
import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainterPath, QPen, QPolygonF, QFont

GOLD = "#efc979"
TEAL = "#235b61"
CREAM = "#fff6db"


def polygon(p, color, *coords):
    p.setBrush(QColor(color))
    p.drawPolygon(QPolygonF([QPointF(x,y) for x,y in coords]))


def line(p, color, width, *coords):
    p.setPen(QPen(QColor(color),width,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap))
    p.drawPolyline(QPolygonF([QPointF(x,y) for x,y in coords]))


def heart(p,x,y,r,alpha=1):
    p.save()
    p.translate(x,y)
    p.scale(r,r)
    p.setOpacity(max(0,min(alpha,1)))
    path = QPainterPath(QPointF(0,.84))
    path.cubicTo(-2,-.43,-.56,-1.34,0,-.48)
    path.cubicTo(.56,-1.34,2,-.43,0,.84)
    p.setPen(QPen(QColor("#aa5269"),.085))
    p.setBrush(QColor("#ff90a4"))
    p.drawPath(path)
    line(p,"#ffe2da",.12,(-.55,-.38),(-.42,-.51))
    p.restore()


def accessories(p,rect,pose,action,t,now):
    p.save()
    p.translate(rect.topLeft())
    if pose=="fold":
        p.scale(rect.width()/280,rect.height()/341)
        if action in ("read","write"):
            p.setPen(QPen(QColor(TEAL),4))
            polygon(p,CREAM,(112,186),(174,197),(236,186),(230,238),(174,251),(117,238))
            line(p,GOLD,3,(174,198),(174,247))
            for i in range(5):
                y=200+7*i
                line(p,"#a6b3a5",1.6,(124,y),(162,y+7))
                line(p,"#a6b3a5",1.6,(186,y+7),(222,y))
            if action=="write":
                x=191+13*math.sin(t*16)
                y=206+25*t+2*math.sin(t*74)
                line(p,TEAL,7,(x,y),(x+30,y-47))
                line(p,GOLD,4,(x,y),(x+30,y-47))
            else:
                fold=math.cos(t*math.pi*4)
                p.setPen(QPen(QColor("#cdbd95"),1))
                polygon(p,"#fffaeb",(174,198),(174+fold*52,182),(174+fold*49,230),(174,248))
            for x in (119,229):
                p.setPen(QPen(QColor("#835957"),1.8))
                p.setBrush(QColor("#ffdcc5"))
                p.drawEllipse(QPointF(x,224),6,10)
        elif action=="watch":
            p.setPen(QPen(QColor(GOLD),4))
            p.setBrush(QColor(TEAL))
            p.drawEllipse(QPointF(176,211),24,24)
            for i in range(12):
                p.drawPoint(QPointF(176+18*math.cos(i*math.pi/6),211+18*math.sin(i*math.pi/6)))
            line(p,CREAM,2,(168,204),(176,211),(176+14*math.sin(t*4),211-14*math.cos(t*4)))
    elif pose=="cupped":
        p.scale(rect.width()/303,rect.height()/340)
        if action=="hide_face":
            y=176-66*math.sin(math.pi*t)**.42
            p.setPen(QPen(QColor(TEAL),2))
            polygon(p,"#ddf8f4",(112,y),(224,y+4),(218,y+77),(121,y+74))
            line(p,GOLD,2,(120,y+7),(215,y+10),(211,y+70),(128,y+68),(120,y+7))
            heart(p,168,y+36,14)
            for x in (123,216):
                p.setPen(QPen(QColor("#955754"),2))
                p.setBrush(QColor("#ffdbc9"))
                p.drawEllipse(QPointF(x,y+51),9,14)
        elif action=="drink":
            line(p,TEAL,4,(171,160),(183,164),(187,185))
            p.setPen(QPen(QColor(TEAL),2))
            polygon(p,"#9be2d5",(164,173),(204,173),(199,214),(169,214))
            line(p,CREAM,6,(163,173),(205,173))
            heart(p,184,192,8)
        elif action=="heart":
            heart(p,186,184,24+4*math.sin(t*math.pi*4))
    elif pose=="savor" and action=="wipe":
        p.scale(rect.width()/307,rect.height()/330)
        p.translate(166+12*math.sin(t*12),155)
        p.setPen(QPen(QColor(TEAL),2))
        polygon(p,"#e5fff8",(-21,-10),(24,-8),(18,21),(-25,18))
        line(p,GOLD,2,(-19,12),(15,15))
    elif pose=="stand" and action=="music":
        p.scale(rect.width()/370,rect.height()/510)
        p.setPen(QPen(QColor(TEAL),12))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawArc(85,36,211,225,10*16,166*16)
        for x,y in ((93,180),(296,148)):
            p.setBrush(QColor(TEAL))
            p.setPen(QPen(QColor(GOLD),4))
            p.drawRoundedRect(x-14,y-28,28,56,12,12)
            line(p,"#8ff4d6",4,(x,y-12),(x,y+12))
        for i in range(3):
            a=(t*1.8+i/3)%1
            x,y=313+18*math.sin(a*5),118-a*106
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(TEAL))
            p.drawEllipse(QPointF(x,y),8,6)
            line(p,TEAL,4,(x+6,y),(x+6,y-21),(x+15,y-18))
    elif pose=="stretch" and action in ("hang","climb"):
        p.scale(rect.width()/360,rect.height()/490)
        for x,y in ((54,133),(321,82)):
            line(p,TEAL,6,(x,-320),(x,y-14))
            line(p,GOLD,2,(x,-320),(x,y-14))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(TEAL),7))
            p.drawEllipse(QPointF(x,y-8),20,16)
            p.setPen(QPen(QColor(GOLD),4))
            p.drawEllipse(QPointF(x,y-8),20,16)
    elif pose=="hair" and action=="comb":
        p.scale(rect.width()/315,rect.height()/340)
        p.translate(229,100+36*t)
        p.rotate(-15)
        line(p,TEAL,9,(0,0),(0,68))
        for i in range(7):
            line(p,GOLD,3,(-16,i*6),(0,i*6))
    p.restore()


def sparks(p, rect, action, t, amount):
    p.save()
    p.setPen(Qt.PenStyle.NoPen)
    for i in range(round(22*amount)):
        angle=2.4*i
        u=(t+i*.31)%1
        radius=(.46 if action=="fireworks" else .31)*rect.width()
        if action=="fireworks":
            u=(2*t+(i%2)*.47)%1
            center=QPointF(rect.center().x()+(-1 if i%2 else 1)*rect.width()*.36,
                           rect.top()+rect.height()*(.08 if i%2 else .24))
            radius*=.78*u**.55
        else:
            center=rect.center()
            radius*=1-u if action=="stars" else u
        pos=center+QPointF(radius*math.cos(angle),radius*math.sin(angle)+u*u*14)
        p.setOpacity(math.sin(math.pi*u))
        p.setBrush(QColor(("#fbe094","#97ffeb","#ffbbcd")[i%3]))
        p.drawEllipse(pos,2.2,2.2)
    p.restore()


def sleepy(p,rect,now):
    p.save()
    p.setPen(QColor("#62bcae"))
    for i in range(3):
        u=(now*.36+i/3)%1
        p.setOpacity(math.sin(math.pi*u))
        p.setFont(QFont("Segoe UI",round(9+6*u),QFont.Weight.Bold))
        p.drawText(rect.topLeft()+QPointF(rect.width()*.21+9*math.sin(u*5),15-55*u),"z")
    p.restore()
