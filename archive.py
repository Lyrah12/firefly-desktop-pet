"""Portable, allow-listed journal records. Never import arbitrary registry paths."""
import json
from datetime import date
from panel import NAMES
from bond import UNLOCKS, Bond

COUNTERS = {"playSerial","together","totalFocus","interactions","minutes","sessions","count/pet","count/feed"}
COUNTERS.update({"habits/sessions","habits/focus"})
COUNTERS.update(f"habits/{kind}{hour}" for kind in ("touch","open") for hour in range(24))
DATES = {"met","focusDay","greeted","hello"}


def check_day(value):
    if not isinstance(value,str) or date.fromisoformat(value).isoformat()!=value:
        raise ValueError


def counter(value):
    if type(value)!=int or not 0<=value<=2147483647:
        raise ValueError


def validate(data, titles):
    if not isinstance(data,dict) or not {"met","together"} <= data.keys():
        raise ValueError
    for key,value in data.items():
        group,_,name = key.partition("/")
        if key in COUNTERS or (group in ("plays","last") and name in NAMES):
            counter(value)
        elif key in DATES or (group=="awards" and name in titles):
            check_day(value)
        elif group=="days":
            check_day(name)
            if not isinstance(value,str):
                raise ValueError
            entry = json.loads(value)
            counter(entry["minutes"])
            seconds = entry["seconds"]
            if type(seconds) not in (int,float) or not 0<=seconds<=172800:
                raise ValueError
            if not isinstance(entry["actions"],dict):
                raise ValueError
            for action,count in entry["actions"].items():
                if not action.isascii() or not action.replace("_","").isalpha() or len(action)>48:
                    raise ValueError
                counter(count)
        elif group=="gift" and name in [a for a,_ in UNLOCKS.values()]:
            if type(value)!=bool:
                raise ValueError
        elif key=="recent":
            if not isinstance(value,str) or len(value)>48:
                raise ValueError
        elif key in ("favorites","viewed"):
            if not isinstance(value,str) or not set(value.split())<=NAMES.keys():
                raise ValueError
        else:
            raise ValueError


def collect(pet):
    b = pet.bond
    b.save()
    titles = {a for a,_,_ in b.achievements()}
    result = {}
    for key in pet.settings.allKeys():
        group,_,name = key.partition("/")
        if key in COUNTERS or (group in ("plays","last") and name in NAMES):
            kind = int
        elif key in DATES or key in ("recent","favorites","viewed") or group=="days" or (group=="awards" and name in titles):
            kind = str
        elif group=="gift" and name in [a for a,_ in UNLOCKS.values()]:
            kind = bool
        else:
            continue
        result[key] = pet.settings.value(key,type=kind)
    result["favorites"] = pet.options["favorites"]
    result["totalFocus"] = b.total_focus
    validate(result,titles)
    return result


def restore(pet, data):
    import time
    settings = pet.settings
    validate(data, {a for a,_,_ in pet.bond.achievements()})
    before = collect(pet)
    def replace(records):
        for k in (before.keys() | data.keys()) - records.keys():
            settings.remove(k)
        for k,v in records.items():
            settings.setValue(k,v)
        settings.sync()
    replace(data)
    if settings.status()!=settings.Status.NoError:
        replace(before)
        raise OSError("无法写入本地档案，请检查权限并保留备份。")
    pet.bond = Bond(settings,time.monotonic())
    pet.options["favorites"] = data.get("favorites","")
    pet.pending_awards.clear()
    pet.check_awards(silent=True)
