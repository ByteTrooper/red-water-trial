"""Optional offline speech output for browsers without installed voices."""
import ctypes as c
import io
import wave
from http.server import BaseHTTPRequestHandler, HTTPServer

engine = c.CDLL("libespeak-ng.so.1")
rate = engine.espeak_Initialize(2, 0, None, 0)
if rate <= 0:
    raise RuntimeError("No local speech data")
engine.espeak_SetVoiceByName(b"en-us")
engine.espeak_SetParameter(1, 155, 0)
chunks = []

@c.CFUNCTYPE(c.c_int, c.c_void_p, c.c_int, c.c_void_p)
def collect(samples, count, events):
    if samples and count:
        chunks.append(c.string_at(samples, count * 2))
    return 0

engine.espeak_SetSynthCallback(collect)


def speech(data):
    chunks.clear()
    try:
        if engine.espeak_Synth(data, c.c_size_t(len(data)+1), 0, 1, 0, 1, None, None):
            raise RuntimeError("Synthesis failed")
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wav:
            wav.setparams((1, 2, rate, 0, "NONE", "NONE"))
            wav.writeframes(b"".join(chunks))
        return buf.getvalue()
    finally:
        chunks.clear()


class Output(BaseHTTPRequestHandler):
    def do_POST(self):
        origin = self.headers.get("Origin")
        if origin not in ("http://127.0.0.1:8791", "http://localhost:8791") or self.path != "/say":
            return self.send_error(403)
        length = self.headers.get("Content-Length", "")
        if not length.isdecimal() or not 0 < int(length) <= 8192:
            return self.send_error(400)
        try:
            data = self.rfile.read(int(length)).decode("utf8").strip()
            if not data:
                return self.send_error(400)
            result = speech(data.encode("utf8"))
        except (UnicodeError, RuntimeError):
            return self.send_error(400)
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin", origin)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Type", "audio/wav")
        self.send_header("Content-Length", str(len(result)))
        self.end_headers()
        self.wfile.write(result)


if __name__ == "__main__":
    HTTPServer(("127.0.0.1", 8792), Output).serve_forever()
