"""One-point waist suspension, in the existing 340 x 505 drowsy sprite's coordinates."""
import math
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainterPath, QPen


def cord(p, path, width):
    for color, size in [("#43382e",width+3),("#cd904e",width),("#ffe7a2",width*.46)]:
        p.setPen(QPen(QColor(color),size,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap))
        p.drawPath(path)


def waist(p, frame, size, width, height, seconds, strength, reduced, preview):
    """Return the inverse body transform for per-pixel clicks, excluding the cord."""
    p.save()
    scale=size/480
    # Pin the line to the upper edge, and the body to a knot on the near hip.
    pivot=QPointF(149,258)
    length=height*.48 if not preview else height-20-size*.59
    sway=0 if reduced else (0.044+0.065*math.exp(-seconds*1.8))*math.sin(seconds*3.35)
    swing=sway*strength
    tilt=(51+math.degrees(swing)+(0 if reduced else 2.6*math.sin(seconds*2.2)))*strength
    top=QPointF(width*.5-size*.085,0)
    knot=top+QPointF(length*math.sin(swing),length*math.cos(swing))
    rest=QPointF(width*.5-43*scale,height-20-232*scale)
    knot=rest+(knot-rest)*strength
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.save()
    p.translate(knot)
    p.rotate(tilt)
    p.scale(scale,scale)
    p.translate(-pivot)
    inverse=p.worldTransform().inverted()[0]
    p.drawPixmap(QRectF(frame.rect()),frame,QRectF(frame.rect()))
    p.restore()
    # Draw in front of the hair so the line visibly reaches the waist.
    p.setOpacity(strength)
    rope=QPainterPath(top)
    rope.lineTo(knot)
    cord(p,rope,7*scale)
    p.translate(knot)
    p.rotate(tilt)
    p.scale(scale,scale)
    p.translate(-pivot)
    belt=QPainterPath(pivot)
    belt.cubicTo(167,279,210,286,248,268)
    cord(p,belt,11)
    # Two short free ends of the waist knot, with a small brass clasp.
    ends=QPainterPath(QPointF(151,260))
    ends.quadTo(126,279,135,302)
    ends.moveTo(148,261)
    ends.quadTo(120,267,112,284)
    cord(p,ends,6)
    p.setPen(QPen(QColor("#473e39"),3))
    p.setBrush(QColor("#e6b56b"))
    p.drawEllipse(pivot,12,12)
    p.setBrush(QColor("#397c7b"))
    p.drawEllipse(pivot,7,7)
    p.setPen(QPen(QColor("#fff4b9"),2))
    p.drawLine(147,255,151,255)

    # A flat little mouth and worried brows reinforce the half-lidded expression.
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#ffe4d7"))
    p.drawEllipse(QPointF(201,188),9,6)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(QColor("#95584f"),2.6,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap))
    mouth=QPainterPath(QPointF(191,192))
    mouth.quadTo(198,184,211,184)
    p.drawPath(mouth)
    p.setPen(QPen(QColor("#895957"),3,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap))
    p.drawLine(125,163,140,151)
    p.drawLine(210,119,229,118)
    p.save()
    p.translate(265,92)
    p.rotate(-tilt)
    if not reduced:
        p.translate(0,4*math.sin(seconds*2.6))
    drop=QPainterPath(QPointF(0,-21))
    drop.cubicTo(-2,-12,-23,9,-6,17)
    drop.cubicTo(13,25,20,6,0,-21)
    p.setBrush(QColor("#91deed"))
    p.setPen(QPen(QColor("#356276"),2.7))
    p.drawPath(drop)
    p.setPen(QPen(QColor("#f0ffff"),4,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap))
    p.drawLine(-5,3,-6,8)
    p.restore()
    p.restore()
    return inverse
