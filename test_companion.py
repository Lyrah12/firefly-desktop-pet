"""Run with the project interpreter. Uses only the isolated smoke-test profile."""
import sys
import time
import unittest
from datetime import date
from unittest.mock import patch

from PySide6.QtCore import QPoint, QRect, Qt, QTimer, QProcess
from PySide6.QtWidgets import QApplication, QComboBox, QSlider, QListWidget, QLineEdit, QPushButton, QSpinBox, QTabWidget
from PySide6.QtTest import QTest
import desktop
from firefly_pet import FireflyPet
from motion import Motion, SEQUENCES, faces_right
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

    def test_focus_lifecycle(self):
        p = self.pet
        p.toggle_focus()
        p.pause_focus()
        self.assertTrue(0 < p.focus_paused <= 1500)
        self.assertFalse(p.concentrating)
        p.update_focus(time.monotonic()+2000)
        self.assertEqual(p.bond.today(), (0,0))
        p.pause_focus()
        self.assertTrue(p.concentrating)
        p.toggle_focus()
        self.assertFalse(p.due["focus"])
        self.assertEqual(p.bond.today(), (0,0))
        for count in range(1,3):
            p.toggle_focus()
            p.set_quiet(True)
            if count==2:
                p.manual_hide()
            p.due["focus"] = time.monotonic()-1
            p.housekeeping()
            p.housekeeping()
            self.assertEqual(p.bond.today(), (count,25*count))
            self.assertFalse(p.due["focus"])
            self.assertEqual(p.focus.text(),"开始专注")
            self.assertFalse(p.message)
        p.restore()
        p.set_quiet(False)
        p.housekeeping()
        self.assertIn("专注结束",p.message)
        p.toggle_focus()
        self.assertTrue(p.concentrating)

    def test_bond_score(self):
        p = self.pet
        p.interact("wave", automatic=True)
        self.assertEqual(p.bond.interactions,0)
        p.interact("feed")
        p.bond.seconds = 19*600
        self.assertEqual(p.bond.level(),("熟悉",20))
        self.assertIn("蛋糕",p.bond.greeting(10))
        self.assertEqual(p.bond.greeting(12),"")

    def test_favorites_and_theme(self):
        p = self.pet
        results = []
        def check():
            dialog = self.app.activeModalWidget()
            try:
                tabs = dialog.findChild(QTabWidget)
                page = tabs.widget(3)
                items = page.findChild(QListWidget)
                category = page.findChild(QComboBox)
                category.setCurrentIndex(1)
                results.append(all(items.isRowHidden(i) for i in range(items.count())))
                category.setCurrentIndex(0)
                items.setCurrentRow(2)
                next(b for b in page.findChildren(QPushButton) if "收藏" in b.text()).click()
                category.setCurrentIndex(1)
                results.append([i for i in range(items.count()) if not items.isRowHidden(i)])
                tabs.setCurrentIndex(4)
                tabs.widget(4).findChild(QComboBox).setCurrentIndex(2)
                results.append(dialog.dirty())
                tabs.widget(4).findChild(QSlider).setValue(76)
                next(b for b in dialog.findChildren(QPushButton) if b.text()=="保存设置").click()
            finally:
                if dialog.isVisible():
                    dialog.dirty = None
                    dialog.reject()
        QTimer.singleShot(50,check)
        p.open_panel(True)
        self.assertEqual(results,[True,[2],True])
        self.assertEqual(p.options["theme"],2)
        self.assertEqual(p.options["opacity"],76)
        self.assertEqual(p.settings.value("favorites"),"feed")

    def test_disabled_random_actions(self):
        p = self.pet
        p.weights = dict.fromkeys(NAMES,0)
        p.next_idle = 0
        p.tick()
        self.assertFalse(p.motion.action)
        self.assertGreater(p.next_idle,time.monotonic())
        p.options["economy"] = True
        p.interact("wave")
        self.assertGreaterEqual(p.timer.interval(),55)

    def test_animated_edges(self):
        p=self.pet
        area=p.screen().availableGeometry()
        p.interact("drag")
        p.move(area.center().x()-p.width()//2,area.top()-50)
        p.finish_drag(QPoint(area.center().x(),area.top()))
        p.motion.started -= 5
        p.tick()
        self.assertTrue(p.hanging)
        self.assertEqual(p.pose,"stretch")
        self.assertFalse(p.grab().isNull())
        p.interact("drag")
        p.move(area.left(),area.center().y()-p.height()//2)
        p.finish_drag(QPoint(area.left(),area.center().y()))
        self.assertFalse(p.hanging)
        self.assertEqual(p.peek_side,-1)
        p.grab()
        self.assertFalse(p.solid_at(QPoint(2,2)))
        self.assertTrue(any(p.solid_at(QPoint(x,y)) for x in range(10,100,10)
                            for y in range(100,p.height()-20,20)))
        QTest.mouseClick(p,Qt.MouseButton.LeftButton,pos=QPoint(50,160))
        self.assertEqual(p.motion.action,"stepout")
        self.assertFalse(p.peek_side)
        p.motion.started -= 5
        p.tick()
        self.assertEqual(p.peek_offset(),0)

    def test_log_and_recovery(self):
        p=self.pet
        p.interact("feed")
        p.bond.record(p.bond.last+1,True)
        p.bond.complete(25)
        day=p.bond.history(date.today())
        self.assertEqual(day["actions"],{"feed":1})
        self.assertEqual(day["minutes"],25)
        self.assertTrue(day["seconds"]>0)
        self.assertEqual(p.bond.achievements()[0][1],1)
        p.toggle_focus()
        p.due["focus"]=time.monotonic()+35
        p.checkpoint()
        p.due["focus"]=0
        p.resume_checkpoint()
        self.assertTrue(34<=p.focus_paused<=35)
        p.toggle_focus()
        self.assertFalse(p.settings.contains("pendingFocus"))
        p.settings.setValue("pendingFocus","bad data")
        p.resume_checkpoint()
        self.assertFalse(p.settings.contains("pendingFocus"))

    def test_backup(self):
        from pathlib import Path
        from PySide6.QtWidgets import QFileDialog,QMessageBox
        p=self.pet
        file=Path(p.profile.filePath("backup.json"))
        results=[]
        def check():
            dialog=self.app.activeModalWidget()
            try:
                buttons={b.text():b for b in dialog.findChildren(QPushButton)}
                name=next(e for e in dialog.findChildren(QLineEdit) if e.maxLength()==12)
                name.setText("星光")
                with patch.object(QFileDialog,"getSaveFileName",return_value=(str(file),"")):
                    buttons["导出设置"].click()
                import json
                legacy=json.loads(file.read_text())
                legacy["options"]["weights"]=json.dumps({"write":3,"hair":2})
                file.write_text(json.dumps(legacy))
                name.clear()
                with patch.object(QFileDialog,"getOpenFileName",return_value=(str(file),"")), patch.object(
                        QMessageBox,"information"),patch.object(QMessageBox,"warning") as warning:
                    buttons["导入设置"].click()
                    results.append(name.text())
                    file.write_text('{"version":1,"options":{"fps":99999,"nickname":"no"}}')
                    buttons["导入设置"].click()
                    results.extend([warning.called,name.text()])
            finally:
                dialog.dirty=None
                dialog.reject()
        QTimer.singleShot(50,check)
        p.open_panel()
        self.assertEqual(results,["星光",True,"星光"])
        self.assertEqual(p.options["nickname"],"")

    def test_retired_actions(self):
        from companion import RETIRED_ACTIONS, migrate_actions
        from dialogue import LINES
        from panel import CATEGORIES
        self.assertTrue(RETIRED_ACTIONS.isdisjoint(NAMES))
        self.assertTrue(RETIRED_ACTIONS.isdisjoint(SEQUENCES))
        self.assertTrue(RETIRED_ACTIONS.isdisjoint(LINES))
        self.assertCountEqual(" ".join(CATEGORIES.values()).split(),NAMES)
        options={"favorites":"comb wave hair double_wave","weights":'{"read":2,"wave":3}'}
        self.assertEqual(migrate_actions(options,self.pet.settings),{"wave":3})
        self.assertEqual(self.pet.settings.value("favorites"),"wave hair")
        self.assertEqual(options["favorites"],"wave hair")
        self.assertIn("hair",SEQUENCES)
        self.assertIn("wave",SEQUENCES)

    def test_preview_timelines(self):
        for key in NAMES:
            with self.subTest(action=key):
                m = Motion.preview(key)
                elapsed = 0.
                for pose, seconds in m.sequence:
                    self.assertGreater(seconds, 0)
                    actual, phase = m.sample(elapsed+seconds/2)
                    self.assertEqual(actual, pose)
                    self.assertAlmostEqual(phase, .5)
                    elapsed += seconds
                self.assertEqual(m.sample(elapsed+.1)[0], m.rest)
                self.assertIsNone(m.action)
        self.assertEqual(sum(frame=="stand" for frame,_ in SEQUENCES["wink"]),1)
        self.assertNotIn("kick_l",dict(SEQUENCES["meteor"]))

    def test_walk_and_release(self):
        p = self.pet
        area = p.screen().availableGeometry()
        for side in (-1,1):
            p.pin_peek(side,area)
            p.interact("stepout")
            self.assertEqual(side*p.exit_shift,abs(p.exit_shift))
            self.assertGreater(abs(p.exit_shift),0)
            for pose in ("profile","pass1","stride","pass2","leap"):
                self.assertEqual(faces_right("stepout",pose,0,p.exit_shift),side<0)
            p.motion.started -= 3
            p.tick()
            self.assertFalse(p.peek_shift)
        p.pin_top(area)
        p.interact("land")
        self.assertFalse(p.hanging)
        self.assertEqual(p.motion.sample(p.motion.started+.1)[0],"stretch")
        self.assertEqual(p.motion.sample(p.motion.started+.46)[0],"bend")
        self.assertEqual(p.motion.sample(p.motion.started+1)[0],"stand")

    def test_pose_continuity(self):
        # Compare silhouettes a frame apart, excluding particles and the halo.
        from PySide6.QtGui import QImage, QPainter
        p = self.pet
        p.resize_pet(260)
        p.options.update(ambient=False,particles=0)
        p.started = 0
        def center(m, stamp):
            pose,phase = m.sample(stamp)
            image = QImage(120,160,QImage.Format.Format_RGBA8888)
            image.fill(Qt.GlobalColor.transparent)
            painter = QPainter(image)
            painter.scale(.4,.4)
            try:
                p.draw_character(painter,100+stamp,pose,phase,m.action,True)
            finally:
                painter.end()
            pixels = bytes(image.constBits())[3::4]
            mask = [i for i,value in enumerate(pixels) if value>125]
            self.assertTrue(mask)
            return (sum(i%120 for i in mask)/len(mask),sum(i//120 for i in mask)/len(mask))
        for key in ("climb","hang","meteor","chin","sit","stand","run","stepout"):
            with self.subTest(action=key):
                m = Motion.preview(key)
                elapsed = 0
                for _,seconds in m.sequence:
                    elapsed += seconds
                    x,y = center(m,elapsed-1/60)
                    xx,yy = center(m,elapsed+1/60)
                    self.assertLess(((xx-x)**2+(yy-y)**2)**.5/.4,18, (key,elapsed))

    def test_extra_rendering(self):
        from motion import EXTRAS
        p=self.pet
        for key,(_,_,clip) in EXTRAS.items():
            p.motion.action=key
            for pose,_ in clip:
                p.pose,p.phase=pose,.5
                self.assertFalse(p.grab().isNull())
        self.assertLessEqual(len(p.scaled),18)
        self.assertLessEqual(len(p.outlines),18)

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

    def test_drag_to_screen_sides(self):
        p = self.pet
        area = p.screen().availableGeometry()
        for size in (200,260,330):
            p.resize_pet(size)
            for side in (-1,1):
                edge = area.left() if side < 0 else area.right()
                point = QPoint(edge-side*5, area.center().y())
                p.interact("drag")
                p.move(point-p.rect().center())
                p.finish_drag(point)
                self.assertEqual(p.peek_side,side)
                self.assertEqual(p.edge_flip,side>0)
                self.assertEqual(p.settings.value("peekSide",type=int),side)
                p.motion.started -= 6
                p.next_idle = 0
                p.tick()
                self.assertEqual(p.pose,"peek")
                self.assertIsNone(p.motion.action)
                self.assertFalse(p.docked)
                self.assertFalse(p.grab().isNull())
                p.manual_hide()
                p.restore()
                self.assertEqual(p.geometry().left() if side<0 else p.geometry().right(),edge)
                p.interact("drag")
                p.move(area.center()-p.rect().center())
                p.finish_drag(area.center())
                self.assertEqual(p.peek_side,0)
                self.assertEqual(p.motion.action,"land")
        p.interact("drag")
        p.move(area.bottomRight()-p.rect().center())
        p.finish_drag(area.bottomRight())
        self.assertTrue(p.docked)
        self.assertEqual(p.peek_side,0)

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
from PySide6.QtWidgets import QApplication, QComboBox, QSlider, QLabel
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
        self.assertEqual(len(NAMES),47)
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
