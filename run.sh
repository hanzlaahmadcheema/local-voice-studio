#!/usr/bin/env bash
set -e

# Resolve repository directory
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" &>/dev/null && pwd)"
cd "$SCRIPT_DIR"

# Locate Python interpreter
if [ -n "$CONDA_PREFIX" ] && [ -x "$CONDA_PREFIX/bin/python3" ]; then
    PYTHON_BIN="$CONDA_PREFIX/bin/python3"
elif [ -x "/home/hanzlaahmad/anaconda3/bin/python3" ]; then
    PYTHON_BIN="/home/hanzlaahmad/anaconda3/bin/python3"
elif command -v python3 &>/dev/null; then
    PYTHON_BIN="$(command -v python3)"
else
    echo "Error: Python 3 was not found. Please install Python >= 3.10." >&2
    exit 1
fi

export PYTHONPATH="$SCRIPT_DIR/src:${PYTHONPATH:-}"

# Parse subcommands
case "${1:-}" in
    browser|--browser)
        shift
        echo "Starting Local Voice Studio in browser..."
        exec "$PYTHON_BIN" -m local_voice_studio browser "$@"
        ;;
    gui|--gui)
        shift
        echo "Starting Local Voice Studio GUI..."
        exec "$PYTHON_BIN" -m local_voice_studio.gui.main "$@"
        ;;
    desktop|--desktop)
        shift
        echo "Starting Local Voice Studio Voice Typing Desktop Daemon..."
        exec "$PYTHON_BIN" -m local_voice_studio desktop "$@"
        ;;
    voice-typing)
        shift
        exec "$PYTHON_BIN" -m local_voice_studio voice-typing "$@"
        ;;
    server|--server|web|--web)
        shift
        echo "Starting Local Voice Studio Web & API Server (http://127.0.0.1:8000)..."
        exec "$PYTHON_BIN" -m local_voice_studio.server.app "$@"
        ;;
    cli|--cli)
        shift
        exec "$PYTHON_BIN" -m local_voice_studio "$@"
        ;;
    test|--test)
        shift
        exec "$PYTHON_BIN" -m pytest "$SCRIPT_DIR/tests" "$@"
        ;;
    help)
        echo "Local Voice Studio Launcher"
        echo ""
        echo "Usage: ./run.sh [MODE] [OPTIONS...]"
        echo ""
        echo "Modes:"
        echo "  (no args)             Launch Qt Desktop GUI"
        echo "  browser               Launch Web UI in default browser (127.0.0.1:8000)"
        echo "  gui                   Launch Qt Desktop GUI"
        echo "  desktop               Launch Background Voice Typing Desktop Daemon"
        echo "  server                Launch FastAPI HTTP/WebSocket server (127.0.0.1:8000)"
        echo "  watch [FOLDER]        Watch folder for auto-transcription"
        echo "  cli [COMMAND]...      Run CLI command"
        echo "  test                  Run test suite"
        echo "  help                  Show this help overview"
        echo ""
        echo "CLI commands can also be run directly, e.g.:"
        echo "  ./run.sh info"
        echo "  ./run.sh record -d 5 -o output.wav"
        echo "  ./run.sh transcribe output.wav --model tiny"
        echo "  ./run.sh watch ./audio_in/ -o ./transcripts/"
        echo "  ./run.sh browser"
        echo "  ./run.sh server"
        echo ""
        echo "Underlying CLI Help:"
        exec "$PYTHON_BIN" -m local_voice_studio --help
        ;;
    record|transcribe|batch|info|models|config|system|server|browser|history|benchmark|watch|desktop|voice-typing)
        exec "$PYTHON_BIN" -m local_voice_studio "$@"
        ;;
    "")
        echo "Starting Local Voice Studio GUI..."
        exec "$PYTHON_BIN" -m local_voice_studio.gui.main
        ;;
    *)
        exec "$PYTHON_BIN" -m local_voice_studio "$@"
        ;;
esac
