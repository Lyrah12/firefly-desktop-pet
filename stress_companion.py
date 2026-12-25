"""Run python stress_companion.py --cycles 100 --hours 2 with an isolated Qt profile."""
import argparse
import ctypes
import gc
import os
import sys
import time
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from PySide6.QtCore import QEvent,QTimer
from PySide6.QtWidgets import QApplication,QDialog
from firefly_pet import FireflyPet


def working_set():
    if sys.platform!="win32":
        return "-"
    buf=(ctypes.c_size_t*16)()
    handle=ctypes.c_void_p(-1)
    if ctypes.windll.psapi.GetProcessMemoryInfo(handle,ctypes.byref(buf),ctypes.sizeof(buf)):
        return round(buf[2]/1048576,1)
    return "-"


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--cycles",type=int,default=25)
    parser.add_argument("--hours",type=float,default=0)
    args=parser.parse_args()
    sys.argv.append("--smoke-test")
    app=QApplication([])
    app.setQuitOnLastWindowClosed(False)
    p=FireflyPet()
    p.show()
    p.timer.stop()
    for i in range(1,args.cycles+1):
        QTimer.singleShot(50,lambda:app.activeModalWidget().reject())
        p.open_panel(i%2==0)
        app.sendPostedEvents(None,QEvent.Type.DeferredDelete)
        app.processEvents()
        if i in (1,5,args.cycles) or i%10==0:
            gc.collect()
            dialogs=len(p.findChildren(QDialog))
            print(f"{i} cycles, {dialogs} dialogs, working set {working_set()} MiB",flush=True)
            assert dialogs==0
    start=time.monotonic()
    until=start+args.hours*3600
    p.poll.start(1000)
    p.timer.start(50)
    def report():
        assert len(p.scaled)<=18 and len(p.outlines)<=18
        print(f"{time.monotonic()-start:.1f}s, cache {len(p.scaled)}, working set {working_set()} MiB",flush=True)
        if time.monotonic()>=until:
            app.quit()
    if args.hours:
        timer=QTimer()
        timer.timeout.connect(report)
        timer.start(min(60000,max(1000,round(args.hours*360000))))
        app.exec()
    p.close()


if __name__=="__main__":
    main()
