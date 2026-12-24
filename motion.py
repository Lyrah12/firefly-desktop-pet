"""Pose sequences timed in seconds. Feet share a common local baseline."""
from pathlib import Path
from PySide6.QtGui import QPixmap

ROOT = Path(__file__).parent / "assets/concepts"

# Left, top, right, bottom, horizontal pivot, ground, nominal scale.
ATLAS = {
    "gestures": {
        "fold": (55,0,335,341,214,334,1.46),
        "chest": (439,0,719,341,597,334,1.46),
        "greet": (815,0,1110,341,978,334,1.46),
        "brush": (1200,0,1480,341,1364,334,1.46),
        "camera_low": (55,342,335,687,214,673,1.46),
        "camera_up": (439,342,719,687,597,673,1.46),
        "quarter": (815,342,1110,687,950,673,1.46),
        "profile": (1200,342,1500,687,1314,673,1.46),
        "accept": (40,690,347,1020,210,1004,1.45),
        "taste": (424,690,731,1020,594,1004,1.45),
        "savor": (808,690,1115,1020,978,1004,1.45),
    },
    "special": {
        "cupped": (45,0,348,340,218,331,1.50),
        "spark": (409,0,728,340,589,331,1.50),
        "release": (769,0,1149,340,962,331,1.48),
        "armor": (1154,0,1536,340,1337,331,1.48),
        "turn": (61,343,355,680,192,670,1.48),
        "shy": (428,343,726,680,587,670,1.48),
        "hidecake": (789,343,1100,680,958,670,1.48),
        "caught": (1178,343,1500,680,1347,670,1.48),
        "chin": (395,688,767,1000,577,950,1.38),
        "peek": (840,685,1086,1020,958,1000,1.38),
        "sky": (1153,682,1515,1024,1373,1012,1.33),
    },
    "between": {
        "lower": (70, 0, 435, 510, 266, 493, 1),
        "squat": (556, 30, 935, 505, 763, 481, 1),
        "side": (1040, 35, 1475, 500, 1260, 472, 1),
        "lean": (0, 565, 495, 1000, 246, 972, 1),
        "drowsy": (570, 510, 910, 1015, 762, 1000, 1),
        "nuzzle": (1070, 510, 1470, 1015, 1276, 1000, 1),
    },
    "life": {
        "perch": (35, 0, 350, 340, 208, 333, 1.33),
        "kick_l": (419, 0, 734, 340, 592, 333, 1.33),
        "kick_r": (803, 0, 1118, 340, 976, 333, 1.33),
        "glow": (1187, 0, 1536, 340, 1360, 333, 1.33),
        "wave": (35, 342, 370, 678, 204, 667, 1.47),
        "hair": (419, 342, 734, 678, 588, 667, 1.47),
        "pout": (803, 342, 1118, 678, 960, 667, 1.47),
        "back": (1187, 342, 1536, 678, 1350, 667, 1.47),
        "photo": (20, 680, 370, 1024, 205, 1011, 1.47),
        "full": (803, 680, 1118, 1024, 972, 1011, 1.47),
        "wish": (1187, 680, 1536, 1024, 1357, 1011, 1.47),
    },
    "poses": {
        "stand": (70, 0, 440, 510, 265, 495, 1),
        "happy": (540, 0, 920, 510, 720, 495, 1),
        "offer": (1030, 20, 1440, 510, 1250, 495, 1),
        "stride": (45, 514, 480, 1000, 240, 978, 1),
        "stretch": (540, 512, 910, 1010, 735, 990, 1),
        "sleep": (944, 600, 1536, 970, 1240, 944, .96),
    },
    "motion": {
        "bend": (70, 20, 450, 505, 270, 490, 1),
        "drag": (555, 0, 975, 480, 765, 462, 1),
        "rub": (1090, 0, 1460, 510, 1280, 490, 1),
        "pass1": (60, 515, 490, 1010, 245, 990, 1),
        "leap": (550, 515, 1000, 980, 750, 945, 1),
        "pass2": (1070, 515, 1510, 1010, 1260, 990, 1),
    },
    "snack": {
        "take": (55, 0, 450, 500, 265, 481, .95),
        "bite": (535, 0, 930, 500, 745, 478, .95),
        "chew": (1030, 0, 1450, 500, 1250, 481, .95),
        "kneel": (60, 520, 450, 1020, 265, 1000, .95),
        "blink": (560, 510, 925, 1010, 756, 996, 1),
        "rise": (972, 590, 1536, 978, 1260, 957, .96),
    },
    "firefly-interactions-v1": {
        "sit": (0, 0, 653, 793, 330, 773, .60),
        "smile": (660, 0, 1315, 793, 990, 773, .60),
    },
}


def load_frames():
    frames = {}
    for name, cells in ATLAS.items():
        path = ROOT / (name + ".png")
        atlas = QPixmap(str(path))
        if atlas.isNull() or not atlas.hasAlphaChannel():
            raise RuntimeError(f"需要透明动作图：{path}")
        for pose, (x, y, r, b, cx, ground, zoom) in cells.items():
            frames[pose] = (atlas.copy(x, y, r-x, b-y), cx-x, ground-y, zoom)
    return frames


