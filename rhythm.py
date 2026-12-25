"""Timing and pose registration for the existing sprite sheets."""
import math
import random
from motion import smooth, ALIGN
from PySide6.QtCore import QPointF


class Carry:
    """Pointer velocity in logical pixels/s, independent of the paint timer."""
    def __init__(self):
        self.velocity = QPointF()
        self.sampled = self.started = self.flick_until = 0.
        self.stage = 0
        self.impact = 0.
        self.coast = None

    def begin(self, now):
        self.__init__()
        self.started = self.sampled = now

    def move(self, delta, now):
        dt = max(.004, now-self.sampled)
        self.sampled = now
        self.velocity += (QPointF(delta)/dt-self.velocity)*(1-math.exp(-dt/.042))
        if math.hypot(self.velocity.x(),self.velocity.y()) > 1250 and now >= self.flick_until:
            self.flick_until = now+1.6
            return True
        return False

    def current(self, now):
        return self.velocity*math.exp(-max(0,now-self.sampled-.025)/.055)

    def held(self, now):
        stage = int(now-self.started>=4)+int(now-self.started>=12)
        if stage>self.stage:
            self.stage = stage
            return ("好奇","闹别扭")[stage-1]

    def release(self, now, clearance, size):
        v = self.current(now)
        speed = math.hypot(v.x(),v.y())
        self.impact = min(1.,.15+.55*max(0,clearance)/(size*2)+speed/3000)
        return (v*min(.072,size*.48/max(1,speed))).toPoint() if speed>230 else None


class Rhythm:
    def __init__(self, now):
        self.phase = 0.
        self.rate = 1.9
        self.next_cycle = now
        self.look_at = now + random.uniform(10,20)
        self.look_until = 0
        self.shift = 0
        self.offset = 0.
        self.changed = now
        self.landed = now-1
        self.impulse = 0.

    def idle(self, pet, now, dt, target):
        mood = pet.bond.mood(now)
        if now >= self.next_cycle:
            base = {"困倦":1.15,"开心":2.25,"期待":2.15,"安心":1.45,"好奇":2.05}.get(mood,1.8)
            self.next_rate = base*random.uniform(.91,1.08)
            self.next_cycle = now+random.uniform(3,6)
        self.rate += (getattr(self,"next_rate",1.9)-self.rate)*(1-math.exp(-dt))
        self.phase = (self.phase+dt*self.rate)%math.tau
        if (not pet.motion.action and pet.motion.rest=="stand" and not pet.quiet
                and not pet.busy and not pet.concentrating and not pet.options["reduce_motion"]):
            if now>=self.look_at:
                self.look_until = now+random.uniform(.8,2)
                self.look_at = now+random.uniform(13,27)
                self.shift = random.choice([-.6,.6])
            if target.isNull() and now < self.look_until:
                return QPointF(self.shift,-.2)
            if mood=="害羞" and now-pet.bond.mood_since<1.6:
                return QPointF(-.35 if target.x()>0 else .35,.28)
        return target

    def change(self, previous, pose, now, speed, impact=0):
        # Carry forward only the residual registration error on fast interruptions.
        self.offset = self.lateral(previous,now)-ALIGN.get(pose,0)
        self.changed = now
        if previous=="drag":
            self.landed = now
            self.impulse = impact or min(1.,.32+abs(speed)/14)

    def lateral(self, pose, now):
        return ALIGN.get(pose,0)+self.offset*(1-smooth((now-self.changed)/.13))

    def settle(self, now):
        t = now-self.landed
        return self.impulse*math.exp(-10*t)*math.sin(27*t) if 0<t<.55 else 0.

    @staticmethod
    def blink(mood):
        return random.uniform(3,6)*{"困倦":.65,"害羞":.77,"期待":.85,"安心":1.25}.get(mood,1.)

