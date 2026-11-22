from __future__ import annotations

import re
from pathlib import Path

from .config import Config, save_config
from .hotkey import HotkeyError, parse_hotkey
from .models import ToolResult

_WAKE_PREFIX = re.compile(
    r"^(?:(?:hey|ok|okay)[,\s]+)*(?:akki|aki|akky|aaki|akkii)[,\s]+",
    re.IGNORECASE,
)

_LANGUAGES = {
    "auto": "auto",
    "automatic": "auto",
    "auto detect": "auto",
    "automatic detection": "auto",
    "english": "en",
    "en": "en",
    "hindi": "hi",
    "hi": "hi",
    "hinglish": "hi",
    "bhojpuri": "hi",
    "marathi": "mr",
    "mr": "mr",
    "malayalam": "ml",
    "ml": "ml",
    "telugu": "te",
    "te": "te",
    "urdu": "ur",
    "ur": "ur",
}

_LANGUAGE_NAMES = {
    "auto": "automatic detection",
    "en": "English",
    "hi": "Hindi/Hinglish",
    "mr": "Marathi",
    "ml": "Malayalam",
    "te": "Telugu",
    "ur": "Urdu",
}

_LANGUAGE_PATTERN = (
    r"(auto|automatic|auto\s+detect|automatic\s+detection|english|en|"
    r"hindi|hi|hinglish|bhojpuri|marathi|mr|malayalam|ml|telugu|te|urdu|ur)"
)
_MODEL_PATTERN = r"(tiny|base|small|medium|large-v3)(?:\.en)?"
_VOLUME_TARGET = (
    r"([0-9]{1,3}\s*(?:%|percent)?|max|full|maximum|half|normal|default)"
)
_NUMBER = r"([0-9]{1,3})"


def _normalize(text: str) -> str:
    value = " ".join(text.strip().split())
    value = value.strip(" \t\r\n.!?")
    value = _WAKE_PREFIX.sub("", value)
    value = re.sub(r"^(?:please\s+)+", "", value, flags=re.IGNORECASE)
    return value.lower()


def _finish(
    config: Config,
    config_file: Path | None,
    message: str,
    *,
    setting: str,
    value: object,
    restart: bool = False,
) -> ToolResult:
    try:
        save_config(config, config_file)
    except OSError as exc:
        return ToolResult.failure(f"Could not save settings: {exc}")
    return ToolResult.success(
        message,
        data={
            "reply": True,
            "setting": setting,
            "value": value,
            "restart_required": restart,
        },
    )


def _int(value: str, low: int, high: int) -> int | None:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number if low <= number <= high else None


def _volume_value(raw: str) -> int | None:
    key = raw.lower().replace(" ", "").replace("%", "").replace("percent", "")
    if key in {"max", "full", "maximum", "normal", "default", "100"}:
        return 100
    if key in {"half", "50"}:
        return 50
    return _int(key, 0, 100)


def _relative_volume(
    config: Config,
    config_file: Path | None,
    low: str,
) -> ToolResult | None:
    patterns = (
        (r"(?:speak|talk)\s+(?:louder|up|more\s+loudly)", 10),
        (
            r"(?:make\s+|turn\s+)?(?:your\s+)?(?:voice|speech)\s+"
            r"(?:louder|up)",
            10,
        ),
        (r"(?:turn\s+up)\s+(?:your\s+)?(?:voice|speech)", 10),
        (r"(?:awaz|aawaz)\s+(?:oonchi|tez|badha\s*do)", 10),
        (r"(?:speak|talk)\s+(?:quieter|softer|lower|down)", -10),
        (
            r"(?:make\s+|turn\s+)?(?:your\s+)?(?:voice|speech)\s+"
            r"(?:quieter|softer|lower|down)",
            -10,
        ),
        (r"(?:turn\s+down)\s+(?:your\s+)?(?:voice|speech)", -10),
        (r"(?:awaz|aawaz)\s+(?:neechi|dheemi|kam\s*kar\s*do)", -10),
    )
    for pattern, delta in patterns:
        if re.fullmatch(pattern, low):
            value = max(0, min(100, config.voice.volume + delta))
            config.voice.volume = value
            return _finish(
                config,
                config_file,
                f"Voice volume set to {value}%.",
                setting="voice.volume",
                value=value,
            )
    match = re.fullmatch(
        rf"(?:increase|raise|turn\s+up)\s+(?:your\s+)?(?:voice|speech)\s+"
        rf"volume(?:\s+by\s+{_NUMBER})?",
        low,
    )
    if match:
        delta = int(match.group(1) or 10)
        value = max(0, min(100, config.voice.volume + delta))
        config.voice.volume = value
        return _finish(
            config,
            config_file,
            f"Voice volume set to {value}%.",
            setting="voice.volume",
            value=value,
        )
    match = re.fullmatch(
        rf"(?:decrease|lower|turn\s+down|reduce)\s+(?:your\s+)?"
        rf"(?:voice|speech)\s+volume(?:\s+by\s+{_NUMBER})?",
        low,
    )
    if match:
        delta = int(match.group(1) or 10)
        value = max(0, min(100, config.voice.volume - delta))
        config.voice.volume = value
        return _finish(
            config,
            config_file,
            f"Voice volume set to {value}%.",
            setting="voice.volume",
            value=value,
        )
    return None


