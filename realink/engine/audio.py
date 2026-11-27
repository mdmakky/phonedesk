"""The PC microphone, which carries the caller's voice during a Bluetooth call."""
import subprocess

SOURCE = "@DEFAULT_AUDIO_SOURCE@"


def mic_muted(run=subprocess.run):
    done = run(["wpctl", "get-volume", SOURCE], capture_output=True, text=True, timeout=5)
    return "MUTED" in done.stdout


def set_mic_muted(on, run=subprocess.run):
    run(["wpctl", "set-mute", SOURCE, "1" if on else "0"], capture_output=True, timeout=5)
