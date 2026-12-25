"""Follow a window edge using geometry only. Never move the other window."""
import ctypes as c
from ctypes import wintypes as w
import os
import sys
from PySide6.QtCore import QPoint, QRect
from PySide6.QtWidgets import QApplication

if sys.platform == "win32":
    user = c.windll.user32
    user.GetTopWindow.restype = user.GetWindow.restype = w.HWND
    user.GetForegroundWindow.restype = w.HWND


def native_rect(handle):
    hwnd = w.HWND(handle)
    process = w.DWORD()
    user.GetWindowThreadProcessId(hwnd, c.byref(process))
    if (not process.value or process.value == os.getpid() or user.IsIconic(hwnd)
            or not user.IsWindowVisible(hwnd) or user.IsZoomed(hwnd)
            or user.GetWindowLongW(hwnd, -20) & 0x80):
        return None
    rect = w.RECT()
    if not user.GetWindowRect(hwnd, c.byref(rect)):
        return None
    cloaked = w.DWORD()
    dwm = c.windll.dwmapi
    dwm.DwmGetWindowAttribute(hwnd,14,c.byref(cloaked),c.sizeof(cloaked))
    if cloaked.value:
        return None
    dwm.DwmGetWindowAttribute(hwnd,9,c.byref(rect),c.sizeof(rect))
    return QRect(rect.left, rect.top, rect.right-rect.left, rect.bottom-rect.top)


def logical(rect):
    # In Qt on Windows monitor origins remain physical, sizes are scaled.
    for screen in QApplication.screens():
        geo = screen.geometry()
        ratio = screen.devicePixelRatio()
        origin = geo.topLeft()
        native = QRect(origin,geo.size()*ratio)
        if native.contains(QPoint(rect.center().x(), rect.top())):
            return QRect(origin + (rect.topLeft()-origin)/ratio, rect.size()/ratio)


def find_ledge(point):
    if sys.platform != "win32":
        return None
    handle = user.GetTopWindow(None)
    for _ in range(128):
        if not handle:
            break
        bounds = native_rect(handle)
        rect = logical(bounds) if bounds else None
        if rect and rect.width() > 150 and rect.height() > 75:
            if rect.left() <= point.x() <= rect.right() and abs(point.y()-rect.top()) <= 32:
                return handle, (point.x()-rect.left()) / rect.width()
            if rect.contains(point):
                break
        handle = user.GetWindow(w.HWND(handle), 2)
    return None


def nearby_ledge(pet, area):
    if sys.platform!="win32" or not area.contains(pet.geometry()):
        return None
    handle = user.GetForegroundWindow()
    bounds = native_rect(handle) if handle else None
    rect = logical(bounds) if bounds else None
    if not rect or rect.width()<pet.pet_size or rect.height()<80:
        return None
    margin = pet.pet_size//2
    x = max(rect.left()+margin,min(pet.geometry().center().x(),rect.right()-margin))
    target = QRect(x-pet.width()//2,rect.top()-pet.height()+20+round(pet.pet_size*.16),
                   pet.width(),pet.height())
    if area.contains(target) and (target.topLeft()-pet.pos()).manhattanLength()<=pet.options["radius"]:
        return handle,(x-rect.left())/rect.width()


def follow(pet):
    pet.side_peek = False
    handle, fraction = pet.ledge
    bounds = native_rect(handle)
    rect = logical(bounds) if bounds else None
    if not rect:
        pet.ledge = None
        pet.keep_on_screen()
        return
    x = rect.left() + round(fraction*rect.width())
    screen = QApplication.screenAt(QPoint(x,rect.top()))
    if not screen:
        pet.ledge = None
        pet.keep_on_screen()
        return
    area = screen.availableGeometry()
    top = rect.top()-pet.height()+20+round(pet.pet_size*.16)
    left = max(area.left(),min(x-pet.width()//2,area.right()+1-pet.width()))
    # Prefer an unobstructed side if another app covers the perch.
    edge = rect if top < area.top()-65 else None
    front = user.GetForegroundWindow() if sys.platform == "win32" else None
    if front and front != handle:
        bounds = native_rect(front)
        foreground = logical(bounds) if bounds else None
        if foreground and foreground.contains(QPoint(x,top+pet.height()//2)):
            edge = foreground
    if edge:
        side = edge.right() if area.right()-edge.right() > edge.left()-area.left() else edge.left()
        pet.edge_flip = side == edge.left()
        dx = round(pet.pet_size*.21) * (-1 if pet.edge_flip else 1)
        left = max(area.left(),min(side+dx-pet.width()//2,area.right()+1-pet.width()))
        top = max(area.top(),min(edge.center().y()-pet.height()//2,area.bottom()-pet.height()+1))
        pet.side_peek = True
        if not pet.motion.action:
            pet.pose = "peek"
    target = QPoint(left, min(top, area.bottom()+1-pet.height()))
    if getattr(pet,"auto_ledge",None)==pet.ledge:
        from workspace import area as activity_area
        if screen!=pet.screen() or not activity_area(pet).contains(QRect(target,pet.size())):
            pet.ledge = pet.auto_ledge = None
            return
    delta = target-pet.pos()
    if (not pet.options["reduce_motion"] and screen==pet.screen()
            and delta.manhattanLength()>3 and abs(delta.x())+abs(delta.y())<pet.width()*2):
        target = pet.pos()+delta*.44
    pet.move(target)

def foreground_contains(point):
    if sys.platform!="win32":
        return False
    handle=user.GetForegroundWindow()
    rect=native_rect(handle) if handle else None
    bounds=logical(rect) if rect else None
    return bool(bounds and bounds.contains(point))

def presenting():
    """Use the OS presentation/fullscreen state without enumerating app titles."""
    if sys.platform!="win32":
        return False
    state=c.c_int()
    query=getattr(c.windll.shell32,"SHQueryUserNotificationState",None)
    return bool(query and query(c.byref(state))==0 and state.value in (3,4,7))