def _set_volume(
    config: Config,
    config_file: Path | None,
    low: str,
) -> ToolResult | None:
    if "system" in low or "microphone" in low or re.search(r"\bmic\b", low):
        return None
    relative = _relative_volume(config, config_file, low)
    if relative is not None:
        return relative
    patterns = (
        rf"(?:set|change|adjust|make|put)\s+(?:(?:your|akki'?s?|the)\s+)?"
        rf"(?:voice\s+)?volume\s+(?:to|at|=)\s*{_VOLUME_TARGET}",
        rf"(?:set|change|adjust|make|put)\s+(?:(?:your|akki'?s?|the)\s+)?"
        rf"(?:voice|speech|tts)\s+volume\s+(?:to|at|=)\s*{_VOLUME_TARGET}",
        rf"(?:voice|speech)\s+volume\s+(?:to|at|=)?\s*{_VOLUME_TARGET}",
        rf"volume\s+(?:to|at|=)\s*{_VOLUME_TARGET}",
        rf"volume\s+{_VOLUME_TARGET}",
        rf"(?:make|set)\s+(?:(?:your|akki'?s?|the)\s+)?(?:voice|speech)\s+"
        rf"(?:to\s+)?{_VOLUME_TARGET}(?:\s*volume)?",
        rf"(?:speak|talk)\s+(?:at|with)\s+{_VOLUME_TARGET}",
        rf"(?:volume|awaz|aawaz)\s+(?:ko\s+)?{_VOLUME_TARGET}\s+"
        rf"(?:karo|kar\s*do|set\s+karo|rakho)",
    )
    target: str | None = None
    for pattern in patterns:
        match = re.fullmatch(pattern, low)
        if match:
            target = match.group(1)
            break
    if target is None:
        return None
    value = _volume_value(target)
    if value is None:
        return ToolResult.failure("Voice volume must be between 0 and 100.")
    config.voice.volume = value
    return _finish(
        config,
        config_file,
        f"Voice volume set to {value}%.",
        setting="voice.volume",
        value=value,
    )


def _set_rate(
    config: Config,
    config_file: Path | None,
    low: str,
) -> ToolResult | None:
    more = r"(?:faster|quicker|more\s+quickly|fast|tez|jaldi)"
    less = r"(?:slower|more\s+slowly|slow|dheere|dheere\s+se)"
    if (
        re.fullmatch(
            rf"(?:speak|talk)\s+(?:(?:a\s+bit|a\s+little|little|thoda)\s+)?{more}",
            low,
        )
        or re.fullmatch(
            rf"(?:make\s+)?(?:yourself|your\s+voice|your\s+speech)\s+{more}",
            low,
        )
        or re.fullmatch(rf"(?:thoda\s+)?(?:tez|fast|jaldi)\s+bolo", low)
    ):
        value = min(10, config.voice.rate + 1)
        config.voice.rate = value
        return _finish(
            config,
            config_file,
            f"Voice speed increased to {value}.",
            setting="voice.rate",
            value=value,
        )
    if (
        re.fullmatch(
            rf"(?:speak|talk)\s+(?:(?:a\s+bit|a\s+little|little|thoda)\s+)?{less}",
            low,
        )
        or re.fullmatch(
            rf"(?:make\s+)?(?:yourself|your\s+voice|your\s+speech)\s+{less}",
            low,
        )
        or re.fullmatch(rf"(?:thoda\s+)?(?:dheere|slow)\s+bolo", low)
    ):
        value = max(-10, config.voice.rate - 1)
        config.voice.rate = value
        return _finish(
            config,
            config_file,
            f"Voice speed decreased to {value}.",
            setting="voice.rate",
            value=value,
        )
    match = re.fullmatch(
        rf"(?:set|change|adjust|make)\s+(?:(?:your|the)\s+)?"
        rf"(?:voice|speech|tts)?\s*(?:rate|speed)\s+(?:to|at|=)?\s*"
        rf"(-?[0-9]{{1,2}})",
        low,
    )
    if match:
        value = _int(match.group(1), -10, 10)
        if value is None:
            return ToolResult.failure("Voice speed must be between -10 and 10.")
        config.voice.rate = value
        return _finish(
            config,
            config_file,
            f"Voice speed set to {value}.",
            setting="voice.rate",
            value=value,
        )
    match = re.fullmatch(
        rf"(?:voice|speech)\s+(?:rate|speed)\s+(?:to|at|=)?\s*"
        rf"(-?[0-9]{{1,2}})",
        low,
    )
    if match:
        value = _int(match.group(1), -10, 10)
        if value is None:
            return ToolResult.failure("Voice speed must be between -10 and 10.")
        config.voice.rate = value
        return _finish(
            config,
            config_file,
            f"Voice speed set to {value}.",
            setting="voice.rate",
            value=value,
        )
    if re.fullmatch(
        r"(?:set|change|adjust)\s+(?:(?:your|the)\s+)?"
        r"(?:voice|speech|tts)?\s*(?:rate|speed)\s+(?:to\s+)?"
        r"(?:normal|default)",
        low,
    ):
        config.voice.rate = 1
        return _finish(
            config,
            config_file,
            "Voice speed set to normal.",
            setting="voice.rate",
            value=1,
        )
    return None


