"""Companion state, stored in the same per-user settings as the window."""
from datetime import date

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

    def record(self, now, visible):
        if visible:
            self.seconds += min(2, max(0, now-self.last))
        self.last = now
        if now-self.saved >= 30:
            self.save()
            self.saved = now

    def save(self):
        self.settings.setValue("together", int(self.seconds))

    def mood(self, now):
        return self.feeling if now < self.until else "平静"

    def respond(self, action, now):
        if action == "pet" and self.mood(now) == "闹别扭":
            action = "reconcile"
        if action == "wake":
            self.until = now
        for mood, actions in MOODS.items():
            if action in actions.split():
                self.feeling = mood
                self.until = now + (16 if mood == "闹别扭" else 32)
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
