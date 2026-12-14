from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType

from funestra.hud_placement import HudCorner
from funestra.speeds_said import ASKED_FASTEST, ASKED_SLOWEST, SPEEDS_SAID, speed_at, speed_percent

UNRECOGNIZED = "unrecognized voice command"


def missed(words: str) -> str:
    return f"{UNRECOGNIZED}: {words}"

_SAID: dict[str, str] = {}


def _say(verb: str, *phrases: str) -> None:
    for phrase in phrases:
        taken = _SAID.setdefault(phrase, verb)
        if taken != verb:
            raise RuntimeError(f"“{phrase}” already means {taken}, cannot also mean {verb}")


_say("lock_on", "lock", "lock video", "hold")
_say("lock_off", "unlock", "unlock video", "release")
_say("next", "next", "next video")
_say("prev", "previous", "previous video")
_say("nudge_next", "skip")
_say("nudge_prev", "back")
_say("trash", "trash", "trash video", "delete", "delete it")
_say("wrong_action", "wrong action")
_say("reset", "reset")
_say("latest", "latest")
_say("shuffle", "shuffle")

for _axis_words, _verb in ((("action", "scene"), "cycle_action"), (("seed",), "cycle_seed"),
                           (("version",), "cycle_version")):
    for _axis in _axis_words:
        _say(_verb, _axis, *(f"{lead} {_axis}" for lead in ("cycle", "next", "change")))

_say("action_loop", "action loop", "loop action", "loop actions", "loop scene", "loop scenes",
     "lock seed")
_say("seed_loop", "seed loop", "loop seed", "loop seeds", "lock type")
_say("more_seeds", "more seeds", "widen net", "widen the net")
_say("no_loop", "end loop", "no loop", "loop off")
_say("no_filter", "no filter", "filter off", "clear filter", "show everything")
_say("lock_action", "lock action", "action lock", "filter")

_say("mute", "mute")
_say("unmute", "un mute")
_say("volume_down", "quiet", "quieter")
_say("volume_up", "loud", "louder")

for _collection in ("favorites", "enhanced"):
    _say(f"{_collection}_on", _collection, f"{_collection} on")
    _say(f"{_collection}_off", f"{_collection} off")
_say("enhanced_on", "enhanced only", "filter enhanced", "enhanced filter", "filter enhanced only",
     "enhancements", "enhancements only", "filter enhancements")

for _said, _asked in SPEEDS_SAID.items():
    _say(_asked, _said)
for _said in ("speed up", "speed down", "slow down"):
    _say(SPEEDS_SAID[_said], f"playback {_said}")
_say(ASKED_SLOWEST, "min speed")
_say(ASKED_FASTEST, "max speed")
_say(speed_at(25), "quarter speed")
_say(speed_at(50), "half speed")
_say(speed_at(75), "three quarter speed")
_say(speed_at(100), "normal speed", "reset speed")
_say(speed_at(150), "one and a half speed")
_say(speed_at(200), "double speed")
for _spoken, _percent in (("point two five", 25), ("point five", 50), ("point seven five", 75),
                          ("one", 100), ("one point two five", 125), ("one point five", 150),
                          ("one point seven five", 175), ("two", 200)):
    _say(speed_at(_percent), f"speed {_spoken} ex")

_say("funscript_jump", "jump to fun script")
_say("next_funscripted", "next fun scripted")

for _hud_verb, _verb in (("minimize", "hud_minimize"), ("collapse", "hud_minimize"),
                         ("restore", "hud_restore"), ("maximize", "hud_restore"),
                         ("expand", "hud_restore")):
    _say(_verb, f"{_hud_verb} hud", f"hud {_hud_verb}")
_HEIGHTS_SAID = {"upper": ("top", "upper"), "lower": ("lower", "bottom")}
for _corner in HudCorner:
    _height, _edge = _corner.split("_")
    _say(f"hud_{_corner}", *(f"{lead}hud {said} {_edge}" for said in _HEIGHTS_SAID[_height]
                             for lead in ("", "move ")))

SAID_TO_A_FUNESTRA: Mapping[str, str] = MappingProxyType(_SAID)
SPEEDS_SET: tuple[str, ...] = (ASKED_SLOWEST, ASKED_FASTEST, *(
    speed_at(percent) for percent in sorted({speed_percent(verb) for verb in _SAID.values()} - {None})))

_HUD = "hud"


def aimed_at(name: str, phrase: str) -> tuple[str, ...]:
    said = phrase.split()
    forms = [f"{name} {phrase}", f"{phrase} {name}"]
    if _HUD in said[1:]:
        at = said.index(_HUD)
        forms.append(" ".join((*said[:at], name, *said[at:])))
    return tuple(forms)


EVERY_SATELLITE = "satellites"
EVERY_FUNESTRA = "all"
_ANSWERED_BY_EVERY_FUNESTRA = frozenset(
    {"reset", *(f"{collection}_{on}" for collection in ("favorites", "enhanced") for on in ("on", "off"))})

SAID_TO_EVERY_SATELLITE: Mapping[str, str] = MappingProxyType({
    aimed: verb for phrase, verb in _SAID.items() for aimed in aimed_at(EVERY_SATELLITE, phrase)})
SAID_TO_EVERY_FUNESTRA: Mapping[str, str] = MappingProxyType({
    aimed: verb for phrase, verb in _SAID.items() if verb in _ANSWERED_BY_EVERY_FUNESTRA
    for aimed in aimed_at(EVERY_FUNESTRA, phrase)})
