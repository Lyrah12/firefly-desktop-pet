"""Remember positions per display and keep autonomous movement in the chosen region."""
import time
import json
from PySide6.QtCore import QPoint,QRect,QObject,QTimer,QRectF,QPointF,Qt
from PySide6.QtWidgets import QApplication, QWidget
from PySide6.QtGui import QCursor, QColor, QPainter, QPen
from motion import smooth,Motion
import desktop


def display_key(screen):
    return (screen.name()+"|"+screen.serialNumber()).encode().hex()


def area(pet):
    src=pet.screen().availableGeometry()
    o=pet.options
    if not o["limit_area"]:
        return src
    w=max(pet.width(),round(src.width()*(o["area_right"]-o["area_left"])/100))
    h=max(pet.height(),round(src.height()*(o["area_bottom"]-o["area_top"])/100))
    x=min(src.right()+1-w,src.left()+round(src.width()*o["area_left"]/100))
    y=min(src.bottom()+1-h,src.top()+round(src.height()*o["area_top"]/100))
    return QRect(x,y,w,h)


def clamp(rect,point,size):
    return QPoint(max(rect.left(),min(point.x(),rect.right()+1-size.width())),
                  max(rect.top(),min(point.y(),rect.bottom()+1-size.height())))


class Workspace(QObject):
    def __init__(self,pet):
        super().__init__(pet)
        self.pet=pet
        self.dodge=None
        self.next_check=0
        self.near=None
        self.screen_change=QTimer(self)
        self.screen_change.setSingleShot(True)
        self.screen_change.timeout.connect(self.adjust)
        app=QApplication.instance()
        app.screenAdded.connect(self.register)
        app.screenRemoved.connect(self.changed)
        for screen in app.screens():
            self.register(screen)

    def register(self,screen):
        screen.availableGeometryChanged.connect(self.changed)
        screen.logicalDotsPerInchChanged.connect(self.changed)
        self.changed()

    def changed(self,*args):
        self.screen_change.start(350)

    def adjust(self):
        p=self.pet
        if p.dragging:
            self.changed()
            return
        p.scaled.clear()
        p.outlines.clear()
        p.keep_on_screen()
        if p.docked:
            p.place_on_edge()
        p.update()

    def save(self,spot=False):
        p=self.pet
        if not p.screen() or p.travel:
            return
        name=display_key(p.screen())
        geo=p.screen().availableGeometry()
        pos=(p.peek_origin if p.peek_origin is not None else p.pos())-geo.topLeft()
        p.settings.setValue("place/"+("rest" if spot else name),json.dumps([name,pos.x(),pos.y(),p.pet_size]))
        if spot:
            p.message="记住这里了。"
            p.message_until=time.monotonic()+3

    def get(self,screen=None):
        key=display_key(screen) if screen else "rest"
        try:
            name,x,y,size=json.loads(self.pet.settings.value("place/"+key,""))
            if any(type(n)!=int or abs(n)>100000 for n in (x,y,size)) or not 160<=size<=400:
                return
            target=next((s for s in QApplication.screens() if display_key(s)==name),None)
            if target:
                geo=target.availableGeometry()
                return geo.topLeft()+QPoint(x,y),size
        except (TypeError,ValueError,RecursionError):
            return

    def go(self,screen=None):
        result=self.get(screen)
        if result is None:
            return False
        p=self.pet
        self.dodge=None
        p.hanging=p.docked=p.away=p.auto_sleep=False
        p.peek_side=p.retreat=p.peek_shift=p.exit_shift=p.corner=0
        p.ledge=p.peek_origin=p.run_origin=p.travel=None
        p.motion=Motion(time.monotonic())
        p.pose,p.phase="stand",0
        pos,size=result
        p.resize_pet(size)
        p.move(pos)
        p.recover()
        p.save_position()
        return True

    def check(self,now):
        p=self.pet
        if (not p.options["avoid"] or p.motion.action or p.dragging or p.press_pos is not None
                or p.docked or p.hanging or p.ledge or p.peek_side or p.travel or p.quiet or p.busy
                or p.concentrating or p.motion.rest!="stand" or now<self.next_check
                or QApplication.activeModalWidget() or QApplication.activePopupWidget()):
            self.near=None
            return
        cursor=QCursor.pos()
        # Respect intentional hovering over the character. Only respond to another window.
        if not p.geometry().adjusted(-65,-45,65,45).contains(cursor) or p.geometry().contains(cursor):
            self.near=None
            return
        if not desktop.foreground_contains(cursor):
            return
        if self.near is None:
            self.near=now
            return
        if now-self.near<1.5:
            return
        bounds=area(p)
        choices=[clamp(bounds,p.pos()+QPoint(dx,0),p.size()) for dx in (-p.width(),p.width())]
        best=max(choices,key=lambda pt:(pt+p.rect().center()-cursor).manhattanLength())
        if (best+p.rect().center()-cursor).manhattanLength()>(p.geometry().center()-cursor).manhattanLength()+40:
            self.dodge=(now,p.pos(),best)
        self.next_check=now+45
        self.near=None

    def step(self,now):
        if not self.dodge:
            return
        p=self.pet
        if p.motion.action or p.dragging or p.press_pos or p.travel or p.quiet or p.busy or p.concentrating:
            self.dodge=None
            return
        start,a,b=self.dodge
        u=(now-start)/.72
        p.move(a+(b-a)*smooth(u))
        if u>=1:
            self.dodge=None




