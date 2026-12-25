"""Local event WAVs and optional continuous ambience. Never touch system volume."""
import os
import sys
import time
from pathlib import Path
from PySide6.QtCore import QUrl, QStandardPaths, QObject

EVENTS={"menu":"Windows Navigation Start","touch":"Windows Menu Command","feed":"Windows Pop-up Blocked",
        "star":"Windows Notify Messaging","badge":"chimes","focus":"Windows Notify Calendar"}


def media_dir():
    return Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation))/"sounds"


def ambience_file(folder,kind):
    # Generate a periodic noise buffer on demand. The phase envelopes close at both ends.
    import math, random, wave, array
    path=folder/f"ambience-{kind}.wav"
    if path.exists() and path.stat().st_size==352844:
        return path
    folder.mkdir(parents=True,exist_ok=True)
    samples=array.array("h")
    rng=random.Random(47)
    for i in range(22050*8):
        t=i/22050
        if kind==2:
            v=rng.uniform(-6000,6000)
        else:
            v=sum(1350*math.sin(math.tau*f*t)*(.5+.5*math.cos(math.tau*t/8+j*2))**8
                  for j,f in enumerate((659.25,988,1318.5,784)))
        samples.append(round(v*min(1,i/120,(176399-i)/120)))
    tmp=path.with_suffix(".tmp")
    with wave.open(str(tmp),"wb") as w:
        w.setparams((1,2,22050,0,"NONE",""))
        w.writeframes(samples.tobytes())
    tmp.replace(path)
    return path


class Sounds(QObject):
    def __init__(self,pet):
        super().__init__(pet)
        self.pet=pet
        self.effects={}
        self.active=0
        self.last=0

    def enabled(self):
        p=self.pet
        hour=time.localtime().tm_hour
        return (p.options["audio"] and not p.quiet and not p.busy and p.isVisible()
                and not (p.options["mute_night"] and (hour>=22 or hour<7)) and "--smoke-test" not in sys.argv)

    def effect(self,key,path):
        if key not in self.effects:
            from PySide6.QtMultimedia import QSoundEffect
            obj=QSoundEffect(self)
            obj.setSource(QUrl.fromLocalFile(str(path)))
            self.effects[key]=obj
        return self.effects[key]

    def play(self,key):
        if not self.enabled() or not self.pet.options["volume"] or time.monotonic()-self.last<.12:
            return
        path=media_dir()/(key+".wav")
        if not path.is_file():
            path=Path(os.environ.get("WINDIR","C:/Windows"))/"Media"/(EVENTS[key]+".wav")
        if path.is_file():
            obj=self.effect(key,path)
            obj.setVolume(self.pet.options["volume"]/100)
            obj.play()
            self.last=time.monotonic()

    def sync(self):
        p=self.pet
        enabled=self.enabled()
        kind=p.options["ambience"] if enabled and p.options["ambient_volume"] else 0
        if not enabled:
            for obj in self.effects.values():
                if obj.isPlaying():
                    obj.stop()
        if self.active and self.active!=kind:
            self.effects[self.active].stop()
            self.active=0
        if kind:
            try:
                path=Path(__file__).parent/"assets"/f"ambience-{kind}.wav"
                if kind in self.effects:
                    obj=self.effects[kind]
                else:
                    obj=self.effect(kind,path if path.is_file() else ambience_file(media_dir(),kind))
            except OSError:
                return
            obj.setVolume(p.options["ambient_volume"]/100)
            if self.active!=kind:
                obj.setLoopCount(-2)
                obj.play()
                self.active=kind