def _set_pitch(
    config: Config,
    config_file: Path | None,
    low: str,
) -> ToolResult | None:
    match = re.fullmatch(
        r"(?:raise|increase|higher)\s+(?:your\s+)?(?:voice|pitch)"
        r"(?:\s+by\s+(\d{1,2}))?",
        low,
    )
    if match or re.fullmatch(r"awaz\s+oonchi\s+karo", low):
        delta = int(match.group(1)) if match and match.group(1) else 5
        value = min(50, config.voice.tts_pitch + delta)
        config.voice.tts_pitch = value
        return _finish(
            config,
            config_file,
            f"Voice pitch raised to {value}%.",
            setting="voice.pitch",
            value=value,
        )
    match = re.fullmatch(
        r"(?:lower|decrease|deeper|deepen)\s+(?:your\s+)?(?:voice|pitch)"
        r"(?:\s+by\s+(\d{1,2}))?",
        low,
    )
    if match or re.fullmatch(r"awaz\s+neechi\s+karo", low):
        delta = int(match.group(1)) if match and match.group(1) else 5
        value = max(-50, config.voice.tts_pitch - delta)
        config.voice.tts_pitch = value
        return _finish(
            config,
            config_file,
            f"Voice pitch lowered to {value}%.",
            setting="voice.pitch",
            value=value,
        )
    match = re.fullmatch(
        r"(?:set|change|adjust)\s+(?:(?:your|the)\s+)?"
        r"(?:voice|speech|tts)?\s*pitch\s+(?:to|at|=)?\s*(-?[0-9]{1,2})",
        low,
    )
    if match:
        value = _int(match.group(1), -50, 50)
        if value is None:
            return ToolResult.failure("Voice pitch must be between -50 and 50.")
        config.voice.tts_pitch = value
        return _finish(
            config,
            config_file,
            f"Voice pitch set to {value}%.",
            setting="voice.pitch",
            value=value,
        )
    match = re.fullmatch(
        r"pitch\s+(?:to|at|=)?\s*(-?[0-9]{1,2})",
        low,
    )
    if match:
        value = _int(match.group(1), -50, 50)
        if value is None:
            return ToolResult.failure("Voice pitch must be between -50 and 50.")
        config.voice.tts_pitch = value
        return _finish(
            config,
            config_file,
            f"Voice pitch set to {value}%.",
            setting="voice.pitch",
            value=value,
        )
    if re.fullmatch(
        r"(?:set|change|adjust)\s+(?:(?:your|the)\s+)?"
        r"(?:voice|speech|tts)?\s*pitch\s+(?:to\s+)?(?:normal|default)",
        low,
    ):
        config.voice.tts_pitch = 0
        return _finish(
            config,
            config_file,
            "Voice pitch set to normal.",
            setting="voice.pitch",
            value=0,
        )
    return None


