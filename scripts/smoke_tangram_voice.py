"""Real local speech -> target selection -> visual coaching smoke test."""
import base64
import io
import json
from pathlib import Path
import sys
import threading
import time
from urllib.request import Request, urlopen
import wave
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "server"))
import service
import speech_recognition


def run():
    wav = service.synthesize("Let us make a cat.")
    with wave.open(io.BytesIO(wav), "rb") as reader:
        assert reader.getsampwidth() == 2
        rate, channels = reader.getframerate(), reader.getnchannels()
        samples = np.frombuffer(reader.readframes(reader.getnframes()), dtype="<i2").reshape(-1, channels).mean(axis=1)
    samples = np.interp(np.arange(int(len(samples) * 16000 / rate)) * rate / 16000, np.arange(len(samples)), samples).astype("<i2")
    stream = io.BytesIO()
    with wave.open(stream, "wb") as writer:
        writer.setnchannels(1); writer.setsampwidth(2); writer.setframerate(16000); writer.writeframes(samples.tobytes())
    audio = base64.b64encode(stream.getvalue()).decode()
    server = service.ThreadingHTTPServer(("127.0.0.1", 0), service.Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True); thread.start()
    url = "http://127.0.0.1:" + str(server.server_port)
    headers = {"Content-Type": "application/json"}
    if service.TOKEN: headers["Authorization"] = "Bearer " + service.TOKEN
    def post(path, body, timeout=30):
        with urlopen(Request(url + path, json.dumps(body).encode(), headers), timeout=timeout) as response: return json.load(response)
    try:
        started = time.monotonic()
        transcript = post("/transcribe", {"audioBase64": audio, "language": "en"})
        print(json.dumps({"speech": transcript, "wallMs": round((time.monotonic() - started) * 1000)}), flush=True)
        assert "cat" in transcript["text"].lower()
        body = {"sessionId": "tangram-voice-smoke", "targetId": "", "text": transcript["text"], "imageUnavailable": False,
                "frameId": "synthetic-pieces", "imageBase64": base64.b64encode((ROOT / "server/warmup.jpg").read_bytes()).decode(),
                "task": {"kind": "tangram", "name": "Seven-piece tangram"},
                "foreground": {"mode": "crop_depth", "depthMasked": True, "maxDistanceMetres": .45, "cropX": .12, "cropY": .04, "cropWidth": .76, "cropHeight": .72}}
        started = time.monotonic()
        reply = post("/chat", body)
        print(json.dumps({"coaching": reply, "wallMs": round((time.monotonic() - started) * 1000)}), flush=True)
        assert reply["targetId"] == "cat" and reply["reply"]
        with urlopen(Request(url + "/speak", json.dumps({"text": reply["reply"]}).encode(), headers), timeout=15) as response:
            assert response.read().startswith(b"RIFF")
        print("TANGRAM_VOICE_SMOKE_OK", flush=True)
    finally:
        server.shutdown(); server.server_close(); thread.join()


if __name__ == "__main__": run()
