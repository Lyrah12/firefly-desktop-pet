"""Short, context-aware lines. Keep the quiet moments between interactions."""
import random
import time


LINES = {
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
    "read": ("这一页，画的是哪颗星呢？","等你忙完，一起读吧。"),
    "write": ("今天也有值得记下的事。","让我想想，该从哪里写起呢？"),
    "heart": ("这颗心，收好哦。","猜猜我手里藏了什么？"),
    "music": ("这段旋律，像风吹过草地。","要分你一只耳机吗？"),
    "drink": ("一起喝一口吧。","嗯，刚刚好的温度。"),
    "share": ("这一半留给你。","这次换我请客！"),
    "stars": ("数到第三颗，就许个愿。","我接住了！"),
    "fireworks": ("快看，开花了！","夜空也热闹起来了。"),
    "cheer": ("加油，我在呢！","就差一点点了。"),
    "spy": ("诶，被发现了？","刚才没有偷看哦。"),
    "jealous": ("偶尔也看看我嘛。","这里还有一个人呢。"),
    "sad": ("可以陪我一会儿吗？","有一点点寂寞。"),
    "stepout": ("找到我啦。","那我出来了哦。"),
    "watch": ("时间过得真快。","别忘了歇一会儿。"),
    "yawn": ("好像有点困了……","你也要早点休息哦。"),
    "blush": ("别一直盯着我看啦。","让我缓一缓……"),
    "fireflies": ("跟着光走吧。","飞远一点，也没关系。"),
})


class Dialogue:
    def __init__(self):
        self.last = {}
        self.next_auto = 0.

    def choose(self, action, now, automatic, intensity):
        if not intensity or (automatic and (now < self.next_auto or random.random() > .22*intensity)):
            return ""
        if action == "wake":
            return "早安。睡得好吗？" if 5 <= time.localtime().tm_hour < 11 else "嗯……我醒了。"
        choices = LINES.get(action, ())
        if not choices:
            return ""
        line = random.choice([s for s in choices if s != self.last.get(action)] or choices)
        self.last[action] = line
        self.next_auto = now + 100
        return line