def _set_auto_speak(
    config: Config,
    config_file: Path | None,
    low: str,
) -> ToolResult | None:
    match = re.fullmatch(
        r"(?:turn|switch|set|put)\s+(?:(?:your|the)\s+)?"
        r"(?:voice|speech|tts|auto[-\s]?speak|spoken\s+replies|"
        r"voice\s+replies)\s+(on|off)",
        low,
    )
    if match:
        value = match.group(1) == "on"
        config.voice.auto_speak = value
        return _finish(
            config,
            config_file,
            f"Spoken replies {'on' if value else 'off'}.",
            setting="voice.auto_speak",
            value=value,
        )
    match = re.fullmatch(
        r"(?:auto[-\s]?speak|spoken\s+replies|voice\s+replies|voice)\s+(on|off)",
        low,
    )
    if match is None:
        match = re.fullmatch(
            r"(?:turn|switch|set|put)\s+(on|off)\s+(?:(?:your|the)\s+)?"
            r"(?:voice|speech|tts|auto[-\s]?speak|spoken\s+replies|"
            r"voice\s+replies)",
            low,
        )
    if match:
        value = match.group(1) == "on"
        config.voice.auto_speak = value
        return _finish(
            config,
            config_file,
            f"Spoken replies {'on' if value else 'off'}.",
            setting="voice.auto_speak",
            value=value,
        )
    if re.fullmatch(
        r"(?:stop|start)\s+(?:speaking|talking)|(?:don'?t|do\s+not|never)\s+speak|"
        r"(?:be|stay|keep)\s+quiet|(?:bolna|bolna)\s+band\s+karo|"
        r"mute\s+yourself",
        low,
    ):
        config.voice.auto_speak = False
        return _finish(
            config,
            config_file,
            "Spoken replies off.",
            setting="voice.auto_speak",
            value=False,
        )
    if re.fullmatch(
        r"(?:start\s+speaking|start\s+talking|speak\s+to\s+me|"
        r"speak\s+aloud|speak\s+out\s+loud|unmute\s+yourself|"
        r"bolna\s+shuru\s+karo)",
        low,
    ):
        config.voice.auto_speak = True
        return _finish(
            config,
            config_file,
            "Spoken replies on.",
            setting="voice.auto_speak",
            value=True,
        )
    return None


def _voice_style(config: Config, target: str) -> str | None:
    key = " ".join(target.strip().strip("\"'").split()).lower()
    key = re.sub(r"^(?:the|a|an)\s+", "", key)
    key = re.sub(r"\s+voice$", "", key).strip()
    if key in {
        "indian",
        "indian english",
        "indian male",
        "male",
        "male indian",
    }:
        config.voice.tts_engine = "edge"
        config.voice.edge_voice = "en-IN-PrabhatNeural"
        config.voice.auto_speak = True
        return "Indian English male voice (Edge en-IN-PrabhatNeural)."
    if key in {
        "indian female",
        "female",
        "female indian",
        "indian english female",
    }:
        config.voice.tts_engine = "edge"
        config.voice.edge_voice = "en-IN-NeerjaNeural"
        config.voice.auto_speak = True
        return "Indian English female voice (Edge en-IN-NeerjaNeural)."
    if key in {"hindi", "hindi male", "hindi male voice"}:
        config.voice.tts_engine = "edge"
        config.voice.hindi_edge_voice = "hi-IN-MadhurNeural"
        config.voice.auto_speak = True
        return "Hindi male voice (Edge hi-IN-MadhurNeural)."
    if key in {"hindi female", "hindi female voice"}:
        config.voice.tts_engine = "edge"
        config.voice.hindi_edge_voice = "hi-IN-SwaraNeural"
        config.voice.auto_speak = True
        return "Hindi female voice (Edge hi-IN-SwaraNeural)."
    if key in {"batman", "deep", "deep voice", "batman style"}:
        config.voice.tts_engine = "piper"
        config.voice.piper_voice = "en_US-ryan-high"
        config.voice.piper_length_scale = 0.7
        config.voice.tts_pitch = -12
        config.voice.auto_speak = True
        return "Batman-style deep Piper voice."
    if key in {"default", "normal", "neutral"}:
        config.voice.tts_engine = "piper"
        config.voice.piper_voice = "en_US-lessac-medium"
        config.voice.piper_length_scale = 1.0
        config.voice.tts_pitch = 0
        config.voice.auto_speak = True
        return "Default Piper voice."
    if key == "edge":
        config.voice.tts_engine = "edge"
        config.voice.auto_speak = True
        return "Edge neural voice engine."
    if key == "piper":
        config.voice.tts_engine = "piper"
        config.voice.auto_speak = True
        return "Piper voice engine."
    if key == "sapi":
        config.voice.tts_engine = "sapi"
        config.voice.auto_speak = True
        return "Windows SAPI voice engine."
    if re.fullmatch(r"[a-z]{2,3}-[a-z]{2,}-[a-z0-9]+neural", key):
        config.voice.tts_engine = "edge"
        config.voice.edge_voice = key
        config.voice.auto_speak = True
        return f"Edge voice {key}."
    if re.fullmatch(r"[a-z]{2}_[a-z]+-[a-z0-9]+(?:-[a-z]+)?", key):
        config.voice.tts_engine = "piper"
        config.voice.piper_voice = key
        config.voice.auto_speak = True
        return f"Piper voice {key}."
    return None


