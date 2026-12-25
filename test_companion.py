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
        errors=[]
        hook=sys.excepthook
        def capture(kind,exc,tb):
            import traceback
            errors.append("".join(traceback.format_exception(kind,exc,tb)))
        sys.excepthook=capture
        def check_callbacks():
            sys.excepthook=hook
            if errors:
                self.fail("\n".join(errors))
        self.addCleanup(check_callbacks)
        self.pet = FireflyPet()
        self.pet.timer.stop()
        self.pet.resize_pet(200)
        self.pet.show()
        self.app.processEvents()

    def tearDown(self):
        self.pet.close()
        self.pet.deleteLater()
        self.app.processEvents()

    def test_carry_velocity_and_hold(self):
        from rhythm import Carry
        c = Carry()
        c.begin(10)
        self.assertTrue(c.move(QPoint(140,-70),10.04))
        self.assertFalse(c.move(QPoint(140,-70),10.08))
        drift = c.release(10.09,0,200)
        self.assertGreater(drift.x(),0)
        self.assertLess(drift.y(),0)
        self.assertLessEqual(drift.x(),96)
        self.assertIsNone(c.release(11,0,200))
        self.assertLess(c.impact,.3)
        c.release(11,500,200)
        self.assertGreater(c.impact,.66)
        self.assertEqual(c.held(14),"好奇")
        self.assertIsNone(c.held(15))
        self.assertEqual(c.held(22),"闹别扭")

    def test_coast_priority(self):
        p = self.pet
        area = p.screen().availableGeometry()
        for reduced,top in ((False,False),(True,False),(False,True)):
            p.options["reduce_motion"] = reduced
            p.interact("drag")
            p.move(area.center()-p.rect().center())
            p.carry.velocity.setX(1500)
            p.carry.sampled = time.monotonic()
            p.finish_drag(QPoint(area.center().x(),area.top()) if top else area.center())
            self.assertEqual(p.hanging,top)
            self.assertEqual(bool(p.carry.coast),not (reduced or top))
            if p.carry.coast:
                start,a,b = p.carry.coast
                p.carry.coast = start-1,a,b
                p.tick()
                self.assertEqual(p.pos(),b)
                self.assertGreater(b.x(),a.x())

    def test_area_editor(self):
        from workspace import AreaEditor
        fields = {k:QSlider() for k in AreaEditor.keys}
        for f in fields.values():
            f.setRange(0,100)
        w = AreaEditor(fields,QRect(-1600,0,1600,900))
        w.resize(350,148)
        r = w.bounds()
        QTest.mousePress(w,Qt.MouseButton.LeftButton,pos=r.bottomRight().toPoint())
        QTest.mouseRelease(w,Qt.MouseButton.LeftButton,pos=r.center().toPoint())
        self.assertEqual([f.value() for f in fields.values()],[50,50,100,100])
        self.assertFalse(w.grab().isNull())

    def test_version_backup(self):
        import archive,json,releases
        from pathlib import Path
        p = self.pet
        self.assertTrue(releases.newer("v1.10.0"))
        for tag in ("1.7.0","1.6.5","1.8.0-rc",None):
            self.assertFalse(releases.newer(tag))
        p.bond.seconds = 900
        p.bond.save()
        folder = Path(p.profile.path())
        self.assertTrue(releases.backup(p,folder))
        releases.backup(p,folder)
        files = list((folder/"backups").glob("*.json"))
        self.assertEqual(len(files),1)
        data = json.loads(files[0].read_bytes())
        archive.validate(data["journal"],{a for a,_,_ in p.bond.achievements()})
        self.assertEqual(data["journal"]["together"],900)
        self.assertFalse(data["options"]["updates"])

    def test_release_notifications_offline(self):
        from unittest.mock import Mock
        from PySide6.QtNetwork import QNetworkReply
        import releases
        p = self.pet
        p.update_manager = Mock()
        releases.check(p)
        p.update_manager.get.assert_not_called()
        p.options["updates"] = True
        p.quiet = True
        reply = p.update_manager.get.return_value
        reply.error.return_value = QNetworkReply.NetworkError.NoError
        reply.readAll.return_value = b'{"tag_name":"v9.9.9"}'
        releases.check(p)
        reply.finished.connect.call_args.args[0]()
        self.assertEqual(p.latest_version,"v9.9.9")
        self.assertIsNone(p.update_reply)
        releases.check(p)
        p.update_manager.get.assert_called_once()

    def test_scaled_second_monitor(self):
        from unittest.mock import Mock
        screen = Mock()
        screen.geometry.return_value = QRect(-2400,0,1600,900)
        screen.devicePixelRatio.return_value = 1.5
        with patch.object(QApplication,"screens",return_value=[screen,self.pet.screen()]):
            self.assertEqual(desktop.logical(QRect(-2100,150,900,450)),QRect(-2200,100,600,300))

    @unittest.skipUnless(sys.platform=="win32","Windows window geometry")
    def test_optional_perch_and_lag(self):
        p = self.pet
        area = p.screen().availableGeometry()
        p.move(area.center()-p.rect().center())
        p.move(p.x(),area.top()+20)
        y = p.geometry().bottom()+20
        rect = QRect(p.x(),y,p.width()+50,100)
        with patch.object(desktop,"native_rect",return_value=rect), patch.object(desktop,"logical",side_effect=lambda r:r), patch.object(desktop.user,"GetForegroundWindow",return_value=123):
            p.ledge = desktop.nearby_ledge(p,area)
            self.assertIsNotNone(p.ledge)
            start = p.y()
            desktop.follow(p)
            self.assertGreater(p.y(),start)
            p.options["reduce_motion"] = True
            desktop.follow(p)
            self.assertEqual(p.y(),y-p.height()+20+round(p.pet_size*.16))

    def test_expression_and_stage(self):
        p = self.pet
        now = time.monotonic()
        p.message,p.message_until = "你好呀",now+2
        for mood in ("困倦","好奇","无聊","闹别扭","满足"):
            p.bond.feeling,p.bond.mood_since,p.bond.until = mood,now-1,now+4
            for pose in ("stand","perch","kick_r"):
                p.pose = pose
                self.assertFalse(p.grab().isNull())
        for score,action,follow in ((20,"wink","wave"),(80,"stars","wish")):
            p.settings.setValue("interactions",score)
            p.secret_gesture()
            self.assertEqual(p.motion.action,action)
            self.assertEqual(p.motion.queue,[follow])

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

    def test_mood_keeps_open_eye_shape(self):
        from PySide6.QtGui import QPainter
        from PySide6.QtCore import QRectF
        p = self.pet
        p.options["reduce_motion"] = False
        start = p.bond.mood_since = time.monotonic()
        p.bond.until = start+60
        def render(pose,elapsed):
            result = p.frames[pose][0].copy()
            painter = QPainter(result)
            try:
                p.expression(painter,QRectF(result.rect()),start+elapsed,pose,0,None)
            finally:
                painter.end()
            return result.toImage()

        for pose in ("stand","perch","kick_r"):
            # Keep these samples inside both irises, away from cheek and brow layers.
            eyes = ((QRect(173,174,22,16),QRect(252,154,20,16)) if pose=="stand" else
                    (QRect(131,127,20,15),QRect(192,127,20,15)))
            original = p.frames[pose][0].toImage()
            for mood in ("满足","困倦","无聊","闹别扭","好奇"):
                p.bond.feeling = mood
                p.lids = 0.
                for elapsed in (1,12,30,55):
                    image = render(pose,elapsed)
                    for eye in eyes:
                        self.assertEqual(image.copy(eye),original.copy(eye),(pose,mood,elapsed))
            p.lids = 1.
            closed = render(pose,10)
            for eye in eyes:
                self.assertNotEqual(closed.copy(eye),original.copy(eye))

    def test_original_eyebrows(self):
        from PySide6.QtGui import QPainter, QPixmap
        from PySide6.QtCore import QRectF
        import suspension
        p=self.pet
        p.lids=0
        p.options["reduce_motion"]=True
        now=time.monotonic()
        p.bond.mood_since,p.bond.until=now-1,now+5
        for mood in ("好奇","闹别扭"):
            p.bond.feeling=mood
            for pose in ("stand","perch","kick_r"):
                sprite=p.frames[pose][0]
                result=sprite.copy()
                painter=QPainter(result)
                p.expression(painter,QRectF(result.rect()),now,pose,0,None)
                painter.end()
                # Reduced motion retains the original painted face with open eyes.
                self.assertEqual(result.toImage(),sprite.toImage(),(pose,mood))
        # Draw only the waist accessories and check both brow areas in sprite space.
        blank=QPixmap(340,505)
        blank.fill(Qt.GlobalColor.transparent)
        layer=QPixmap(600,700)
        layer.fill(Qt.GlobalColor.transparent)
        painter=QPainter(layer)
        inverse=suspension.waist(painter,blank,480,600,700,2,1,True,False)
        painter.end()
        transform=inverse.inverted()[0]
        image=layer.toImage()
        for box in (QRect(122,148,22,18),QRect(206,115,26,8)):
            for x in range(box.left(),box.right()+1):
                for y in range(box.top(),box.bottom()+1):
                    self.assertEqual(image.pixelColor(transform.map(QPoint(x,y))).alpha(),0)

    def test_waist_hanging(self):
        p=self.pet
        area=p.screen().availableGeometry()
        p.move(area.center().x()-p.width()//2,area.top())
        p.pin_top(area)
        p.hang_group.actions()[1].trigger()
        self.assertTrue(p.hanging)
        self.assertEqual(p.settings.value("hang_style",type=int),1)
        for size in (160,260,400):
            p.resize_pet(size)
            for age in (.35,.6,1.45,2.9,6):
                p.entered_edge=time.monotonic()-age
                p.tick()
                self.assertEqual(p.pose,"drowsy")
                p.grab()
                inverse,_=p.hit_map
                position=inverse.inverted()[0].map(QPoint(196,180))
                self.assertTrue(p.solid_at(position))
                self.assertFalse(p.solid_at(QPoint(3,3)))
                for point in [(162,22),(289,102),(225,470),(165,478)]:
                    self.assertTrue(p.rect().contains(inverse.inverted()[0].map(QPoint(*point))))
        p.hang_group.actions()[0].trigger()
        self.assertEqual(p.pose,"stretch")
        p.set_hang_style(1)
        p.options["reduce_motion"]=True
        p.grab()
        previous=p.hit_map[0]
        p.entered_edge-=1
        p.grab()
        self.assertEqual(p.hit_map[0],previous)
        QTest.mouseClick(p,Qt.MouseButton.LeftButton,pos=previous.inverted()[0].map(QPoint(196,180)))
        self.assertFalse(p.hanging)
        self.assertEqual(p.motion.sequence[0][0],"drowsy")
        p.motion.started-=3
        p.tick()
        self.assertEqual(p.pose,"stand")

    def test_waist_preview_and_save(self):
        p=self.pet
        p.pin_top(p.screen().availableGeometry())
        results=[]
        def inspect():
            d=self.app.activeModalWidget()
            try:
                tabs=d.findChild(QTabWidget)
                tabs.setCurrentIndex(0)
                field=next(c for c in tabs.widget(0).findChildren(QComboBox) if c.findText("腰绳悬挂")>=0)
                field.setCurrentIndex(1)
                buttons={b.text():b for b in d.findChildren(QPushButton)}
                buttons["预览悬挂样式"].click()
                page=tabs.currentWidget()
                results.extend([page.key,p.options["hang_style"]])
                page.start-=1
                QTest.qWait(100)
                buttons["保存设置"].click()
            finally:
                d.dirty=None
                if d.isVisible():
                    d.reject()
        QTimer.singleShot(60,inspect)
        p.open_panel()
        self.assertEqual(results,["hang",0])
        self.assertEqual(p.options["hang_style"],1)
        self.assertEqual(p.pose,"drowsy")
        self.assertTrue(p.hanging)
        p.interact("drag")
        self.assertFalse(p.hanging)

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
                from PySide6.QtGui import QAction
                buttons={a.text():a for a in dialog.findChildren(QAction)}
                name=next(e for e in dialog.findChildren(QLineEdit) if e.maxLength()==12)
                name.setText("星光")
                with patch.object(QFileDialog,"getSaveFileName",return_value=(str(file),"")):
                    buttons["导出设置"].trigger()
                import json
                legacy=json.loads(file.read_text(encoding="utf8"))
                legacy["options"]["weights"]=json.dumps({"write":3,"hair":2})
                file.write_text(json.dumps(legacy),encoding="utf8")
                name.clear()
                with patch.object(QFileDialog,"getOpenFileName",return_value=(str(file),"")), patch.object(
                        QMessageBox,"information"),patch.object(QMessageBox,"warning") as warning:
                    buttons["导入设置"].trigger()
                    results.append(name.text())
                    file.write_text('{"version":1,"options":{"fps":99999,"nickname":"no"}}')
                    buttons["导入设置"].trigger()
                    results.extend([warning.called,name.text()])
            finally:
                dialog.dirty=None
                dialog.reject()
        QTimer.singleShot(50,check)
        p.open_panel()
        self.assertEqual(results,["星光",True,"星光"])
        self.assertEqual(p.options["nickname"],"")

    def test_archive_roundtrip(self):
        import archive
        import json
        p = self.pet
        p.bond.remember("feed")
        p.options["favorites"] = "wave"
        p.bond.complete(25)
        p.check_awards()
        saved = json.loads(json.dumps(archive.collect(p)))
        p.bond.remember("pet")
        p.bond.complete(40)
        p.options["favorites"] = ""
        for invalid in ({"days/bad":"{}"},{"totalFocus":-1},{"unknown":True},{"favorites":"unknown"}):
            with self.assertRaises(ValueError):
                archive.restore(p,dict(saved,**invalid))
        self.assertEqual(p.bond.interactions,2)
        archive.restore(p,saved)
        self.assertEqual(p.bond.interactions,1)
        self.assertEqual(p.options["favorites"],"wave")
        self.assertEqual(p.bond.today(),(1,25))
        self.assertEqual(p.bond.log["actions"],{"feed":1})
        self.assertEqual(p.bond.total_focus,25)
        self.assertEqual(len(p.bond.achievements()),18)
        self.assertFalse(p.bond.awards())
        self.assertFalse(p.settings.contains("count/pet"))

    def test_archive_menu_and_ranking(self):
        from PySide6.QtGui import QAction
        from PySide6.QtWidgets import QFileDialog, QMessageBox
        from pathlib import Path
        p = self.pet
        path = p.profile.filePath("all.json")
        p.bond.remember("feed")
        p.bond.remember("wave")
        results=[]
        def inspect():
            d=self.app.activeModalWidget()
            try:
                actions={a.text():a for a in d.findChildren(QAction)}
                page=d.findChild(QTabWidget).widget(3)
                category=page.findChild(QComboBox)
                category.setCurrentText("最近播放")
                results.append(page.findChild(QListWidget).item(0).text())
                category.setCurrentIndex(0)
                results.append(page.findChild(QListWidget).item(0).text())
                with patch.object(QFileDialog,"getSaveFileName",return_value=(path,"")):
                    actions["完整备份"].trigger()
                results.append(Path(path).exists())
                p.bond.remember("pet")
                with patch.object(QFileDialog,"getOpenFileName",return_value=(path,"")), patch.object(
                        QMessageBox,"information"), patch.object(QMessageBox,"question",return_value=QMessageBox.StandardButton.Yes):
                    actions["仅恢复陪伴档案和收藏"].trigger()
                    results.append(d.dirty())
                    next(b for b in d.findChildren(QPushButton) if b.text()=="保存设置").click()
            finally:
                d.dirty=None
                if d.isVisible():
                    d.reject()
        QTimer.singleShot(60,inspect)
        p.open_panel(True)
        self.assertEqual(results,["挥手","摸摸头",True,True])
        self.assertEqual(p.bond.interactions,2)

    def test_presets_and_gallery(self):
        p = self.pet
        results = []
        def inspect():
            d = self.app.activeModalWidget()
            try:
                d.resize(670,460)
                tabs = d.findChild(QTabWidget)
                controls = {w.text():w for w in d.findChildren(QPushButton)}
                controls["学习"].click()
                results.append(d.dirty())
                tabs.setCurrentIndex(3)
                page = tabs.currentWidget()
                items = page.findChild(QListWidget)
                search = page.findChild(QLineEdit)
                search.setText("不存在")
                results.append(all(items.isRowHidden(i) for i in range(items.count())))
                search.setText("仰望流星")
                results.append(page.key)
                controls["暂停"].click()
                results.append(controls["暂停"].isChecked())
                controls["重播"].click()
                results.append(controls["暂停"].isChecked())
                results.append(d.size().toTuple())
                controls["保存设置"].click()
            finally:
                d.dirty=None
                if d.isVisible():
                    d.reject()
        QTimer.singleShot(80,inspect)
        p.open_panel()
        self.assertEqual(results,[True,True,"meteor",True,False,(670,460)])
        self.assertEqual(p.options["interval"],90)
        self.assertEqual(p.options["water"],45)

    def test_award_notifications_and_reset(self):
        p = self.pet
        p.bond.remember("pet")
        p.check_awards()
        self.assertIn("初次互动",p.pending_awards.popleft())
        p.check_awards()
        self.assertFalse(p.pending_awards)
        self.assertFalse(p.bind_all(dict(p.options,hotkey="A",feed_key="A")))
        p.dock()
        p.reset_position()
        self.assertFalse(p.docked or p.peek_side or p.hanging)
        self.assertEqual(p.motion.rest,"stand")
        self.assertTrue(p.screen().availableGeometry().contains(p.geometry()))

    def test_recovery_and_profiles(self):
        from companion import DEFAULTS
        import preferences_store as store
        p=self.pet
        defaults=dict(DEFAULTS,size=260)
        for fps in [30,32,42,48]:
            store.snapshot(p.settings,dict(defaults,fps=fps))
        p.settings.setValue("fps",999)
        p.settings.setValue("theme",99)
        p.settings.setValue("weights","broken")
        p.settings.setValue("met","bad")
        p.settings.setValue("restore/0","{")
        store.recover(p.settings,defaults)
        self.assertEqual(p.settings.value("fps",type=int),42)
        self.assertEqual(p.settings.value("theme",type=int),0)
        self.assertEqual(p.settings.value("weights"),"{}")
        self.assertFalse(p.settings.contains("restore/3"))
        with self.assertRaises(ValueError):
            store.validate(dict(defaults,area_left=85,area_right=40),defaults)

    def test_dashboard_and_color(self):
        from PySide6.QtWidgets import QScrollArea
        p=self.pet
        seen=[]
        def inspect():
            d=self.app.activeModalWidget()
            try:
                tabs=d.findChild(QTabWidget)
                seen.append(tabs.tabText(tabs.currentIndex()))
                d.resize(670,460)
                for i in range(tabs.count()):
                    tabs.setCurrentIndex(i)
                    self.app.processEvents()
                    page=tabs.currentWidget()
                    if isinstance(page,QScrollArea):
                        seen.append(page.horizontalScrollBar().maximum())
                appearance=tabs.widget(4).findChildren(QComboBox)
                for i in range(7):
                    appearance[0].setCurrentIndex(i)
                appearance[1].setCurrentIndex(4)
                next(b for b in d.findChildren(QPushButton) if b.text()=="保存设置").click()
            finally:
                d.dirty=None
                if d.isVisible():
                    d.reject()
        QTimer.singleShot(90,inspect)
        p.open_panel()
        self.assertEqual(seen[0],"陪伴首页")
        self.assertEqual(max(seen[1:]),0)
        self.assertEqual((p.options["theme"],p.options["accent"]),(6,4))
        from panel import colors
        self.assertEqual(colors(4,"#800040")[0],"#800040")

    def test_habits_and_dialogue(self):
        import habits
        from pathlib import Path
        p=self.pet
        self.assertEqual(habits.coordinates("39.93,116.42"),(39.9,116.4))
        with self.assertRaises(ValueError):
            habits.coordinates("nan,120")
        path=Path(p.profile.filePath("lines.json"))
        path.write_text('{"pet":["你好呀"]}',encoding="utf8")
        self.assertIn("你好呀",habits.load_lines(path,NAMES))
        p.dialogue.choose("feed",10,False,1)
        self.assertIn("蛋糕",p.dialogue.choose("pet",11,False,1))
        p.options["talk_gap"]=0
        self.assertFalse(p.dialogue.choose("pet",12,False,1))
        p.habits.completed(25)
        p.habits.completed(35)
        self.assertIn("30 分钟",p.habits.summary())
        with patch.object(p.habits,"request") as request:
            p.habits.update(time.monotonic())
            self.assertFalse(request.called)
        for t in (1,2,3):
            p.habits.react("pet",t)
        self.assertEqual(p.bond.mood(4),"害羞")

    def test_area_and_position(self):
        from workspace import area,clamp
        p=self.pet
        p.options.update(limit_area=True,area_left=20,area_right=80)
        bounds=area(p)
        self.assertEqual(clamp(bounds,QPoint(-4000,-4000),p.size()),bounds.topLeft())
        p.move(bounds.topLeft())
        p.workspace.save(True)
        p.resize_pet(260)
        self.assertTrue(p.workspace.go())
        self.assertEqual(p.pet_size,200)
        self.assertEqual(p.pos(),bounds.topLeft())
        p.on_battery=True
        self.assertTrue(p.efficient())
        p.options["battery_saver"]=False
        self.assertFalse(p.efficient())

    @unittest.skipUnless(sys.platform=="win32","Windows DPAPI")
    def test_protected_api_configuration(self):
        import archive,chat,json,secrets
        from PySide6.QtWidgets import QLabel
        from unittest.mock import Mock
        p = self.pet
        p.chat.network = Mock()
        sample = "sk-"+secrets.token_hex(16)
        def fill():
            d = self.app.activeModalWidget()
            e = d.findChild(QLineEdit)
            self.assertEqual(e.echoMode(),QLineEdit.EchoMode.Password)
            e.setText(sample)
            d.findChild(QComboBox).setCurrentIndex(1)
            next(b for b in d.findChildren(QPushButton) if b.text()=="测试连接").click()
            reply = p.chat.network.get.return_value
            reply.attribute.return_value = 200
            reply.bytesAvailable.return_value = 50
            reply.readAll.return_value = json.dumps({"data":[{"id":chat.MODELS[1]}]}).encode()
            reply.finished.connect.call_args.args[0]()
            self.assertTrue(any("连接成功" in lbl.text() for lbl in d.findChildren(QLabel)))
            next(b for b in d.findChildren(QPushButton) if b.text()=="保存对话配置").click()
        QTimer.singleShot(70,fill)
        self.assertTrue(chat.configure(p,p))
        self.assertEqual(chat.credential(p.settings),sample)
        self.assertEqual(p.chat.model(),chat.MODELS[1])
        self.assertNotIn(sample,p.settings.value(chat.SECRET))
        self.assertNotIn(chat.SECRET,archive.collect(p))
        self.assertNotIn(sample,json.dumps(p.options))
        chat.store_key(p.settings,"")
        self.assertEqual(chat.credential(p.settings),"")

    def test_chat_and_bubble(self):
        from unittest.mock import Mock
        from PySide6.QtNetwork import QNetworkReply,QNetworkRequest
        import chat,json
        p = self.pet
        p.message = "聊聊吗？"
        p.message_until = time.monotonic()+5
        p.grab()
        pos = p.bubble_box.center().toPoint()
        self.assertTrue(p.solid_at(pos))
        QTest.mouseClick(p,Qt.MouseButton.LeftButton,pos=pos)
        c = p.chat
        self.assertTrue(c.window.isVisible())
        c.network = Mock()
        c.entry.setText("sk-"+"x"*24)
        c.send()
        c.network.post.assert_not_called()
        with patch("chat.credential",return_value="test-only"):
            for i in range(8):
                c.entry.setText("第%d轮"%i)
                c.send()
                request,body = c.network.post.call_args.args
                self.assertEqual(request.url().toString(),chat.ENDPOINT)
                self.assertEqual(request.attribute(QNetworkRequest.Attribute.RedirectPolicyAttribute),
                                 QNetworkRequest.RedirectPolicy.ManualRedirectPolicy)
                self.assertNotIn(b"test-only",body)
                self.assertLessEqual(len(json.loads(body)["messages"]),14)
                reply = c.reply
                reply.attribute.return_value = 200
                reply.error.return_value = QNetworkReply.NetworkError.NoError
                reply.bytesAvailable.return_value = 50
                reply.readAll.return_value = json.dumps({"choices":[{"message":{"content":"一起去看星星！"}}]}).encode()
                reply.finished.connect.call_args.args[0]()
            self.assertEqual(len(c.history),12)
            self.assertEqual(p.message,"一起去看星星！")
            c.entry.setText("重试")
            c.send()
            c.reply.attribute.return_value = 401
            c.reply.finished.connect.call_args.args[0]()
            self.assertIn("密钥",c.status.text())
            self.assertEqual(c.entry.text(),"重试")
            c.send()
            c.window.close()
            self.assertIsNone(c.reply)
            c.clear()
            self.assertFalse(c.history)
            self.assertFalse(c.log.toPlainText())

    def test_voice_personalization(self):
        from voices import Voice,CUES
        p=self.pet
        p.options.update(voice=True,audio=True,voice_gap=0)
        v=p.sounds.voice
        count=p.bond.interactions
        with patch.object(v,"play",return_value=True),patch.object(v.sounds,"enabled",return_value=True):
            self.assertTrue(v.cue("focus",100))
            self.assertIsNone(v.cue("badge",110))
            self.assertIsNotNone(v.cue("badge",191))
            v.mute(25,True)
            self.assertIsNone(v.cue("focus",500))
            v.bind("focus",1,True)
            self.assertEqual(v.cue("focus",501)["name"],"问候")
            with self.assertRaises(ValueError):
                v.bind("focus",62,True)
            for i in [0,1,2,*range(5,16),25,1]:
                self.assertTrue(v.audition(i,25))
            v.toggle_favorite(25)
            v.bind("sleep",2,False)
            p.voice_menu.aboutToShow.emit()
            for name,expected in (("我的收藏",[25]),("最近听过",v.recent)):
                section=next(a.menu() for a in p.voice_menu.actions() if a.text()==name)
                section.aboutToShow.emit()
                self.assertEqual([a.data() for a in section.actions() if a.data() is not None],expected)
        saved=Voice(p.sounds)
        self.assertEqual(saved.favorites,[25])
        self.assertEqual(saved.muted,{25})
        self.assertEqual(saved.routes["sleep"],[])
        self.assertEqual(len(saved.recent),10)
        self.assertEqual(saved.recent[:2],[1,25])
        saved.restore_routes()
        saved.clear_recent()
        self.assertEqual({k:tuple(v) for k,v in saved.routes.items()},CUES)
        self.assertFalse(saved.recent)
        self.assertFalse(saved.muted)
        self.assertEqual(count,p.bond.interactions)

    def test_stream_chunks(self):
        from chat_stream import Answer
        import json
        stream=Answer()
        chunks=[{"role":"assistant"},{"reasoning_content":"private"},{"content":"晚安🌙"},{"content":"，明天见。"}]
        data=b": keep-alive\r\n"+b"".join(b"data: "+json.dumps({"choices":[{"delta":chunk}]},ensure_ascii=False).encode()+b"\r\n\r\n" for chunk in chunks)
        for byte in data:
            stream.feed(bytes([byte]))
        self.assertEqual(stream.text,"晚安🌙，明天见。")
        with self.assertRaises(ValueError):
            stream.result()
        stream.feed(b"data: [DONE]",True)
        self.assertEqual(stream.result(),stream.text)
        with self.assertRaises(ValueError):
            Answer().feed(b"A"*262145)

    def test_stream_rollback_and_retry(self):
        from unittest.mock import Mock
        from PySide6.QtNetwork import QNetworkReply
        from chat_memory import preferences
        import json
        p=self.pet
        c=p.chat
        c.open()
        c.network=Mock()
        c.preferences=preferences("晓星","耐心倾听",["周五练琴"])
        p.options["coords"]="12.3,45.6"
        c.entry.setText("今天有点累了")
        with patch("chat.credential",return_value="test-only"):
            for failure in ("drop","stop","timeout","limit","success"):
                reply=c.network.post.return_value=Mock()
                reply.attribute.return_value=200
                reply.error.return_value=QNetworkReply.NetworkError.NoError
                reply.bytesAvailable.return_value=50
                c.send()
                request,payload=c.network.post.call_args.args
                data=json.loads(payload)
                self.assertTrue(data["stream"])
                self.assertIn("周五练琴",data["messages"][0]["content"])
                self.assertNotIn(p.options["coords"],payload.decode())
                self.assertEqual(len(data["messages"]),2)
                reply.readAll.return_value=b'data: {"choices":[{"delta":{"content":"Hello"}}]}\n\n'
                reply.readyRead.connect.call_args.args[0]()
                self.assertIn("Hello",c.log.toPlainText())
                self.assertFalse(c.history)
                if failure=="timeout":
                    c.deadline.timeout.emit()
                elif failure=="stop":
                    c.send_button.click()
                else:
                    reply.readAll.return_value=b"data: [DONE]\n\n" if failure=="success" else b""
                    if failure=="limit":
                        reply.attribute.return_value=429
                    reply.finished.connect.call_args.args[0]()
                self.assertIsNone(c.reply)
                if failure!="success":
                    self.assertFalse(c.history)
                    self.assertEqual(c.log.toPlainText(),"")
                    self.assertTrue(c.entry.text())
                    if failure!="stop":
                        self.assertEqual(c.send_button.text(),"重试")
            self.assertEqual(len(c.history),2)
            self.assertEqual(c.log.toPlainText().count("Hello"),1)
            self.assertEqual(p.motion.action,"chin")
            c.clear()
            self.assertFalse(c.history)
            self.assertFalse(p.message)

    @unittest.skipUnless(sys.platform=="win32","Windows DPAPI")
    def test_preference_privacy(self):
        import archive,chat_memory as memory
        from chat import Chat
        p=self.pet
        data=memory.preferences("小星","耐心倾听",["周五练琴","周五练琴","喜欢看星星"])
        self.assertIsNone(memory.load(p.settings))
        self.assertEqual(len(data["notes"]),2)
        memory.save(p.settings,data)
        self.assertEqual(Chat(p).preferences,data)
        self.assertNotIn("周五练琴",p.settings.value(memory.KEY))
        self.assertNotIn(memory.KEY,archive.collect(p))
        data["notes"].pop()
        memory.save(p.settings,data)
        self.assertEqual(memory.load(p.settings)["notes"],["周五练琴"])
        memory.save(p.settings,None)
        self.assertFalse(p.settings.contains(memory.KEY))
        self.assertIsNone(Chat(p).preferences)
        with self.assertRaises(ValueError):
            memory.preferences(notes=["sk-"+"x"*20])

    def test_topics_and_notification_priority(self):
        p=self.pet
        now=time.monotonic()
        h=p.habits
        h.last_at=h.topic_since=p.chat.last_active=now-2000
        h.last_action="feed"
        self.assertFalse(h.topic(now,14))
        p.options["topics"]=1
        p.busy=True
        self.assertFalse(h.topic(now,14))
        p.busy=False
        self.assertIn("点心",h.topic(now,14))
        self.assertFalse(h.topic(now+60,14))
        self.assertNotIn("点心",h.topic(now+1900,14))
        v=p.sounds.voice
        v.preview=True
        v.current=1
        p.focus_notice=True
        p.chat.react("你好","你好呀！",now)
        self.assertTrue(v.preview)
        p.housekeeping()
        self.assertTrue(p.focus_notice)
        v.stop()
        p.housekeeping()
        self.assertTrue(p.focus_notice)
        p.chat.busy_until=0
        p.housekeeping()
        self.assertIn("专注结束",p.message)
        self.assertFalse(p.focus_notice)


    def test_voice_allowlist(self):
        from voices import CATALOG,FOLDER,CUES,levels
        from soundscape import NOTES,tone
        from pathlib import Path
        import wave
        self.assertEqual(set(CATALOG),{0,1,2,*range(5,35),*range(62,70)})
        for ids in CUES.values():
            self.assertTrue(all(CATALOG[i]["subtitle"] for i in ids))
        for i in CATALOG:
            if (FOLDER/f"{i}.wav").is_file():
                self.assertGreater(max(levels(i)),.1)
        p=self.pet
        for key in NOTES:
            with wave.open(str(tone(Path(p.profile.path()),key))) as stream:
                self.assertGreater(stream.getnframes(),1000)
        v=p.sounds.voice
        p.options.update(voice=True,audio=True)
        with patch.object(v.sounds,"enabled",return_value=True),patch.object(v,"play",return_value=True):
            self.assertIsNotNone(v.cue("wave",10))
            self.assertIsNone(v.cue("feed",11))
            for event in ("feed","pet","flick","share","photo","peek","chase","stepout","reconcile"):
                self.assertIsNone(v.cue(event,100))
            self.assertIsNotNone(v.cue("wish",100))
            p.options["voice"]=False
            self.assertIsNone(v.cue("wave",200))

    def test_voice_menu_and_context(self):
        from voices import CATALOG,AUTOMATIC
        p = self.pet
        self.assertEqual(AUTOMATIC,{1,2,24,25})
        self.assertIn(p.voice_menu.menuAction(),p.menu.actions())
        menu = p.voice_menu
        clips = [item for group in menu.actions() if group.menu() for item in group.menu().actions()]
        self.assertCountEqual([item.data() for item in clips],CATALOG.keys())
        v = p.sounds.voice
        p.options.update(audio=False,voice=False,voice_volume=36)
        with patch.object(v,"play",return_value=True) as play:
            for item in clips:
                self.assertEqual("★" in item.text(),item.data() in AUTOMATIC)
                item.trigger()
                play.assert_called_with(item.data(),36,True)
            self.assertEqual(play.call_count,len(CATALOG))
            self.assertIsNone(p.motion.action)
            p.quiet = True
            menu.aboutToShow.emit()
            self.assertFalse(any(a.isEnabled() for a in menu.actions() if a.menu()))
            self.assertFalse(v.audition(1,36))
            self.assertEqual(play.call_count,len(CATALOG))
        v.current = 1
        menu.aboutToShow.emit()
        stop = next(a for a in menu.actions() if a.text()=="停止播放")
        self.assertTrue(stop.isEnabled())
        stop.trigger()
        self.assertIsNone(v.current)

    def test_local_sound_buffers(self):
        from soundscape import ambience_file
        import wave
        from pathlib import Path
        p=self.pet
        self.assertFalse(p.sounds.enabled())
        for kind in (1,2):
            path=ambience_file(Path(p.profile.path()),kind)
            with wave.open(str(path),"rb") as stream:
                self.assertEqual(stream.getnframes(),8*22050)
                samples=stream.readframes(8*22050)
                self.assertTrue(any(samples))
                self.assertEqual(samples[:2]+samples[-2:],bytes(4))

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
from PySide6.QtCore import Qt
label.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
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
        self.assertLessEqual(sum(not a.isSeparator() and a.menu()!=p.voice_menu for a in p.menu.actions()),9)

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
