"""Optional local context. Weather uses explicit coarse coordinates only."""
from datetime import datetime
import json
import time
from PySide6.QtCore import QUrl, QObject


def load_lines(path, names):
    if path.stat().st_size>131072:
        raise ValueError
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data,dict) or not data:
        raise ValueError
    for action,lines in data.items():
        if (action not in names or not isinstance(lines,list) or not 1<=len(lines)<=100
                or any(not isinstance(s,str) or not s.strip() or len(s)>36 or not s.isprintable() for s in lines)):
            raise ValueError
    return json.dumps(data,ensure_ascii=False)


class Habits(QObject):
    def __init__(self,pet):
        super().__init__(pet)
        self.pet = pet
        self.weather = ""
        self.next_request = 0
        self.last_action = ""
        self.last_at = self.started = time.monotonic()
        self.run = 0
        self.topic_since = self.started
        self.previous_topic = ""
        self.next_mood = self.started+80
        self.absent = 0
        self.pending = None
        self.last_saved = 0
        if pet.options["learn"]:
            s = pet.settings
            self.absent = max(0,int(time.time())-s.value("habits/seen",int(time.time()),type=int))
            self.increment("open")
            self.save()

    def increment(self,name):
        if self.pet.options["learn"]:
            key = f"habits/{name}{datetime.now().hour}"
            s = self.pet.settings
            s.setValue(key,s.value(key,0,type=int)+1)

    def save(self):
        if self.pet.options["learn"]:
            self.pet.settings.setValue("habits/seen",int(time.time()))
            self.last_saved = time.monotonic()

    def peak(self,name):
        s = self.pet.settings
        counts = [s.value(f"habits/{name}{i}",0,type=int) for i in range(24)]
        return counts.index(max(counts)) if max(counts)>=3 else None

    def summary(self):
        if not self.pet.options["learn"]:
            return "习惯记录已暂停"
        from panel import NAMES
        s = self.pet.settings
        times = self.peak("open")
        favorite = max(NAMES,key=lambda k:s.value("plays/"+k,0,type=int))
        parts = []
        if times is not None:
            parts.append(f"常在 {times} 点见面")
        if s.contains("plays/"+favorite):
            parts.append("常用互动 · "+NAMES[favorite])
        sessions = s.value("habits/sessions",0,type=int)
        if sessions:
            parts.append(f"平均专注 {s.value('habits/focus',0,type=int)//sessions} 分钟")
        return "    ·    ".join(parts) or "多陪伴几天，这里会显示你的习惯。"

    def completed(self,minutes):
        if self.pet.options["learn"]:
            s=self.pet.settings
            for key,n in [("habits/sessions",1),("habits/focus",minutes)]:
                s.setValue(key,s.value(key,0,type=int)+n)

    def react(self, action, now):
        self.increment("touch")
        self.run = self.run+1 if action==self.last_action and now-self.last_at<9 else 1
        self.last_action,self.last_at = action,now
        if action=="pet" and self.run>=3:
            self.feel("害羞",now,12)

    def feel(self,mood,now,duration):
        b=self.pet.bond
        b.feeling,b.mood_since,b.until=mood,now,now+duration

    def update(self,now):
        p = self.pet
        if now-self.last_saved>120:
            self.save()
        if p.options["weather"] and now>=self.next_request and self.pending is None:
            self.request(now)
        if now<self.next_mood or p.motion.action or p.bond.mood(now)!="平静" or p.motion.rest=="sleep":
            return
        self.next_mood=now+120
        hour=datetime.now().hour
        if p.concentrating or p.quiet or p.busy:
            self.feel("安心",now,75)
        elif p.options["routine"] and (hour>=23 or hour<5):
            self.feel("困倦",now,60)
        elif p.options["learn"] and self.peak("touch")==hour and now-self.last_at>180:
            self.feel("期待",now,55)
        elif now-self.last_at>600:
            self.feel("无聊",now,50)
        elif now-self.last_at>90:
            self.feel("安心",now,55)

    def topic(self,now,hour):
        p = self.pet
        interval = (0,1800,3600,7200)[p.options["topics"]]
        if (not interval or not p.options["bubbles"] or not p.options["talk_gap"]
                or not p.options["intensity"] or p.quiet or p.busy or p.concentrating
                or not p.isVisible() or p.dragging or p.hanging or p.peek_side or p.travel
                or p.motion.action or p.motion.rest=="sleep" or p.sounds.voice.current is not None
                or p.chat.reply is not None or (p.chat.window and p.chat.window.isVisible())
                or now<p.message_until+10 or now-self.last_at<300
                or now-max(self.topic_since,p.chat.last_active)<interval):
            return ""
        options = []
        action = self.last_action
        if p.options["learn"] and not action:
            action = p.settings.value("recent","")
        if action in ("pet","feed","photo","wish","stars","meteor","focus"):
            options.append({"pet":"今天有什么让你觉得温暖的小事吗？",
                            "feed":"如果能一起吃点心，你会选什么？",
                            "photo":"今天有想用相机留住的瞬间吗？",
                            "focus":"今天最想完成的那件事，进展如何？"
                            }.get(action,"如果今晚能看见流星，你想许什么愿？"))
        if hour<6 or hour>=22:
            options.append("睡前想聊一件今天的好事吗？")
        elif hour<12:
            options.append("今天想先做哪件事？我陪你。")
        elif hour<18:
            options.append("下午想喝点什么，歇一会儿吗？")
        else:
            options.append("忙完一天，有什么想和我分享的吗？")
        options.append("想一起计划一次小小的旅行吗？")
        self.previous_topic = next(t for t in options if t!=self.previous_topic)
        self.topic_since = now
        return self.previous_topic

    def request(self,now):
        from PySide6.QtNetwork import QNetworkAccessManager,QNetworkRequest
        self.next_request=now+3600
        self.weather=""
        if not hasattr(self,"network"):
            self.network=QNetworkAccessManager(self)
        coords = self.pet.options["coords"]
        lat,lon = coordinates(coords)
        url = f"https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}&current=temperature_2m,weather_code"
        req = QNetworkRequest(QUrl(url))
        req.setTransferTimeout(8000)
        reply=self.pending=self.network.get(req)
        def finish():
            try:
                if self.pet.options["weather"] and self.pet.options["coords"]==coords and reply.bytesAvailable()<65536:
                    current=json.loads(bytes(reply.readAll()))["current"]
                    code=int(current["weather_code"])
                    self.weather = ("出门记得带伞哦。" if code>=51 else "今天有些冷，记得添衣。" if float(current["temperature_2m"])<10 else "天空很晴朗呢。" if code==0 else "今天有云，适合一起散步。")
            except (ValueError,KeyError,TypeError,OverflowError,RecursionError):
                self.weather=""
            finally:
                reply.deleteLater()
                self.pending=None
        reply.finished.connect(finish)


def coordinates(text):
    lat,lon = map(float,text.replace("，",",").split(","))
    if not (-90<=lat<=90 and -180<=lon<=180):
        raise ValueError
    return round(lat,1),round(lon,1)