def _set_voice(
    config: Config,
    config_file: Path | None,
    low: str,
) -> ToolResult | None:
    match = re.fullmatch(
        r"(?:set|change|use|switch\s+to)\s+(?:the\s+)?"
        r"(piper|sapi|edge)\s+(?:voice|tts|engine)(?:\s+(?:to\s+)?(.+))?",
        low,
    )
    if match:
        engine = match.group(1)
        target = (match.group(2) or "").strip()
        config.voice.auto_speak = True
        if engine == "piper":
            config.voice.tts_engine = "piper"
            if target:
                if " " in target:
                    return ToolResult.failure(
                        "Piper voice IDs cannot contain spaces."
                    )
                config.voice.piper_voice = target
                return _finish(
                    config,
                    config_file,
                    f"Piper voice set to {target}.",
                    setting="voice.piper_voice",
                    value=target,
                )
            return _finish(
                config,
                config_file,
                "TTS engine set to piper.",
                setting="voice.tts_engine",
                value="piper",
            )
        if engine == "sapi":
            config.voice.tts_engine = "sapi"
            if target:
                config.voice.voice_name = target
                return _finish(
                    config,
                    config_file,
                    f"SAPI voice set to {target}.",
                    setting="voice.voice_name",
                    value=target,
                )
            return _finish(
                config,
                config_file,
                "TTS engine set to sapi.",
                setting="voice.tts_engine",
                value="sapi",
            )
        config.voice.tts_engine = "edge"
        if target:
            config.voice.edge_voice = target
            return _finish(
                config,
                config_file,
                f"Edge voice set to {target}.",
                setting="voice.edge_voice",
                value=target,
            )
        return _finish(
            config,
            config_file,
            "TTS engine set to edge.",
            setting="voice.tts_engine",
            value="edge",
        )

    match = re.fullmatch(
        r"(?:use|switch\s+to)\s+(?:the\s+)?(piper|sapi|edge)\s+"
        r"(?:for|as)\s+(?:your\s+)?voice",
        low,
    )
    if match:
        engine = match.group(1)
        config.voice.tts_engine = engine
        config.voice.auto_speak = True
        return _finish(
            config,
            config_file,
            f"TTS engine set to {engine}.",
            setting="voice.tts_engine",
            value=engine,
        )

    match = re.fullmatch(
        r"(?:use|switch\s+to)\s+(?:the\s+)?(piper|sapi|edge)\s+voice",
        low,
    )
    if match:
        engine = match.group(1)
        config.voice.tts_engine = engine
        config.voice.auto_speak = True
        return _finish(
            config,
            config_file,
            f"TTS engine set to {engine}.",
            setting="voice.tts_engine",
            value=engine,
        )

    match = re.fullmatch(
        r"(?:change|switch|set|use)\s+(?:your\s+)?voice\s+(?:to\s+)?(.+)",
        low,
    )
    if match:
        target = match.group(1)
        label = _voice_style(config, target)
        if label is None:
            return ToolResult.failure(
                "I do not know that voice. Try Indian, Indian female, Hindi, "
                "Hindi female, Batman, default, or an Edge voice ID."
            )
        return _finish(
            config,
            config_file,
            f"Voice set to {label}",
            setting="voice",
            value=target,
        )

    match = re.fullmatch(
        r"use\s+(?:an?\s+)?(.+?)\s+voice(?:\s+(?:please|karo|lagao))?",
        low,
    )
    if match:
        target = match.group(1)
        label = _voice_style(config, target)
        if label is None:
            return ToolResult.failure(
                "I do not know that voice. Try Indian, Indian female, Hindi, "
                "Hindi female, Batman, default, or an Edge voice ID."
            )
        return _finish(
            config,
            config_file,
            f"Voice set to {label}",
            setting="voice",
            value=target,
        )

    match = re.fullmatch(
        r"(?:speak|talk)\s+in\s+(?:an?\s+)?(.+?)(?:\s+voice)?",
        low,
    )
    if match:
        target = match.group(1)
        label = _voice_style(config, target)
        if label is None:
            return ToolResult.failure(
                "I do not know that voice. Try Indian, Indian female, Hindi, "
                "Hindi female, Batman, default, or an Edge voice ID."
            )
        return _finish(
            config,
            config_file,
            f"Voice set to {label}",
            setting="voice",
            value=target,
        )

    match = re.fullmatch(r"(.+?)\s+(?:mein|me)\s+bolo", low)
    if match:
        target = match.group(1)
        label = _voice_style(config, target)
        if label is None:
            return ToolResult.failure(
                "I do not know that voice. Try Hindi, Indian, female, or Batman."
            )
        return _finish(
            config,
            config_file,
            f"Voice set to {label}",
            setting="voice",
            value=target,
        )

    match = re.fullmatch(r"(.+?)\s+voice\s+(?:use\s+karo|lagao|karo)", low)
    if match:
        target = match.group(1)
        label = _voice_style(config, target)
        if label is None:
            return ToolResult.failure(
                "I do not know that voice. Try Hindi, Indian, female, or Batman."
            )
        return _finish(
            config,
            config_file,
            f"Voice set to {label}",
            setting="voice",
            value=target,
        )

    if re.fullmatch(r"(?:change|switch|reset)\s+(?:your\s+)?voice", low):
        return ToolResult.failure(
            "Which voice? Try Indian, Indian female, Hindi, Hindi female, "
            "Batman, default, or an Edge voice ID."
        )
    return None


