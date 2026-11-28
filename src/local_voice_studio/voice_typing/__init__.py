"""System-Wide Voice Typing Engine and Desktop Integration.

Provides background dictation daemon, global shortcut IPC, zero-data-loss
clipboard text injector, and synthesized audio feedback chimes.
"""

from local_voice_studio.voice_typing.chimes import (
    generate_feedback_tone,
    play_feedback_tone,
)
from local_voice_studio.voice_typing.hotkey import Win32HotkeyFilter
from local_voice_studio.voice_typing.injector import TextInjector
from local_voice_studio.voice_typing.ipc import (
    VoiceTypingIPCClient,
    VoiceTypingIPCServer,
    get_default_socket_path,
)
from local_voice_studio.voice_typing.service import (
    VoiceTypingService,
    VoiceTypingState,
    get_voice_typing_service,
)

__all__ = [
    "TextInjector",
    "VoiceTypingIPCClient",
    "VoiceTypingIPCServer",
    "VoiceTypingService",
    "VoiceTypingState",
    "Win32HotkeyFilter",
    "generate_feedback_tone",
    "get_default_socket_path",
    "get_voice_typing_service",
    "play_feedback_tone",
]
