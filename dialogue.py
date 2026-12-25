"""Short, context-aware lines. Keep the quiet moments between interactions."""
import random
import time


LINES = {
    "held": ("要带我去哪里呀？","这里能看见整个桌面呢。"),
    "tired": ("手有点酸了……放我下来吧。","还要在空中待多久呀？"),
    "flick": ("哇，慢一点！","差一点就飞走了！"),
    "perch": ("这扇窗边，刚好有个位置。","坐这里陪你一会儿。"),
    "doze": ("眼睛快睁不开了……","让我眯一小会儿。"),
    "pet": ("嗯……这样很舒服。", "头发有点乱了？", "那就，再陪我一会儿吧。"),
    "feed": ("橡木蛋糕卷！我最喜欢这个了。", "要不要一人一半？", "这次，我想慢慢吃。"),
    "full": ("这块留到明天，好吗？", "唔……真的吃不下了。"),
    "sulk": ("再戳的话，我可要躲开了。", "我也会不好意思的呀。"),
    "glow": ("看，它在我指尖停下了。", "嘘……别惊动它。"),
    "reconcile": ("其实……我没生气。", "好啦，那就说好了。"),
    "sneak": ("咦？你看见啦……", "我只尝了一小口。"),
    "palm": ("这一点光，送给你。", "把手伸过来，轻一点哦。"),
    "chase": ("它往那边飞去了！", "等等，还有一只……"),
    "photo": ("这一刻，我想留住。", "一起拍张照吧？"),
    "wish": ("如果还能再来这里……", "你许了什么愿？"),
    "meteor": ("刚才那颗，你看见了吗？", "来得及许愿吗？"),
    "wave": ("在这里！", "又见面啦。"),
    "sleep": ("晚安。明天见。", "我先睡一会儿……"),
    "transform": ("准备好了。", "就让我来吧。"),
}


LINES.update({
    "drink": ("一起喝一口吧。","嗯，刚刚好的温度。"),
    "share": ("这一半留给你。","这次换我请客！"),
    "stars": ("数到第三颗，就许个愿。","我接住了！"),
    "spy": ("诶，被发现了？","刚才没有偷看哦。"),
    "jealous": ("偶尔也看看我嘛。","这里还有一个人呢。"),
    "sad": ("可以陪我一会儿吗？","有一点点寂寞。"),
    "stepout": ("找到我啦。","那我出来了哦。"),
    "yawn": ("好像有点困了……","你也要早点休息哦。"),
    "blush": ("别一直盯着我看啦。","让我缓一缓……"),
    "fireflies": ("跟着光走吧。","飞远一点，也没关系。"),
})


from collections import deque
import json

LINES.update({
    "stretch":("肩膀也放松一下吧。","伸个懒腰，继续出发。"),
    "hair":("风把发梢吹乱了。","这样就整齐了吧？"),
    "nap":("就靠一小会儿。","一会儿记得叫醒我。"),
    "swing":("这里的风刚刚好。","慢一点也没关系。"),
    "sit":("在这里歇歇吧。","我坐在你旁边。"),
    "pout":("咦，怎么啦？","又被你发现了。"),
    "chin":("你在想什么呢？","我在听哦。"),
    "wink":("收到！","这是我们的小暗号。")
})


class Dialogue:
    def __init__(self, pet=None):
        self.pet = pet
        self.recent = deque(maxlen=8)
        self.cooldown = {}
        self.previous = ("",0)
        self.pack = {}
        if pet:
            self.pack = json.loads(pet.options["lines"])
        self.last = {}
        self.next_auto = 0.

    def choose(self, action, now, automatic, intensity):
        p = self.pet
        gap = p.options["talk_gap"] if p else 100
        prev, when = self.previous
        if not automatic:
            self.previous = action,now
        if not intensity or not gap or (automatic and (now<self.next_auto or random.random()>.22*intensity)):
            return ""
        if now<self.cooldown.get(action,0):
            return ""
        hour = time.localtime().tm_hour
        choices = list(self.pack.get(action,LINES.get(action,())))
        if action=="wake" and action not in self.pack:
            choices=["早安。睡得好吗？" if 5<=hour<11 else "嗯……我醒了。"]
        extra = []
        if p and action not in self.pack:
            mood = p.bond.mood(now)
            score = p.bond.level()[1]
            if now-when<14 and not automatic:
                reply = {("feed","pet"):"谢谢你的蛋糕，还有摸摸头。",("pet","feed"):"还有甜点？今天好幸福。",
                         ("photo","wave"):"刚才那张照片，你喜欢吗？",("wish","meteor"):"看，愿望飞上去了。"}.get((prev,action))
                if reply:
                    extra.append(reply)
            if action=="pet":
                if mood=="害羞":
                    extra.append("再摸下去，脸都要红了。")
                if score>=20:
                    choices.append("有你在就很安心。" if score<80 else "最喜欢和你一起的时光了。")
            if action in ("wave","glow","stretch","wish","photo"):
                if p.habits.weather:
                    choices.append(p.habits.weather)
                choices.append(("春天的风好轻。","夏夜适合看萤火虫。","秋天的叶子像星星。","冬天记得保暖哦。")[(time.localtime().tm_mon%12)//3])
                if hour>=23 or hour<5:
                    choices.append("夜深了，早点休息吧。")
        if not choices and not extra:
            return ""
        candidates = [s for s in extra if s not in self.recent] or [s for s in choices if s not in self.recent]
        if not candidates and automatic:
            return ""
        line=random.choice(candidates or [s for s in choices if s!=self.last.get(action)] or choices or extra)
        self.recent.append(line)
        self.last[action]=line
        self.cooldown[action]=now+(.75 if not automatic else gap*1.5)
        self.next_auto=now+gap
        return line
