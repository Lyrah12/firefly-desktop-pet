"""Run with the project interpreter. Uses only the isolated smoke-test profile."""
import sys
import time
import unittest
from datetime import date
from unittest.mock import patch

from PySide6.QtCore import QPoint, QRect, Qt, QTimer, QProcess
from PySide6.QtWidgets import QApplication, QListWidget, QLineEdit, QPushButton, QSpinBox, QTabWidget
from PySide6.QtTest import QTest
import desktop
from firefly_pet import FireflyPet
from motion import Motion, SEQUENCES
from panel import NAMES


class CompanionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.argv.append("--smoke-test")
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)

    def setUp(self):
        self.pet = FireflyPet()
        self.pet.timer.stop()
        self.pet.resize_pet(200)
        self.pet.show()
        self.app.processEvents()

    def tearDown(self):
        self.pet.close()
        self.pet.deleteLater()
        self.app.processEvents()

    def test_all_clips(self):
        p = self.pet
        self.assertEqual(set(NAMES)-{"drag"},set(SEQUENCES)-{"lift"})
        for name,clip in SEQUENCES.items():
            with self.subTest(name=name):
                p.motion = Motion(0)
                p.motion.play(name,0)
                for pose,_ in clip:
                    p.pose,p.phase = pose,.42
                    self.assertIn(pose,p.frames)
                    self.assertFalse(p.grab().isNull())
                p.motion.sample(15)
                self.assertIsNone(p.motion.action)

    def test_emotion_and_sleep(self):
        p = self.pet
        p.interact("sulk")
        p.interact("pet")
        self.assertEqual(p.motion.action,"reconcile")
        self.assertEqual(p.bond.mood(time.monotonic()+40),"平静")
        p.interact("sleep")
        p.motion.started -= 8
        p.tick()
        self.assertEqual(p.pose,"sleep")
        p.save_position()
        self.assertEqual(p.settings.value("rest"),"sleep")
        p.interact("pet")
        self.assertEqual(p.motion.action,"wake")

    def test_memory(self):
        b = self.pet.bond
        day = date(2028,2,29)
        self.assertTrue(b.occasion(day,"02-29"))
        self.assertFalse(b.occasion(day,"02-29"))
        b.record(b.last+1,False)
        self.assertEqual(b.seconds,0)
        b.seconds = 1800
        self.assertEqual(b.milestone()[0],"palm")
        self.assertIsNone(b.milestone())

    def test_edge(self):
        p = self.pet
        before = p.pos()
        p.peek_edge()
        p.motion.started -= 4
        p.tick()
        self.assertEqual(p.pos(),before)
        p.ledge = (12,.5)
        with patch("desktop.native_rect",return_value=QRect(30,400,480,120)), patch("desktop.user",create=True) as user:
            user.GetForegroundWindow.return_value = 12
            desktop.follow(p)
            self.assertFalse(p.side_peek)
            with patch("desktop.native_rect",return_value=QRect(30,15,480,320)):
                desktop.follow(p)
                self.assertTrue(p.side_peek)
        with patch("desktop.native_rect",return_value=None):
            desktop.follow(p)
            self.assertIsNone(p.ledge)
        p.travel = (0,QPoint(0,0),QPoint(200,0),QPoint(600,0),QPoint(700,0),False)
        p.advance_travel(.42)
        self.assertEqual(p.x(),100)
        p.advance_travel(1.26)
        self.assertEqual(p.x(),650)

    @unittest.skipUnless(sys.platform=="win32" and not sys.flags.isolated, "Windows only")
    def test_native_ledge(self):
        if self.app.platformName() != "windows":
            self.skipTest("requires Windows compositor")
        child = QProcess()
        child.start(sys.executable, ["-c", """
from PySide6.QtWidgets import QApplication, QLabel
from PySide6.QtCore import QTimer
app=QApplication([])
label=QLabel('Firefly window test')
label.resize(340,120)
label.move(120,360)
label.show()
QTimer.singleShot(150, lambda: print(int(label.winId()),flush=True))
QTimer.singleShot(1000, lambda: label.move(210,365))
QTimer.singleShot(1800, app.quit)
app.exec()
"""])
        try:
            self.assertTrue(child.waitForReadyRead(6000))
            handle = int(bytes(child.readLine()))
            rect = desktop.logical(desktop.native_rect(handle))
            ledge = desktop.find_ledge(QPoint(rect.center().x(),rect.top()))
            self.assertTrue(ledge)
            self.assertEqual(ledge[0],handle)
            self.pet.ledge = ledge
            desktop.follow(self.pet)
            x = self.pet.x()
            QTest.qWait(1070)
            desktop.follow(self.pet)
            self.assertGreater(self.pet.x(),x)
        finally:
            child.waitForFinished(4000)
        desktop.follow(self.pet)
        self.assertIsNone(self.pet.ledge)

    def test_panel(self):
        p = self.pet
        counts = []
        def check():
            dlg = self.app.activeModalWidget()
            try:
                items = dlg.findChild(QListWidget)
                counts.append(items.count())
                for row in range(items.count()):
                    items.setCurrentRow(row)
                for edit in dlg.findChildren(QLineEdit):
                    if edit.maxLength()==12:
                        edit.setText("小星")
                dlg.accept()
            finally:
                if dlg.isVisible():
                    dlg.reject()
        QTimer.singleShot(30,check)
        p.open_panel(True)
        self.assertEqual(counts,[len(NAMES)])
        self.assertEqual(p.address("早安"),"小星，早安")
        self.assertFalse(p.motion.action)

    def test_menu(self):
        p = self.pet
        QTest.mouseDClick(p,Qt.MouseButton.LeftButton,pos=QPoint(120,175))
        self.assertFalse(p.click_wait.isActive())
        next(b for b in p.ring.findChildren(QPushButton) if b.text()=="掌心").click()
        self.assertEqual(p.motion.action,"palm")

    def test_controls(self):
        p = self.pet
        results = []
        def check():
            dlg = self.app.activeModalWidget()
            try:
                tabs = dlg.findChild(QTabWidget)
                tabs.setCurrentIndex(1)
                buttons = {b.accessibleName():b for b in dlg.findChildren(QPushButton,"step")}
                results.append(len(buttons))
                buttons["增加目标帧率"].click()
                buttons["减少目标帧率"].click()
                buttons["增加目标帧率"].click()
                results.append(not buttons["减少喝水提醒"].isEnabled())
                tabs.setCurrentIndex(3)
                next(b for b in dlg.findChildren(QPushButton) if b.text()=="在桌面上播放").click()
                results.append(dlg.isVisible())
                dlg.accept()
            finally:
                if dlg.isVisible():
                    dlg.reject()
        QTimer.singleShot(30,check)
        p.open_panel()
        self.assertEqual(results,[14,True,True])
        self.assertEqual(p.options["fps"],31)
        self.assertEqual(len(NAMES),30)
        self.assertFalse({"toy","cuddle"} & p.frames.keys())
        self.assertLessEqual(sum(not a.isSeparator() for a in p.menu.actions()),9)

    def test_refresh_and_visibility(self):
        p = self.pet
        p.set_quiet(True)
        p.tick()
        self.assertEqual(p.timer.interval(),83)
        p.interact("photo")
        self.assertEqual(p.timer.interval(),33)
        p.interact("sleep")
        p.motion.started -= 10
        p.next_blink = time.monotonic()+5
        p.tick()
        self.assertEqual(p.timer.interval(),167)
        p.manual_hide()
        self.assertFalse(p.timer.isActive())
        p.show()
        self.assertTrue(p.timer.isActive())

    def test_dialogue_and_wrap(self):
        p = self.pet
        for action in ("pet","feed","sulk","reconcile","photo","glow"):
            first = p.dialogue.choose(action,100,False,1)
            self.assertNotEqual(first,p.dialogue.choose(action,101,False,1))
            self.assertFalse(p.dialogue.choose(action,102,True,2))
        p.options["nickname"] = "这是十二个字的测试称呼呀"
        p.interact("feed")
        p.spoken_at -= 2
        self.assertFalse(p.grab().isNull())
        p.set_quiet(True)
        self.assertFalse(p.message)


if __name__ == "__main__":
    unittest.main()