def _set_stt_language(
    config: Config,
    config_file: Path | None,
    low: str,
) -> ToolResult | None:
    target: str | None = None
    patterns = (
        rf"(?:set|change|switch)\s+(?:(?:your|the)\s+)?"
        rf"(?:stt|speech\s+recognition|recognition|listening)\s+"
        rf"(?:language\s+)?(?:to\s+)?{_LANGUAGE_PATTERN}",
        rf"(?:understand|recognize)\s+(?:in\s+)?{_LANGUAGE_PATTERN}",
        rf"(?:listen|hear)\s+(?:in\s+)?{_LANGUAGE_PATTERN}",
        rf"(?:set|change)\s+(?:your\s+)?language\s+(?:to\s+)?{_LANGUAGE_PATTERN}",
        rf"(?:switch\s+to|use)\s+(?:the\s+)?{_LANGUAGE_PATTERN}",
        rf"use\s+{_LANGUAGE_PATTERN}\s+for\s+"
        rf"(?:listening|speech\s+recognition|stt)",
        rf"(?:auto[-\s]?detect|detect)\s+(?:the\s+)?language",
        rf"{_LANGUAGE_PATTERN}\s+(?:samjho|samajh\s+lo|mein\s+sun(?:o|lo))",
    )
    for pattern in patterns:
        match = re.fullmatch(pattern, low)
        if match:
            target = match.group(1) if match.groups() else "auto"
            break
    if target is None:
        return None
    code = _LANGUAGES.get(target)
    if code is None:
        return ToolResult.failure(
            "Supported recognition languages: auto, en, hi, mr, ml, te, ur."
        )
    config.voice.stt_language = code
    name = _LANGUAGE_NAMES.get(code, code)
    return _finish(
        config,
        config_file,
        f"Speech recognition language set to {name}.",
        setting="voice.stt_language",
        value=code,
    )


def _set_stt_model(
    config: Config,
    config_file: Path | None,
    low: str,
) -> ToolResult | None:
    match = re.fullmatch(
        rf"(?:use|switch\s+to|set|change)\s+(?:(?:the|your)\s+)?"
        rf"(?:stt|speech\s+recognition|whisper|listening)\s+model\s+"
        rf"(?:to\s+)?{_MODEL_PATTERN}",
        low,
    )
    if match is None:
        match = re.fullmatch(
            rf"(?:use|switch\s+to)\s+(?:the\s+)?{_MODEL_PATTERN}\s+model\s+"
            rf"(?:for\s+)?(?:stt|speech\s+recognition|listening|whisper)",
            low,
        )
    if match is None:
        match = re.fullmatch(
            rf"(?:use|switch\s+to)\s+{_MODEL_PATTERN}\s+(?:for\s+)?"
            rf"(?:stt|speech\s+recognition|listening|whisper)",
            low,
        )
    if match is None:
        match = re.fullmatch(
            rf"(?:stt|whisper)\s+model\s+(?:to\s+)?{_MODEL_PATTERN}",
            low,
        )
    if match is None:
        return None
    model = match.group(1)
    config.voice.stt_model = model
    return _finish(
        config,
        config_file,
        f"STT model set to {model} (downloaded on first use).",
        setting="voice.stt_model",
        value=model,
    )


