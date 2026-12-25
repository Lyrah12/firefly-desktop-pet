"""Versioned preference snapshots. Journal data stays outside preference recovery."""
import json
import logging
import re
import sys
from datetime import datetime
from pathlib import Path

from habits import coordinates


RANGES = dict(topics=(0,3),voice_volume=(0,100),voice_gap=(0,180),hang_style=(0,1),size=(160,400),accent=(0,4),theme=(0,6),bubble_style=(0,3),particles=(0,100),
              interval=(10,600), radius=(40,2000),fps=(12,60),effects=(0,12),intensity=(0,2),
              water=(0,240),focus=(1,240),opacity=(30,100),bubble_alpha=(30,100),font_px=(12,19),
              sleep_from=(0,23),sleep_to=(0,23),talk_gap=(0,600),volume=(0,100),ambient_volume=(0,100),
              ambience=(0,2),area_left=(0,90),area_right=(10,100),area_top=(0,90),area_bottom=(10,100))
RANGES["break"]=(0,240)
KEYS=("hotkey","action_key","feed_key")


def valid(key,v,default):
    if type(v) is not type(default):
        return False
    if key in RANGES:
        lo,hi=RANGES[key]
        return lo<=v<=hi
    if key in KEYS:
        return v=="" or bool(re.fullmatch("[A-Z]",v))
    if key=="custom_color":
        return bool(re.fullmatch("#[0-9a-fA-F]{6}",v))
    if key=="nickname":
        return len(v)<=12
    if key=="ring":
        allowed="settings gallery pet feed palm meteor sleep swing wave wish photo pout hair glow run stretch peek chase transform".split()
        return len(v.split())==8 and all(k in allowed for k in v.split())
    if key in ("weights","lines"):
        data=json.loads(v)
        if type(data)!=dict or len(v)>262144:
            return False
        if key=="weights":
            return all(type(x)==int and 0<=x<=3 for x in data.values())
        from panel import NAMES
        return all(k in NAMES and isinstance(lines,list) and 1<=len(lines)<=100 and
                   all(isinstance(s,str) and 1<=len(s)<=36 and s.isprintable() for s in lines) for k,lines in data.items())
    if key=="birthday" and v:
        datetime.strptime("2000-"+v,"%Y-%m-%d")
    if key=="coords" and v:
        if len(v)>40:
            return False
        coordinates(v)
    return True


def validate(values,defaults):
    for k,default in defaults.items():
        if k in values and not valid(k,values[k],default):
            raise ValueError(k)
    if values.get("weather"):
        coordinates(values["coords"])
    for a,b in (("area_left","area_right"),("area_top","area_bottom")):
        if values.get(a,0)>=values.get(b,100):
            raise ValueError("area")


def snapshot(settings,values):
    payload=json.dumps({"version":1,"options":{k:v for k,v in values.items() if k!="favorites"}},sort_keys=True)
    if settings.value("restore/0")==payload:
        return
    for n in (2,1):
        prev=settings.value(f"restore/{n-1}")
        if prev:
            settings.setValue(f"restore/{n}",prev)
    settings.setValue("restore/0",payload)
    settings.setValue("schema",2)


def recover(settings,defaults):
    fallback = dict(defaults)
    for i in range(3):
        try:
            values=json.loads(settings.value(f"restore/{i}",""))["options"]
            if not isinstance(values,dict):
                continue
            validate(values,defaults)
            fallback.update(values)
            break
        except (TypeError,KeyError,ValueError,RecursionError,OverflowError):
            continue
    repaired=[]
    for k,d in defaults.items():
        if not settings.contains(k):
            continue
        try:
            raw=settings.value(k)
            if type(d)==int and type(raw)!=int and not (isinstance(raw,str) and raw.isdecimal()):
                raise ValueError
            if type(d)==bool and str(raw).lower() not in ("true","false","1","0"):
                raise ValueError
            if valid(k,settings.value(k,d,type=type(d)),d):
                continue
        except (TypeError,KeyError,ValueError,RecursionError,OverflowError):
            pass
        settings.setValue(k,fallback[k])
        repaired.append(k)
    for k in ("met","focusDay"):
        if settings.contains(k):
            try:
                if datetime.strptime(settings.value(k),"%Y-%m-%d").date().isoformat()!=settings.value(k):
                    raise ValueError
            except (TypeError,ValueError):
                settings.remove(k)
                repaired.append(k)
    for a,b in (("area_left","area_right"),("area_top","area_bottom")):
        if settings.value(a,0,type=int)>=settings.value(b,100,type=int):
            settings.setValue(a,0)
            settings.setValue(b,100)
            repaired.append(a)
    if "coords" in repaired or "weather" in repaired or (settings.value("weather",False,type=bool) and not settings.value("coords","")):
        settings.setValue("weather",False)
    for k in ("x","y","peekSide","together","totalFocus","interactions","sessions","minutes","playSerial"):
        if settings.contains(k):
            try:
                n=int(settings.value(k))
                if -(2**31)<=n<2**31 and (n>=0 or k in ("x","y","peekSide")):
                    continue
            except (TypeError,ValueError,OverflowError):
                pass
            settings.setValue("damaged/"+k,settings.value(k))
            settings.remove(k)
            repaired.append(k)
    if repaired:
        logging.warning("Repaired fields: %s",",".join(repaired))
    return repaired


def log_errors(folder):
    from logging.handlers import RotatingFileHandler
    try:
        handler=RotatingFileHandler(Path(folder)/"firefly.log",maxBytes=262144,backupCount=2,encoding="utf8")
    except OSError:
        return
    logging.basicConfig(handlers=[handler],format="%(asctime)s %(levelname)s %(message)s")
    original=sys.excepthook
    def hook(kind,exc,tb):
        import traceback
        frames=[(Path(f.filename).name,f.name,f.lineno) for f in traceback.extract_tb(tb)]
        logging.error("%s %s",kind.__name__,frames)
        original(kind,exc,tb)
    sys.excepthook=hook

