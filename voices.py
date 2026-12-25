"""Only reviewed Firefly clips are playable. No scanning of arbitrary files."""
import array
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import random
import time
import wave
from PySide6.QtCore import QObject, QUrl, Signal

ASSETS = Path(__file__).parent/"assets"
FOLDER = ASSETS/"voices"
CATALOG = {int(k):v for k,v in json.loads((ASSETS/"voices.json").read_text(encoding="utf8")).items()}
# Only these lines make sense without a battle, a mission or a squad.
CUES = {"wave":(1,), "wake":(1,), "sleep":(2,), "wish":(24,25),
        "stars":(24,), "meteor":(24,), "focus":(25,), "badge":(25,)}
AUTOMATIC = frozenset(i for clips in CUES.values() for i in clips)
GROUPS = (
    ("问候与日常", (0,1,2,5,6,7,8,9,10)),
    ("人物与见闻", tuple(range(11,22))),
    ("成长与心愿", (22,23,24,25)),
    ("队伍编成", tuple(range(26,35))),
    ("战斗与探索", tuple(range(62,70))),
)


EVENTS = {"wave":"问候与挥手","wake":"叫醒","sleep":"入睡","wish":"许愿",
          "stars":"收集星光","meteor":"看流星","focus":"专注结束","badge":"解锁成就"}


def read_ids(settings,key,allowed,default=()):
    value = settings.value("voice/"+key,None)
    if value is None:
        return list(default)
    if not isinstance(value,str):
        return list(default)
    return list(dict.fromkeys(int(i) for i in value.split() if i.isascii() and i.isdigit()
                              and len(i)<=3 and int(i) in allowed))


def add_voice_menu(menu,pet):
    """The desktop and tray share this menu. Manual playback never starts an action."""
    library = menu.addMenu("流萤语音")
    voice = pet.sounds.voice
    status = library.addAction("")
    status.setEnabled(False)
    pick = library.addAction("随机听一句日常")
    stop = library.addAction("停止播放")
    stop.triggered.connect(lambda:voice.stop("已停止"))
    library.addSeparator()
    sections = []
    def play(index):
        voice.audition(index,pet.options["voice_volume"])
    def random_daily():
        choices = [i for i in GROUPS[0][1] if i!=voice.latest]
        play(random.choice(choices))
    pick.triggered.connect(random_daily)
    favorite = library.addAction("")
    favorite.triggered.connect(lambda:voice.toggle_favorite(voice.latest))
    favorites = library.addMenu("我的收藏")
    recent = library.addMenu("最近听过")
    def populate(section,ids):
        section.clear()
        for index in ids:
            item = section.addAction(CATALOG[index]["name"])
            item.setData(index)
            item.triggered.connect(lambda checked=False,i=index:play(i))
        if section is recent:
            section.addSeparator()
            section.addAction("清空播放记录",voice.clear_recent)
    favorites.aboutToShow.connect(lambda:populate(favorites,voice.favorites))
    recent.aboutToShow.connect(lambda:populate(recent,voice.recent))
    library.addSeparator()
    tracks = {}
    for label,indices in GROUPS:
        section = library.addMenu(f"{label}  ·  {len(indices)}")
        sections.append(section)
        for index in indices:
            clip = CATALOG[index]
            name = clip["name"].removeprefix("队伍编成•")
            flag = "  ★" if index in voice.active_ids() else ""
            item = section.addAction(f'{name}{flag}\t{clip["seconds"]:.1f} 秒')
            tracks[index] = (item,name,clip["seconds"])
            item.setData(index)
            item.triggered.connect(lambda checked=False,i=index:play(i))

    def refresh():
        reason = voice.blocked(pet.options["voice_volume"])
        if not FOLDER.exists():
            reason = "缺少语音包，请先运行 voices.py"
        playing = voice.current
        favorites.setEnabled(bool(voice.favorites) and not reason)
        recent.setEnabled(bool(voice.recent) and not reason)
        last = voice.latest
        favorite.setVisible(last is not None)
        if last is not None:
            favorite.setText(("取消收藏" if last in voice.favorites else "收藏")+" · "+CATALOG[last]["name"])
        active = voice.active_ids()
        for index,(item,name,seconds) in tracks.items():
            flag = "  ★" if index in active else ""
            item.setText(f"{name}{flag}\t{seconds:.1f} 秒")
        status.setText(reason or ("正在播放 · "+CATALOG[playing]["name"] if playing is not None
                                  else "★ 可随互动播放，其余仅点播"))
        stop.setEnabled(playing is not None)
        for item in (pick,*sections):
            item.setEnabled(not reason)
    library.aboutToShow.connect(refresh)
    voice.status.connect(lambda *_:refresh() if library.isVisible() else None)
    return library


