"""Only reviewed Firefly clips are playable. No scanning of arbitrary files."""
import array
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import random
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
        choices = [i for i in GROUPS[0][1] if i!=voice.last_manual]
        play(random.choice(choices))
    pick.triggered.connect(random_daily)
    for label,indices in GROUPS:
        section = library.addMenu(f"{label}  ·  {len(indices)}")
        sections.append(section)
        for index in indices:
            clip = CATALOG[index]
            name = clip["name"].removeprefix("队伍编成•")
            flag = "  ★" if index in AUTOMATIC else ""
            item = section.addAction(f'{name}{flag}\t{clip["seconds"]:.1f} 秒')
            item.setData(index)
            item.triggered.connect(lambda checked=False,i=index:play(i))

    def refresh():
        reason = voice.blocked(pet.options["voice_volume"])
        if not FOLDER.exists():
            reason = "缺少语音包，请先运行 voices.py"
        playing = voice.current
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
        self.last = self.last_manual = None
        self.cooldown = 0
        self.current = None
        self.preview = False
        self.envelope = []

    def init_player(self):
        from PySide6.QtMultimedia import QMediaPlayer,QAudioOutput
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

    def audition(self,index,volume):
        reason = self.blocked(volume)
        if reason:
            self.status.emit(reason)
            return False
        if self.play(index,volume,True):
            self.last_manual = index
            return True
        return False

    def cue(self,event,now):
        p = self.sounds.pet
        if (event not in CUES or not self.sounds.enabled() or not p.options["voice"]
                or now<self.cooldown or self.current is not None or p.concentrating
                or event in p.dialogue.pack):
            return None
        choices = CUES[event]
        index = random.choice([i for i in choices if i!=self.last] or choices)
        if not self.play(index,p.options["voice_volume"]):
            return None
        self.last = index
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
    selector = QComboBox()
    selector.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
    selector.setMinimumContentsLength(10)
    selector.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Fixed)
    for i,row in CATALOG.items():
        mode = "互动" if i in AUTOMATIC else "仅点播"
        selector.addItem(f'{row["name"]}  ·  {row["seconds"]:.1f} 秒  ·  {mode}',i)
    selector.setCurrentIndex(1)
    form.addRow("流萤语音库",selector)
    row = QHBoxLayout()
    form.addRow(row)
    play,stop = QPushButton("试听所选语音"),QPushButton("停止")
    row.addWidget(play)
    row.addWidget(stop)
    message = note(form,f"共 {len(CATALOG)} 条中文录音。试听使用当前语音音量，独立于声音开关和夜间静音。")
    voice = pet.sounds.voice
    voice.status.connect(message.setText)
    def preview():
        voice.audition(selector.currentData(),boxes["voice_volume"].value())
    play.clicked.connect(preview)
    stop.clicked.connect(lambda:voice.stop("已停止"))
    dialog.finished.connect(lambda *_:voice.stop() if voice.preview else None)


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