def _set_wake(
    config: Config,
    config_file: Path | None,
    low: str,
) -> ToolResult | None:
    match = re.fullmatch(
        r"(?:turn|switch|set|put)\s+(?:(?:the|your)\s+)?"
        r"wake\s*(?:word|phrase)?\s+(on|off)",
        low,
    )
    if match is None:
        match = re.fullmatch(
            r"(?:turn|switch)\s+(on|off)\s+(?:(?:the|your)\s+)?"
            r"wake\s*(?:word|phrase)?",
            low,
        )
    if match:
        value = match.group(1) == "on"
        config.voice.wake_enabled = value
        return _finish(
            config,
            config_file,
            f"Wake-word listening {'enabled' if value else 'disabled'}.",
            setting="voice.wake_enabled",
            value=value,
            restart=True,
        )
    match = re.fullmatch(
        r"(?:enable|disable)\s+(?:(?:the|your)\s+)?wake\s*(?:word|phrase)?",
        low,
    )
    if match:
        value = low.startswith("enable")
        config.voice.wake_enabled = value
        return _finish(
            config,
            config_file,
            f"Wake-word listening {'enabled' if value else 'disabled'}.",
            setting="voice.wake_enabled",
            value=value,
            restart=True,
        )
    match = re.fullmatch(
        r"wake\s*(?:word|phrase)\s+(on|off)",
        low,
    )
    if match:
        value = match.group(1) == "on"
        config.voice.wake_enabled = value
        return _finish(
            config,
            config_file,
            f"Wake-word listening {'enabled' if value else 'disabled'}.",
            setting="voice.wake_enabled",
            value=value,
            restart=True,
        )
    if re.fullmatch(
        r"(?:stop|start)\s+listening\s+for\s+(?:(?:the|your)\s+)?"
        r"wake\s*(?:word|phrase)",
        low,
    ):
        value = low.startswith("start")
        config.voice.wake_enabled = value
        return _finish(
            config,
            config_file,
            f"Wake-word listening {'enabled' if value else 'disabled'}.",
            setting="voice.wake_enabled",
            value=value,
            restart=True,
        )
    match = re.fullmatch(
        r"(?:change|set)\s+(?:(?:the|your)\s+)?wake\s*(?:word|phrase)\s+"
        r"(?:to\s+)?(.+)",
        low,
    )
    if match is None:
        match = re.fullmatch(r"wake\s*(?:word|phrase)\s+(?:is|to)\s+(.+)", low)
    if match is None:
        match = re.fullmatch(
            r"wake\s*(?:word|phrase)\s+(.+?)\s+(?:karo|set\s+karo|badal\s+do)",
            low,
        )
    if match is None:
        return None
    phrase = match.group(1).strip().strip("\"'")
    phrase = re.sub(
        r"\s+(?:karo|kar\s*do|set\s+karo|badal\s+do)$",
        "",
        phrase,
        flags=re.IGNORECASE,
    )
    phrase = " ".join(phrase.split())
    if not phrase or len(phrase) > 60:
        return ToolResult.failure("Wake word must be 1 to 60 characters.")
    config.voice.wake_word = phrase
    return _finish(
        config,
        config_file,
        f"Wake word set to '{phrase}'.",
        setting="voice.wake_word",
        value=phrase,
        restart=True,
    )


def _set_hotkey(
    config: Config,
    config_file: Path | None,
    low: str,
) -> ToolResult | None:
    match = re.fullmatch(
        r"(?:turn|switch)\s+(?:(?:the|your)\s+)?"
        r"(?:push[-\s]?to[-\s]?talk|hotkey)\s+(on|off)",
        low,
    )
    if match is None:
        match = re.fullmatch(
            r"(?:turn|switch)\s+(on|off)\s+(?:(?:the|your)\s+)?"
            r"(?:push[-\s]?to[-\s]?talk|hotkey)",
            low,
        )
    if match is None:
        match = re.fullmatch(r"hotkey\s+(on|off)", low)
    if match:
        value = match.group(1) == "on"
        config.voice.hotkey_enabled = value
        return _finish(
            config,
            config_file,
            f"Push-to-talk hotkey {'enabled' if value else 'disabled'}.",
            setting="voice.hotkey_enabled",
            value=value,
            restart=True,
        )
    match = re.fullmatch(
        r"(?:enable|disable)\s+(?:(?:the|your)\s+)?"
        r"(?:push[-\s]?to[-\s]?talk|hotkey)",
        low,
    )
    if match:
        value = low.startswith("enable")
        config.voice.hotkey_enabled = value
        return _finish(
            config,
            config_file,
            f"Push-to-talk hotkey {'enabled' if value else 'disabled'}.",
            setting="voice.hotkey_enabled",
            value=value,
            restart=True,
        )
    match = re.fullmatch(
        r"(?:set|change)\s+(?:(?:the|your)\s+)?"
        r"(?:push[-\s]?to[-\s]?talk(?:\s+hotkey)?|hotkey)\s+"
        r"(?:to\s+)?(.+)",
        low,
    )
    if match is None:
        match = re.fullmatch(r"hotkey\s+(?:is|to)\s+(.+)", low)
    if match is None:
        return None
    value = match.group(1).strip().strip("\"'").lower()
    try:
        parse_hotkey(value)
    except HotkeyError:
        return ToolResult.failure(
            "Hotkey must include a modifier and key, for example ctrl+space."
        )
    config.voice.hotkey = value
    return _finish(
        config,
        config_file,
        f"Hotkey set to {value}.",
        setting="voice.hotkey",
        value=value,
        restart=True,
    )