@lru_cache(maxsize=48)
def levels(index):
    path = FOLDER/f"{index}.wav"
    if hashlib.sha256(path.read_bytes()).hexdigest()!=CATALOG[index]["sha256"]:
        raise ValueError("Unrecognized voice")
    with wave.open(str(path)) as wav:
        # Peak envelope at 25 Hz. Silence closes the mouth.
        block = wav.getframerate()//25
        amplitudes = []
        while chunk:=wav.readframes(block):
            samples = array.array("h",chunk)
            peak = max(map(abs,samples[::6]),default=0)
            amplitudes.append(min(1,max(0,(peak-420)/10500))**.6)
        return amplitudes


class Voice(QObject):
    status = Signal(str)

    def __init__(self,sounds):
        super().__init__(sounds)
        self.sounds = sounds
        self.player = None
        self.settings = sounds.pet.settings
        self.favorites = read_ids(self.settings,"favorites",CATALOG)
        self.recent = read_ids(self.settings,"recent",CATALOG)[:10]
        self.latest = self.recent[0] if self.recent else None
        self.routes = {key:read_ids(self.settings,key,AUTOMATIC,ids) for key,ids in CUES.items()}
        self.muted = set(read_ids(self.settings,"muted",AUTOMATIC))
        self.last = None
        self.played = {}
        self.cooldown = 0
        self.current = None
        self.preview = False
        self.envelope = []

    def save_ids(self,key,ids):
        self.settings.setValue("voice/"+key," ".join(map(str,ids)))

    def active_ids(self):
        return {i for choices in self.routes.values() for i in choices} - self.muted

    def toggle_favorite(self,index):
        if index not in CATALOG:
            return
        if index in self.favorites:
            self.favorites.remove(index)
        else:
            self.favorites.insert(0,index)
        self.save_ids("favorites",self.favorites)
        self.settings.sync()

    def clear_recent(self):
        self.recent.clear()
        self.latest = None
        self.save_ids("recent",[])
        self.settings.sync()

    def bind(self,event,index,enabled):
        ids = self.routes[event]
        if index not in AUTOMATIC:
            raise ValueError("Manual-only clip")
        if enabled and index not in ids:
            ids.append(index)
        elif not enabled and index in ids:
            ids.remove(index)
        self.save_ids(event,ids)
        self.settings.sync()

    def mute(self,index,muted):
        if muted:
            self.muted.add(index)
            if self.current==index and not self.preview:
                self.stop()
        else:
            self.muted.discard(index)
        self.save_ids("muted",sorted(self.muted))
        self.settings.sync()

    def restore_routes(self):
        self.muted.clear()
        self.routes = {event:list(ids) for event,ids in CUES.items()}
        for key in (*CUES,"muted"):
            self.settings.remove("voice/"+key)
        self.settings.sync()

    def init_player(self):
        from PySide6.QtMultimedia import QMediaPlayer,QAudioOutput
        self.sounds.watch_devices()
        self.player = QMediaPlayer(self)
        self.output = QAudioOutput(self)
        self.player.setAudioOutput(self.output)
        self.player.errorOccurred.connect(lambda *_:self.stop("语音播放失败，请检查输出设备。"))
        self.player.mediaStatusChanged.connect(self.media_status)

    def media_status(self,status):
        if status==self.player.MediaStatus.EndOfMedia:
            self.stop("播放完毕")

    def stop(self,message=""):
        self.current = None
        self.preview = False
        if self.player:
            self.player.stop()
        self.status.emit(message)

    def play(self,index,volume,preview=False):
        if index not in CATALOG or not volume:
            return False
        try:
            envelope = levels(index)
        except (OSError,ValueError,EOFError,wave.Error):
            self.status.emit("录音缺失或校验失败，请重新获取语音包。")
            return False
        if not self.player:
            self.init_player()
        self.stop()
        self.current = index
        self.envelope = envelope
        self.preview = preview
        self.output.setVolume(volume/100)
        self.player.setSource(QUrl.fromLocalFile(str(FOLDER/f"{index}.wav")))
        self.player.play()
        if self.current is None:
            return False
        self.status.emit("正在播放 · "+CATALOG[index]["name"])
        return True

    def blocked(self,volume):
        p = self.sounds.pet
        if not p.isVisible():
            return "请先显示桌宠"
        if p.quiet or p.busy:
            return "请先退出安静或忙碌状态"
        if not volume:
            return "请先调高语音音量"
        return ""

    def remember(self,index,now):
        self.latest = index
        self.played[index] = now
        self.recent = [index]+[i for i in self.recent if i!=index][:9]
        self.save_ids("recent",self.recent)

    def audition(self,index,volume):
        reason = self.blocked(volume)
        if reason:
            self.status.emit(reason)
            return False
        if self.play(index,volume,True):
            self.remember(index,time.monotonic())
            return True
        return False

    def cue(self,event,now):
        p = self.sounds.pet
        if (event not in CUES or not self.sounds.enabled() or not p.options["voice"]
                or now<self.cooldown or self.current is not None or p.concentrating
                or event in p.dialogue.pack):
            return None
        choices = [i for i in self.routes[event] if i not in self.muted
                   and now-self.played.get(i,float("-inf"))>=90]
        if not choices:
            return None
        index = random.choice([i for i in choices if i!=self.last] or choices)
        if not self.play(index,p.options["voice_volume"]):
            return None
        self.last = index
        self.remember(index,now)
        clip = CATALOG[index]
        self.cooldown = now+clip["seconds"]+p.options["voice_gap"]
        return clip

    def mouth(self):
        if self.current is None:
            return None
        i = self.player.position()//40
        return self.envelope[i] if 0<=i<len(self.envelope) else 0.

    def sync(self):
        if self.current is None:
            return
        p = self.sounds.pet
        if self.preview:
            if not p.isVisible() or p.busy or p.quiet:
                self.stop()
        elif not self.sounds.enabled() or not p.options["voice"] or not p.options["voice_volume"] or p.concentrating:
            self.stop()
        else:
            self.output.setVolume(p.options["voice_volume"]/100)


