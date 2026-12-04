"""Local CPU speech recognition; audio is held in memory and never saved."""
import base64
import io
import threading
import wave
from pathlib import Path
import numpy as np

MODEL_PATH = Path(__file__).resolve().parents[1] / ".tools" / "models" / "whisper-base"
_model = None
_load_lock = threading.Lock()


def get_model():
    global _model
    with _load_lock:
        if _model is None:
            from faster_whisper import WhisperModel
            _model = WhisperModel(str(MODEL_PATH), device="cpu", compute_type="int8", cpu_threads=4, local_files_only=True)
    return _model


def decode_audio(encoded):
    raw = base64.b64decode(encoded, validate=True)
    if len(raw) > 400_000: raise ValueError("Voice clip too large")
    try:
        with wave.open(io.BytesIO(raw), "rb") as audio:
            if audio.getnchannels() != 1 or audio.getsampwidth() != 2 or audio.getframerate() != 16000:
                raise ValueError("Expected 16 kHz mono PCM16 WAV")
            frames = audio.getnframes()
            if not 4000 <= frames <= 160000: raise ValueError("Record between 0.25 and 10 seconds")
            pcm = audio.readframes(frames)
            if len(pcm) != frames * 2: raise ValueError("Truncated audio")
            samples = np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768
    except (wave.Error, EOFError) as error:
        raise ValueError("Invalid WAV audio") from error
    return samples


def transcribe(encoded, language="en"):
    samples = decode_audio(encoded)
    if float(np.sqrt(np.mean(samples ** 2))) < 0.003:
        return {"text": "", "language": language or "unknown"}
    segments, info = get_model().transcribe(samples, beam_size=1, language=language or None, vad_filter=True,
                                           condition_on_previous_text=False, without_timestamps=True,
                                           vad_parameters={"min_silence_duration_ms": 350})
    text = " ".join(segment.text.strip() for segment in segments if segment.no_speech_prob < 0.65 and segment.avg_logprob > -1.2)
    return {"text": text[:500], "language": info.language}
