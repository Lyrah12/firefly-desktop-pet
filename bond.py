"""Companion state, stored in the same per-user settings as the window."""
from datetime import date, timedelta
import json

MOODS = {
    "开心": "pet wave swing reconcile release chase",
    "害羞": "hair sneak",
    "好奇": "photo glow palm peek",
    "无聊": "chin",
    "困倦": "doze sleep",
    "满足": "feed full",
    "闹别扭": "pout sulk",
}
UNLOCKS = {1800: ("palm", "现在想把这点光送给你。"),
           7200: ("meteor", "今晚一起看流星吧。"),
           18000: ("transform", "准备好了吗？点火！")}


class Bond:
    def __init__(self, settings, now):
        self.settings = settings
        self.first = settings.value("met", date.today().isoformat())
        settings.setValue("met", self.first)
        self.seconds = settings.value("together", 0, type=int)
        self.last = self.saved = now
        self.feeling, self.until = "平静", now
        self.day = date.today()
        self.log = self.history(self.day)
        self.mood_since = now
        self.total_focus = settings.value("totalFocus",settings.value("minutes",0,type=int),type=int)

    def record(self, now, visible):
        if visible:
            delta = min(2,max(0,now-self.last))
            self.seconds += delta
            self.rollover()
            self.log["seconds"] += delta
        self.last = now
        if now-self.saved >= 30:
            self.save()
            self.saved = now

    def history(self, day):
        raw = self.settings.value("days/"+day.isoformat(),"")
        if raw:
            try:
                entry = json.loads(raw)
                if (type(entry["seconds"]) in (int,float) and type(entry["minutes"]) is int
                        and isinstance(entry["actions"],dict)):
                    return entry
            except (TypeError,KeyError,ValueError):
                pass
        return {"seconds":0, "actions":{}, "minutes":0}

    def rollover(self):
        if date.today() != self.day:
            self.save()
            self.day = date.today()
            self.log = self.history(self.day)

    def records(self):
        self.rollover()
        self.settings.beginGroup("days")
        stamps = self.settings.childKeys()
        self.settings.endGroup()
        records = {}
        for stamp in stamps:
            try:
                day = date.fromisoformat(stamp)
            except ValueError:
                continue
            records[day] = self.history(day)
        records[self.day] = self.log
        return records

    def achievements(self):
        if getattr(self, "_streak_day", None) != self.day:
            self._streak_day = self.day
            streak = self._best = 0
            last = None
            for day, entry in sorted(self.records().items()):
                if day >= self.day or not any(entry.values()):
                    continue
                streak = streak+1 if last and day-last == timedelta(days=1) else 1
                last = day
                self._best = max(self._best, streak)
            self._yesterday = streak if last == self.day-timedelta(days=1) else 0
        best = max(self._best, self._yesterday+int(any(self.log.values())))
        count = lambda key: self.settings.value("count/"+key,0,type=int)
        minutes = int(self.seconds//60)
        score = self.level()[1]
        return [("第一块蛋糕",count("feed"),1), ("摸头达人",count("pet"),100),
                ("连续陪伴七天",best,7), ("专注一百小时",self.total_focus,6000),
                ("初次互动",self.interactions,1), ("心有默契",self.interactions,50),
                ("长久相伴",self.interactions,500), ("甜点时光",count("feed"),10),
                ("掌心微光",minutes,30), ("流星之约",minutes,120),
                ("点火时刻",minutes,300), ("百小时陪伴",minutes,6000),
                ("第一次专注",self.total_focus,1), ("沉浸一小时",self.total_focus,60),
                ("渐渐熟悉",score,20), ("彼此知己",score,80),
                ("连续陪伴三天",best,3), ("连续陪伴三十天",best,30)]

    def awards(self):
        # Older installations have totals but no exact unlock timestamps.
        fresh = []
        for title, value, goal in self.achievements():
            key = "awards/"+title
            if value >= goal and not self.settings.contains(key):
                self.settings.setValue(key, date.today().isoformat())
                fresh.append(title)
        return fresh

    def save(self):
        self.settings.setValue("days/"+self.day.isoformat(),json.dumps(self.log))
        self.settings.setValue("together", int(self.seconds))

    def mood(self, now):
        return self.feeling if now < self.until else "平静"

    def respond(self, action, now):
        if action == "pet" and self.mood(now) == "闹别扭":
            action = "reconcile"
        if action == "wake":
            self.until = now
        if self.mood(now)=="闹别扭" and action not in ("reconcile","feed","sleep","wake"):
            return action
        if action in ("jealous","sad"):
            self.feeling,self.until,self.mood_since = "闹别扭",now+48,now
        for mood, actions in MOODS.items():
            if action in actions.split():
                self.feeling = mood
                self.mood_since = now
                self.until = now + (48 if mood == "闹别扭" else 32)
        return action

    def occasion(self, today, birthday):
        stamp = today.isoformat()
        if self.settings.value("greeted") == stamp:
            return ""
        day = stamp[5:]
        line = {"01-01": "新年快乐！一起去看新的风景吧。",
                "12-25": "圣诞快乐！送你一颗小星星。",
                "12-31": "今年的最后一天，也想和你一起度过。"}.get(day, "")
        if day == self.first[5:] and stamp != self.first:
            line = "今天是我们相遇的纪念日！"
        days = (today-date.fromisoformat(self.first)).days+1
        if days in (7,30,100,365):
            line = f"今天是相遇的第 {days} 天，谢谢你一直在。"
        if birthday == day:
            line = "生日快乐！许个愿吧。"
        if line:
            self.settings.setValue("greeted", stamp)
        return line

    def milestone(self):
        for seconds, (action, line) in UNLOCKS.items():
            if self.seconds >= seconds and not self.settings.value("gift/"+action, False, type=bool):
                self.settings.setValue("gift/"+action, True)
                return action, line
        return None

    @property
    def interactions(self):
        return self.settings.value("interactions", 0, type=int)

    def remember(self, action):
        self.rollover()
        counts = self.log["actions"]
        counts[action] = counts.get(action,0)+1
        self.settings.setValue("interactions", self.interactions + 1)
        self.settings.setValue("recent", action)
        self.track_play(action)
        if action in ("pet", "feed"):
            self.settings.setValue("count/" + action, self.settings.value("count/" + action, 0, type=int)+1)

    def track_play(self,action):
        serial = self.settings.value("playSerial",self.interactions,type=int)+1
        self.settings.setValue("playSerial",serial)
        self.settings.setValue("last/"+action,serial)
        self.settings.setValue("plays/"+action,self.settings.value("plays/"+action,0,type=int)+1)

    def level(self):
        score = self.interactions + int(self.seconds // 600)
        return ("初见" if score < 20 else "熟悉" if score < 80 else "知己", score)

    def today(self):
        if self.settings.value("focusDay") != date.today().isoformat():
            return 0, 0
        return tuple(self.settings.value(k, 0, type=int) for k in ("sessions", "minutes"))

    def complete(self, minutes):
        self.rollover()
        self.log["minutes"] += minutes
        self.total_focus += minutes
        self.settings.setValue("totalFocus",self.total_focus)
        self.save()
        count, total = self.today()
        self.settings.setValue("focusDay", date.today().isoformat())
        self.settings.setValue("sessions", count+1)
        self.settings.setValue("minutes", total+minutes)
        self.settings.setValue("recent", "focus")

    def greeting(self, hour):
        stamp = date.today().isoformat()
        if self.settings.value("hello") == stamp:
            return ""
        self.settings.setValue("hello", stamp)
        prefix = "早安" if hour < 11 else "下午好" if hour < 18 else "晚上好"
        memory = {"feed": "还记得上次的蛋糕卷吗？", "pet": "今天也想摸摸头吗？",
                  "focus": "今天也一起加油吧！"}
        return prefix+"，"+memory.get(self.settings.value("recent"), "今天也请多关照。")