def controls(pet,dialog,form,boxes,note):
    from PySide6.QtWidgets import QHBoxLayout,QPushButton,QComboBox,QSizePolicy
    from panel import Choice
    selector = Choice()
    selector.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
    selector.setMinimumContentsLength(10)
    selector.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Fixed)
    def refresh_labels():
        active = pet.sounds.voice.active_ids()
        for n,(i,row) in enumerate(CATALOG.items()):
            mode = "互动" if i in active else "仅点播"
            text = f'{row["name"]}  ·  {row["seconds"]:.1f} 秒  ·  {mode}'
            if n==selector.count():
                selector.addItem(text,i)
            else:
                selector.setItemText(n,text)
    refresh_labels()
    selector.setCurrentIndex(1)
    form.addRow("流萤语音库",selector)
    row = QHBoxLayout()
    form.addRow(row)
    play,stop = QPushButton("试听所选语音"),QPushButton("停止")
    favorite = QPushButton()
    row.addWidget(favorite)
    row.addWidget(play)
    row.addWidget(stop)
    message = note(form,f"共 {len(CATALOG)} 条中文录音。试听使用当前语音音量，独立于声音开关和夜间静音。")
    voice = pet.sounds.voice
    voice.status.connect(message.setText)
    def update_favorite():
        favorite.setText("取消收藏" if selector.currentData() in voice.favorites else "收藏")
    def toggle():
        voice.toggle_favorite(selector.currentData())
        update_favorite()
    selector.currentIndexChanged.connect(update_favorite)
    favorite.clicked.connect(toggle)
    update_favorite()
    manage = QPushButton("设置自动语音与触发场景")
    def manage_clips():
        manage_routes(dialog,voice)
        refresh_labels()
    manage.clicked.connect(manage_clips)
    form.addRow(manage)
    note(form,"收藏与场景修改立即保存。相同原声 90 秒内不会自动重复，手动点播不受限制。")
    def preview():
        voice.audition(selector.currentData(),boxes["voice_volume"].value())
    play.clicked.connect(preview)
    stop.clicked.connect(lambda:voice.stop("已停止"))
    dialog.finished.connect(lambda *_:voice.stop() if voice.preview else None)


