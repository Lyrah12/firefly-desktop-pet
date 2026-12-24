"""Small accessories and short-lived effects, in local sprite coordinates."""
import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainterPath, QPen, QPolygonF, QFont
from motion import envelope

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


def accessories(p,rect,pose,action,t,now,pinned=False):
    p.save()
    p.translate(rect.topLeft())
    weight = 1. if pinned else envelope(t,.14,.16)
    p.setOpacity(weight)
    if pose=="cupped" and action=="drink":
        p.scale(rect.width()/303,rect.height()/340)
        p.translate(184,196+26*(1-weight)+1.4*math.sin(t*19))
        p.rotate(-6*envelope(t,.29,.25))
        p.translate(-184,-196)
        line(p,TEAL,4,(171,160),(183,164),(187,185))
        p.setPen(QPen(QColor(TEAL),2))
        polygon(p,"#9be2d5",(164,173),(204,173),(199,214),(169,214))
        line(p,CREAM,6,(163,173),(205,173))
        heart(p,184,192,8,weight)
        for x in (165,202):
            p.setBrush(QColor("#ffdcc5"))
            p.setPen(QPen(QColor("#875451"),1.6))
            p.drawEllipse(QPointF(x,196),6,9)
    elif pose=="stretch" and action in ("hang","climb"):
        p.scale(rect.width()/370,rect.height()/498)
        for x,y in ((54,133),(321,82)):
            line(p,TEAL,6,(x,-320),(x,y-14))
            line(p,GOLD,2,(x,-320),(x,y-14))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(TEAL),7))
            p.drawEllipse(QPointF(x,y-8),20,16)
            p.setPen(QPen(QColor(GOLD),4))
            p.drawEllipse(QPointF(x,y-8),20,16)
    p.restore()


def sparks(p, rect, action, t, amount):
    p.save()
    p.setPen(Qt.PenStyle.NoPen)
    for i in range(round(22*amount)):
        angle=2.4*i
        u=(t+i*.31)%1
        center=rect.center()
        radius=.31*rect.width()*(1-u if action=="stars" else u)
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
