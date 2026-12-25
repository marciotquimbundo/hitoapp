import http.server, json, math, re, select, socket, struct, sys, threading, time, uuid
RATE = 44100
def tone(seconds, hz):
    n = RATE * seconds
    cycle = b"".join(struct.pack("<h", int(6000 * math.sin(2 * math.pi * hz * i / RATE))) for i in range(RATE))
    data = cycle * seconds
    head = b"RIFF" + struct.pack("<I", 36 + len(data)) + b"WAVEfmt " + struct.pack("<IHHIIHH", 16, 1, 1, RATE, RATE * 2, 2, 16) + b"data" + struct.pack("<I", len(data))
    return head + data
AUDIO = {"a": tone(50, 440), "b": tone(50, 660)}
lock, found, tries, leases = threading.Lock(), set(), {}, {}
def say(*words): print(f"{time.time():.3f}", *words, flush=True)
SEARCH = {"slow": 8, "outage": 6, "scrub": 9, "stuck": 6}
class H(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def log_message(self, *a): pass
    def reply(self, status, body=None, kind="application/json"):
        data = b"" if body is None else json.dumps(body).encode()
        self.send_response(status); self.send_header("Content-Type", kind); self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)
    def gone(self):
        ready, _, _ = select.select([self.connection], [], [], 0)
        return bool(ready) and self.connection.recv(1, socket.MSG_PEEK) == b""
    def body(self): return json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
    def sources(self, rec):
        scenario, _, name = rec.split("-")
        one = lambda i, label, ready=True: {"id": f"{rec}:{i}", "recording_id": rec, "provider": "service", "label": label, "ready": ready, "can_prepare": not ready}
        if name == "a": return [one("s1", "First")]
        if scenario == "dead": return [one("dead", "Dead"), one("s2", "Second")]
        return [one("s1", "First", rec in found)]
    def do_POST(self):
        body = self.body()
        m = re.fullmatch(r"/api/v1/recordings/([^/]+)/sources/resolve", self.path)
        if m:
            rec = m[1]; scenario = rec.split("-")[0]
            with lock: tries[rec] = attempt = tries.get(rec, 0) + 1
            say("search", rec, attempt)
            if scenario == "outage" and attempt == 1: return self.reply(503, {"error": "Unavailable"})
            wait = 25 if scenario == "stuck" and attempt == 1 else SEARCH.get(scenario, 1)
            until = time.time() + wait
            while time.time() < until:
                time.sleep(0.05)
                if self.gone(): say("search-dropped", rec, attempt); self.close_connection = True; return
            found.add(rec); say("search-found", rec, attempt)
            return self.reply(200, {"outcome": "ready", "sources": []})
        if self.path == "/api/v1/playback/leases":
            lease = str(uuid.uuid4()); leases[lease] = body["source_id"]; say("lease", body["source_id"])
            return self.reply(200, {"id": lease, "expires_at": 1900000000})
        self.reply(404, {"error": "Not found"})
    def do_DELETE(self): self.reply(204)
    def do_PUT(self): self.body(); self.reply(404, {"error": "Not found"})
    def do_HEAD(self): self.do_GET()
    def do_GET(self):
        path = self.path.split("?")[0]
        m = re.fullmatch(r"/api/v1/recordings/([^/]+)/playback-sources", path)
        if m: return self.reply(200, self.sources(m[1]))
        m = re.fullmatch(r"/api/v1/playback/leases/([^/]+)/audio", path)
        if m and m[1] in leases:
            source = leases[m[1]]; rec, which = source.split(":")
            if which == "dead": say("audio-refused", source); return self.reply(404, {"error": "Source is not available"})
            data = AUDIO[rec[-1]]; r = re.fullmatch(r"bytes=(\d+)-(\d*)", self.headers.get("Range") or "")
            start, end = (int(r[1]), min(int(r[2]) if r[2] else len(data) - 1, len(data) - 1)) if r else (0, len(data) - 1)
            self.send_response(206 if r else 200); self.send_header("Content-Type", "audio/wav"); self.send_header("Accept-Ranges", "bytes"); self.send_header("Content-Length", str(end - start + 1))
            if r: self.send_header("Content-Range", f"bytes {start}-{end}/{len(data)}")
            self.end_headers()
            if self.command == "GET":
                try: self.wfile.write(data[start:end + 1])
                except OSError: self.close_connection = True
            return
        self.reply(404, {"error": "Not found"})
http.server.ThreadingHTTPServer(("127.0.0.1", 8099), H).serve_forever()