RUN = [("pass1", .105), ("stride", .105), ("pass2", .105), ("leap", .105)]
SEQUENCES = {
    "lift": [("drag", 1.2), ("bend", .25)],
    "palm": [("cupped", .72), ("spark", 1.05), ("release", 1.45), ("wish", .74)],
    "meteor": [("perch", .42), ("sky", 3.35), ("kick_l", .35)],
    "sneak": [("quarter", .17), ("turn", .42), ("hidecake", .84), ("caught", 1.35), ("shy", .94), ("fold", .2)],
    "transform": [("cupped", .44), ("spark", .52), ("armor", 1.72), ("release", .64), ("blink", .14)],
    "reconcile": [("turn", .56), ("quarter", .16), ("shy", .75), ("nuzzle", 1.15), ("blink", .14)],
    "peek": [("peek", 2.7)],
    "chin": [("perch", .2), ("chin", 3.25), ("perch", .32)],
    "chase": [("bend", .18)] + RUN * 4 + [("bend", .17), ("spark", 1.23), ("release", .92)],
    "perch": [("lower", .12), ("bend", .16), ("perch", .28)],
    "doze": [("drowsy", 1.4), ("blink", .54), ("rub", .81), ("blink", .13)],
    "swing": [("perch", .23), ("kick_l", .39), ("perch", .23), ("kick_r", .39)] * 2,
    "glow": [("perch", .8), ("glow", 3.4), ("kick_l", .48)],
    "wave": [("chest", .18), ("greet", .24), ("wave", .81), ("greet", .36), ("chest", .22)],
    "hair": [("chest", .15), ("brush", .26), ("hair", .94), ("brush", .22), ("blink", .12)],
    "pout": [("pout", 1.56)],
    "sulk": [("pout", .48), ("quarter", .12), ("profile", .16), ("back", 1.58), ("turn", .82), ("quarter", .2), ("fold", .3)],
    "photo": [("fold", .2), ("camera_low", .46), ("camera_up", .25), ("photo", 1.32),
              ("camera_up", .32), ("camera_low", .73), ("fold", .22)],
    "wish": [("wish", 3.8), ("blink", .19)],
    "full": [("full", 2.1), ("rub", .55)],
    "pet": [("stand", .08), ("blink", .16), ("happy", .87), ("nuzzle", .46), ("blink", .14)],
    "sit_pet": [("smile", 1.45)],
    "feed": [("bend", .18), ("accept", .19), ("take", .49), ("taste", .17), ("bite", .42),
             ("chew", 1.12), ("savor", .62), ("kneel", .45), ("bend", .19)],
    "stretch": [("rub", .72), ("blink", .18), ("stretch", 1.26), ("rub", .47)],
    "sleep": [("drowsy", .73), ("rub", .86), ("bend", .18), ("squat", .14),
              ("side", .42), ("lean", .45), ("rise", .68)],
    "wake": [("rise", .58), ("lean", .34), ("side", .26), ("squat", .16), ("bend", .15), ("rub", .54)],
    "sit": [("lower", .13), ("bend", .16), ("squat", .13), ("side", .19)],
    "stand": [("side", .14), ("squat", .13), ("bend", .16), ("lower", .12)],
    "land": [("bend", .26)],
    "run": [("bend", .18)] + RUN * 4 + [("bend", .19)],
}