def _set_bubble(
    config: Config,
    config_file: Path | None,
    low: str,
) -> ToolResult | None:
    match = re.fullmatch(
        r"(?:turn|switch)\s+(?:(?:the|your)\s+)?(?:listening\s+)?"
        r"(?:bubble|orb)\s+(on|off)",
        low,
    )
    if match is None:
        match = re.fullmatch(r"(?:bubble|orb)\s+(on|off)", low)
    if match is None:
        match = re.fullmatch(
            r"(?:turn|switch)\s+(on|off)\s+(?:(?:the|your)\s+)?"
            r"(?:listening\s+)?(?:bubble|orb)",
            low,
        )
    if match:
        value = match.group(1) == "on"
        config.desktop.bubble_enabled = value
        return _finish(
            config,
            config_file,
            f"Listening bubble {'enabled' if value else 'disabled'}.",
            setting="desktop.bubble_enabled",
            value=value,
        )
    match = re.fullmatch(
        r"(?:show|hide)\s+(?:(?:the|your)\s+)?(?:listening\s+)?(?:bubble|orb)",
        low,
    )
    if match:
        value = low.startswith("show")
        config.desktop.bubble_enabled = value
        return _finish(
            config,
            config_file,
            f"Listening bubble {'enabled' if value else 'disabled'}.",
            setting="desktop.bubble_enabled",
            value=value,
        )
    match = re.fullmatch(
        r"(?:bubble|orb)\s+(hata\s+do|dikhao|chhupao|band\s+karo|"
        r"on\s+karo|off\s+karo)",
        low,
    )
    if match:
        action = match.group(1)
        value = action in {"dikhao", "on karo"}
        config.desktop.bubble_enabled = value
        return _finish(
            config,
            config_file,
            f"Listening bubble {'enabled' if value else 'disabled'}.",
            setting="desktop.bubble_enabled",
            value=value,
        )
    return None


def _reset_voice(
    config: Config,
    config_file: Path | None,
    low: str,
) -> ToolResult | None:
    if not (
        re.fullmatch(
            r"(?:reset|restore)\s+(?:(?:your|the)\s+)?"
            r"(?:voice|speech|tts)\s+(?:settings|defaults?)",
            low,
        )
        or re.fullmatch(r"(?:reset|restore)\s+(?:the\s+)?default\s+voice", low)
    ):
        return None
    config.voice.auto_speak = False
    config.voice.rate = 1
    config.voice.volume = 100
    config.voice.tts_pitch = 0
    config.voice.voice_name = ""
    config.voice.tts_engine = "piper"
    config.voice.edge_voice = "en-IN-PrabhatNeural"
    config.voice.nsfw_edge_voice = "en-IN-NeerjaExpressiveNeural"
    config.voice.hindi_edge_voice = "hi-IN-MadhurNeural"
    config.voice.nsfw_hindi_edge_voice = "hi-IN-SwaraNeural"
    config.voice.piper_voice = "en_US-lessac-medium"
    config.voice.piper_speaker = None
    config.voice.piper_length_scale = 1.0
    return _finish(
        config,
        config_file,
        "Voice output reset to defaults.",
        setting="voice",
        value="defaults",
    )


def apply_settings_request(
    text: str,
    config: Config,
    *,
    config_file: Path | None = None,
) -> ToolResult | None:
    low = _normalize(text)
    if not low:
        return None
    handlers = (
        _reset_voice,
        _set_auto_speak,
        _set_volume,
        _set_rate,
        _set_pitch,
        _set_voice,
        _set_stt_language,
        _set_stt_model,
        _set_wake,
        _set_hotkey,
        _set_bubble,
    )
    for handler in handlers:
        result = handler(config, config_file, low)
        if result is not None:
            return result
    return None