def manage_routes(parent,voice):
    from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QLabel,QCheckBox,
                                   QPushButton,QGridLayout)
    d = QDialog(parent)
    d.setWindowTitle("流萤 · 自动语音")
    layout = QVBoxLayout(d)
    intro = QLabel("修改立即生效。可为每条日常录音勾选多个场景，未选中的场景保留文字和音效。队伍、战斗等录音始终只供点播。")
    intro.setWordWrap(True)
    layout.addWidget(intro)
    from panel import Choice
    selector = Choice()
    for i in sorted(AUTOMATIC):
        selector.addItem(CATALOG[i]["name"],i)
    layout.addWidget(selector)
    quote = QLabel()
    quote.setWordWrap(True)
    quote.setObjectName("tile")
    quote.setMargin(10)
    layout.addWidget(quote)
    enabled = QCheckBox("允许这条录音自动播放")
    layout.addWidget(enabled)
    grid = QGridLayout()
    layout.addLayout(grid)
    fields = {}
    for j,(event,name) in enumerate(EVENTS.items()):
        field = fields[event] = QCheckBox(name)
        grid.addWidget(field,j//2,j%2)
        field.clicked.connect(lambda on,e=event:voice.bind(e,selector.currentData(),on))
    def refresh():
        i = selector.currentData()
        quote.setText(CATALOG[i]["subtitle"])
        enabled.setChecked(i not in voice.muted)
        for event,field in fields.items():
            field.setEnabled(enabled.isChecked())
            field.setChecked(i in voice.routes[event])
    def change(on):
        voice.mute(selector.currentData(),not on)
        refresh()
    def reset():
        voice.restore_routes()
        refresh()
    enabled.clicked.connect(change)
    selector.currentIndexChanged.connect(refresh)
    buttons = QHBoxLayout()
    layout.addLayout(buttons)
    restore = QPushButton("全部恢复推荐")
    done = QPushButton("完成")
    done.setObjectName("primary")
    restore.clicked.connect(reset)
    done.clicked.connect(d.accept)
    buttons.addWidget(restore)
    buttons.addWidget(done)
    d.setMinimumWidth(360)
    refresh()
    d.exec()
    d.deleteLater()


def fetch():
    """For source installs only. No network access during normal playback."""
    from urllib.request import urlopen
    from concurrent.futures import ThreadPoolExecutor
    FOLDER.mkdir(exist_ok=True)
    def download(item):
        index,meta = item
        path = FOLDER/f"{index}.wav"
        if path.exists() and hashlib.sha256(path.read_bytes()).hexdigest()==meta["sha256"]:
            return
        if not meta["url"].startswith("https://act-upload.mihoyo.com/sr-wiki/"):
            raise ValueError(index)
        with urlopen(meta["url"],timeout=30) as response:
            data = response.read(4*1024*1024)
        if hashlib.sha256(data).hexdigest()!=meta["sha256"]:
            raise ValueError(index)
        tmp = path.with_suffix(".tmp")
        tmp.write_bytes(data)
        tmp.replace(path)
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(download,CATALOG.items()))


if __name__=="__main__":
    fetch()
    print(f"Verified {len(CATALOG)} clips.")