class AreaEditor(QWidget):
    keys = ("area_left","area_top","area_right","area_bottom")

    def __init__(self, fields, geometry):
        super().__init__()
        self.fields = [fields[k] for k in self.keys]
        self.ratio = geometry.width()/geometry.height()
        self.origin = None
        self.setFixedHeight(148)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setAccessibleName("拖动框选活动范围")
        for field in self.fields:
            field.valueChanged.connect(self.update_preview)

    def update_preview(self, value):
        self.update()

    def bounds(self):
        w = min(self.width()-12,136*self.ratio)
        h = w/self.ratio
        return QRectF((self.width()-w)/2,(148-h)/2,w,h)

    def paintEvent(self,event):
        p = QPainter(self)
        r = self.bounds()
        p.fillRect(r,QColor("#203944"))
        p.setOpacity(1 if self.isEnabled() else .45)
        p.setPen(QPen(QColor("#46606a"),1))
        for i in range(1,4):
            p.drawLine(r.topLeft()+QPointF(r.width()*i/4,0),r.bottomLeft()+QPointF(r.width()*i/4,0))
            p.drawLine(r.topLeft()+QPointF(0,r.height()*i/4),r.topRight()+QPointF(0,r.height()*i/4))
        l,t,a,b = (field.value()/100 for field in self.fields)
        p.setPen(QPen(QColor("#8bf3dc" if l<a and t<b else "#ff9189"),2))
        p.setBrush(QColor(64,204,175,85))
        p.drawRect(QRectF(r.x()+l*r.width(),r.y()+t*r.height(),(a-l)*r.width(),(b-t)*r.height()).normalized())
        p.end()

    def percent(self,point):
        r = self.bounds()
        return [max(0,min(100,round(100*v))) for v in
                ((point.x()-r.x())/r.width(),(point.y()-r.y())/r.height())]

    def mousePressEvent(self,event):
        if event.button()==Qt.MouseButton.LeftButton and self.bounds().adjusted(-.5,-.5,.5,.5).contains(event.position()):
            self.origin = self.percent(event.position())

    def mouseMoveEvent(self,event):
        if self.origin is None:
            return
        x,y = self.percent(event.position())
        a,b = self.origin
        if x!=a and y!=b:
            for field,value in zip(self.fields,(min(x,a),min(y,b),max(x,a),max(y,b))):
                field.setValue(value)

    def mouseReleaseEvent(self,event):
        self.mouseMoveEvent(event)
        self.origin = None

