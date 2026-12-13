from __future__ import annotations

import re

from funestra.said_to_either_app import GENAU_SAID
from funestra.said_to_the_osr2 import OSR2_SAID

_AS_VOSK_HEARS_IT_AND_AS_HE_READS_IT = {
    **dict.fromkeys(GENAU_SAID, "genau"),
    "aura generator": "origenerator",
    "hot keys": "hotkeys",
    "un mute": "unmute",
    "un pause": "unpause",
    "fun script": "funscript",
    "fun scripts": "funscripts",
    "fun scripted": "funscripted",
    "omni pause": "omnipause",
    "omni play": "omniplay",
    "un park": "unpark",
    "h i on": "H I on",
    "h i off": "H I off",
    **dict.fromkeys(OSR2_SAID, "OSR2"),
    "r f b": "RFB",
    "are eff bee": "RFB",
    "rfb": "RFB",
    "v r": "VR",
    "vr": "VR",
    "two d": "2D",
}
_HEARD = re.compile(rf"\b(?:{'|'.join(_AS_VOSK_HEARS_IT_AND_AS_HE_READS_IT)})\b")


def as_he_reads_it(phrase: str) -> str:
    return _HEARD.sub(lambda heard: _AS_VOSK_HEARS_IT_AND_AS_HE_READS_IT[heard[0]], phrase)