# Gallery title, action description, and timed poses from the shipped atlases.
EXTRAS = {
    "yawn": ("打哈欠","夜深了",[("drowsy",.8),("stretch",1.1),("rub",.52),("blink",.2)]),
    "eyes": ("揉眼睛","揉掉睡意",[("blink",.24),("rub",.72),("drowsy",.38),("rub",.64),("blink",.19)]),
    "comb": ("梳头发","整理发梢",[("fold",.3),("brush",.4),("hair",.72),("brush",.35),("hair",.63),("chest",.3)]),
    "dress": ("整理裙摆","转身整理",[("lower",.38),("fold",.68),("quarter",.28),("turn",.6),("quarter",.28),("fold",.46)]),
    "watch": ("看时间","一只小怀表",[("chest",.32),("fold",1.9),("drowsy",.6),("blink",.18)]),
    "heart": ("比个心","一颗小小的心",[("chest",.35),("cupped",1.62),("happy",.8)]),
    "wink": ("眨单眼","只对你眨眼",[("stand",.48),("stand",.72),("greet",.65)]),
    "cheer": ("双手欢呼","给你加油",[("bend",.24),("stretch",.49),("release",.68),("stretch",.45),("release",.71),("happy",.6)]),
    "blush": ("害羞低头","悄悄红了脸",[("chest",.43),("shy",1.25),("turn",.55),("shy",.72)]),
    "jealous": ("吃醋","哼，看看我",[("pout",.9),("quarter",.2),("turn",1.06),("quarter",.26),("pout",.71)]),
    "spy": ("偷偷观察","从背后回头",[("profile",.26),("back",.65),("turn",1.1),("back",.6),("quarter",.24)]),
    "sad": ("委屈低头","等你安慰",[("pout",.74),("shy",1.24),("drowsy",.75),("shy",.61)]),
    "read": ("读书","翻开星图",[("chest",.3),("fold",4.6),("blink",.16),("chest",.4)]),
    "write": ("写日记","记下今天",[("chest",.32),("fold",3.6),("chest",.46)]),
    "music": ("戴耳机","安静地听歌",[("lower",.28),("stand",4.3),("happy",.72)]),
    "nap": ("趴着小憩","短暂休息",[("bend",.21),("squat",.22),("side",.25),("lean",.46),("rise",1.8),("lean",.32),("side",.25),("squat",.21),("bend",.23)]),
    "drink": ("喝饮料","一起补充水分",[("chest",.32),("cupped",2.6),("happy",.72)]),
    "share": ("分享蛋糕","一人一半",[("bend",.19),("accept",.49),("take",1.18),("accept",1.1),("savor",.65),("bend",.22)]),
    "snacks": ("找零食","找到了！",[("quarter",.3),("profile",.46),("back",.64),("hidecake",1.2),("caught",.86)]),
    "fireflies": ("放飞萤火","看它们飞走",[("cupped",.62),("spark",1.2),("release",2.1)]),
    "stars": ("收集星光","将星星捧在手心",[("wish",1.24),("spark",2.3),("cupped",.82)]),
    "fireworks": ("看烟花","星空下的花火",[("quarter",.25),("profile",.34),("back",3.9),("turn",.75),("quarter",.22)]),
    "hang": ("悬挂","拖到屏幕顶部",[("stretch",2.9)]),
    "climb": ("向上攀爬","沿吊环向上",[("stretch",3.25)]),
    "wipe": ("擦嘴","吃完要擦干净",[("bend",.21),("kneel",.34),("savor",1.9),("kneel",.32),("bend",.24)]),
    "double_wave": ("双手挥舞","挥手打招呼",[("bend",.21),("drag",1.72),("greet",.55),("chest",.24)]),
    "hide_face": ("捂脸","躲进手帕里",[("shy",.58),("cupped",1.65),("shy",.68)]),
    "stepout": ("走出边缘","单击探头的她",[("quarter",.19),("profile",.15),*RUN,("quarter",.19),("greet",.68)]),
}
SEQUENCES.update({key: entry[2] for key,entry in EXTRAS.items()})


class Motion:
    def __init__(self, now):
        self.rest = "stand"
        self.action = None
        self.started = now
        self.heart_until = 0
        self.queue = []

    def play(self, action, now):
        if action == "drag":
            self.queue.clear()
            self.action = "drag"
            self.rest = "stand"
            self.started = now
            self.heart_until = 0
            return
        if self.action == "drag" and action != "land":
            return
        if action == "pet" and self.action in ("feed", "pet", "sit_pet"):
            self.heart_until = now + .8
            return
        if action == "feed" and self.action == "feed":
            return
        previous = self.rest
        seated = previous in ("sit", "perch")
        if previous == "perch" and action == "pet":
            self.heart_until = now + .9
            action = "swing"
        if self.rest == "sleep":
            if action == self.rest:
                return
            self.queue = [] if action in ("wake", "pet", "stand") else [action]
            action = "wake"
        elif self.rest == "sit" and action == "pet":
            action = "sit_pet"
        elif seated and (action in EXTRAS or action in ("stretch", "run", "hair", "wave", "photo", "wish", "full",
                                  "palm", "transform", "sneak", "chase")):
            self.queue = [action]
            action = "stand"
        else:
            self.queue.clear()
        self._start(action, now)
        if seated and action == "feed":
            self.sequence = [("kneel", .18)] + self.sequence[1:-1]
            self.rest = previous
        elif seated and action == "sleep":
            self.sequence = self.sequence[4:]
        elif not seated and action in ("swing", "glow", "meteor", "chin"):
            self.sequence = SEQUENCES["perch"][:2] + self.sequence

    def _start(self, action, now):
        self.action = action
        self.started = now
        self.rest = {"sleep": "sleep", "sit": "sit", "sit_pet": "sit"}.get(action, "stand")
        self.sequence = SEQUENCES[action]
        if action in ("perch", "glow", "swing", "meteor", "chin"):
            self.rest = "perch"

    def sample(self, now):
        while self.action and self.action != "drag":
            elapsed = now - self.started
            for pose, duration in self.sequence:
                if elapsed < duration:
                    return pose, max(0, elapsed / duration)
                elapsed -= duration
            self.started = now - elapsed
            self.action = None
            if self.queue:
                self._start(self.queue.pop(0), self.started)
        return self.action or self.rest, now - self.started
