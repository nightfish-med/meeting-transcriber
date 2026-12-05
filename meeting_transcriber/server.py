"""Loopback-only UI. Recordings and results live under the local data directory."""
from __future__ import annotations

import argparse
import io
import json
import mimetypes
import os
import secrets
import shutil
import subprocess
import sys
import threading
import urllib.parse
import uuid
import webbrowser
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import __version__
from . import pipeline as jobs

WEB = jobs.ROOT / "web"
TOKEN = secrets.token_urlsafe(32)
MAX_UPLOAD = 2 * 1024 ** 3
AUDIO_EXTENSIONS = {".wav", ".mp3", ".m4a", ".mp4", ".aac", ".flac", ".ogg", ".aiff", ".caf", ".webm"}


def load_text(folder, name):
    path = folder / name
    return path.read_text(encoding="utf-8") if path.exists() else ""


def allowed_output(name):
    return name in {"whisper.md", "breeze.md", "qwen.md", "corrected.md", "manual.md",
                    "changes.md", "uncertainties.md", "claude-package.md", "corrected.json"}


class Handler(BaseHTTPRequestHandler):
    server_version = "MeetingTranscriber/" + __version__

    def log_message(self, *_):
        pass

    def headers_for(self, kind, size=None, code=200):
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; media-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        if size is not None:
            self.send_header("Content-Length", str(size))

    def reply(self, value, code=200):
        body = json.dumps(value, ensure_ascii=False).encode("utf-8")
        self.headers_for("application/json; charset=utf-8", len(body), code)
        self.end_headers()
        self.wfile.write(body)

    def request_parts(self):
        parsed = urllib.parse.urlsplit(self.path)
        return parsed.path, dict(urllib.parse.parse_qsl(parsed.query))

    def authorized(self, query):
        host = self.headers.get("Host", "")
        allowed_hosts = {f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}"}
        if host not in allowed_hosts:
            return False
        origin = self.headers.get("Origin")
        if origin and origin not in {"http://" + name for name in allowed_hosts}:
            return False
        presented = self.headers.get("X-App-Token") or query.get("token", "")
        return bool(presented) and secrets.compare_digest(presented, TOKEN)

    def body_json(self):
        size = int(self.headers.get("Content-Length", "0"))
        if size > 4 * 1024 ** 2 or size < 0:
            raise ValueError("文字資料過大")
        return json.loads(self.rfile.read(size).decode("utf-8") or "{}")

    def do_GET(self):
        try:
            path, query = self.request_parts()
            if path.startswith("/api/"):
                if not self.authorized(query):
                    return self.reply({"error": "請從啟動程式開啟本機頁面"}, 403)
                return self.api_get(path, query)
            if path == "/":
                body = (WEB / "index.html").read_text(encoding="utf-8").replace("__APP_TOKEN__", TOKEN).encode("utf-8")
                self.headers_for("text/html; charset=utf-8", len(body))
                self.end_headers()
                return self.wfile.write(body)
            static = {"/app.js": "app.js", "/style.css": "style.css"}
            if path not in static:
                return self.reply({"error": "找不到頁面"}, 404)
            source = WEB / static[path]
            body = source.read_bytes()
            self.headers_for(mimetypes.guess_type(source.name)[0] or "application/octet-stream", len(body))
            self.end_headers()
            self.wfile.write(body)
        except (ValueError, FileNotFoundError, KeyError, OSError) as error:
            self.reply({"error": str(error)}, 400)

    def api_get(self, path, query):
        if path == "/api/info":
            return self.reply({"version": __version__, "platform": sys.platform,
                               "ffmpeg": bool(shutil.which("ffmpeg")),
                               "claude": bool(shutil.which("claude") or shutil.which("claude.cmd")),
                               "status": "未經功能與 Mac 實機驗證"})
        if path == "/api/jobs":
            return self.reply({"jobs": jobs.inventory()})
        folder = jobs.folder_for(query.get("id"))
        if path == "/api/session":
            return self.reply({"job": jobs.read_state(folder), "texts": {
                name: load_text(folder, name + ".md") for name in
                ("whisper", "breeze", "qwen", "corrected", "manual", "changes", "uncertainties")},
                "package": (folder / "claude-package.md").exists(),
                "audio": (folder / "audio.wav").exists()})
        if path == "/api/audio":
            return self.audio(folder / "audio.wav")
        if path == "/api/download":
            name = query.get("name", "corrected.md")
            if not allowed_output(name):
                raise ValueError("不允許的輸出檔案")
            source = folder / name
            return self.attachment(source.read_bytes(), name)
        if path == "/api/bundle":
            data = io.BytesIO()
            with zipfile.ZipFile(data, "w", compression=zipfile.ZIP_DEFLATED) as archive:
                for source in folder.iterdir():
                    if source.is_file() and (allowed_output(source.name) or (
                            source.name.startswith("part-") and source.suffix == ".md")):
                        archive.write(source, source.name)
            return self.attachment(data.getvalue(), "transcripts.zip", "application/zip")
        self.reply({"error": "找不到功能"}, 404)

    def attachment(self, body, name, kind="application/octet-stream"):
        self.headers_for(kind, len(body))
        self.send_header("Content-Disposition", "attachment; filename*=UTF-8''" + urllib.parse.quote(name))
        self.end_headers()
        self.wfile.write(body)

    def audio(self, source):
        size = source.stat().st_size
        start, end, code = 0, size - 1, 200
        requested = self.headers.get("Range")
        if requested:
            import re
            match = re.fullmatch(r"bytes=(\d+)-(\d*)", requested)
            if not match:
                return self.reply({"error": "不支援的播放範圍"}, 416)
            start = int(match[1])
            end = min(size - 1, int(match[2])) if match[2] else size - 1
            if start >= size or end < start:
                return self.reply({"error": "播放範圍超出檔案"}, 416)
            code = 206
        self.headers_for("audio/wav", end - start + 1, code)
        self.send_header("Accept-Ranges", "bytes")
        if code == 206:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()
        with source.open("rb") as audio:
            audio.seek(start)
            remaining = end - start + 1
            while remaining:
                block = audio.read(min(65536, remaining))
                if not block:
                    break
                self.wfile.write(block)
                remaining -= len(block)

    def do_POST(self):
        try:
            path, query = self.request_parts()
            if not self.authorized(query):
                return self.reply({"error": "請從啟動程式開啟本機頁面"}, 403)
            if path == "/api/upload":
                return self.upload(query)
            body = self.body_json()
            job_id = body.get("id")
            folder = jobs.folder_for(job_id)
            if path == "/api/start":
                jobs.start(job_id, body)
                return self.reply({"ok": True})
            if path == "/api/pause":
                jobs.cancel(job_id)
                return self.reply({"ok": True})
            if path in ("/api/save", "/api/import"):
                if job_id in jobs.ACTIVE:
                    raise ValueError("請等處理完成或暫停後再改稿")
                text = str(body.get("text", ""))
                if not text.strip():
                    raise ValueError("沒有可儲存的文字")
                existing = folder / "manual.md"
                if existing.exists():
                    backup = folder / ("manual-" + str(__import__("time").time_ns()) + ".md")
                    shutil.copyfile(existing, backup)
                existing.write_text(text, encoding="utf-8")
                jobs.update(folder, state="done", stage="已儲存人工校訂稿", manual=True)
                return self.reply({"ok": True})
            if path == "/api/open-folder":
                if sys.platform == "darwin":
                    subprocess.Popen(["open", str(folder)])
                elif sys.platform == "win32":
                    os.startfile(str(folder))
                else:
                    subprocess.Popen(["xdg-open", str(folder)])
                return self.reply({"ok": True})
            self.reply({"error": "找不到功能"}, 404)
        except (ValueError, FileNotFoundError, KeyError, OSError) as error:
            self.reply({"error": str(error)}, 400)

    def upload(self, query):
        name = Path(query.get("name", "recording.wav").replace("\\", "/")).name
        extension = Path(name).suffix.lower()
        if extension not in AUDIO_EXTENSIONS:
            raise ValueError("請選擇 WAV、MP3、M4A 或其他支援的音訊／影片檔")
        size = int(self.headers.get("Content-Length", "0"))
        if not 0 < size <= MAX_UPLOAD:
            raise ValueError("檔案需介於 1 byte 與 2 GB 之間")
        job_id = uuid.uuid4().hex
        folder = jobs.DATA / job_id
        folder.mkdir(parents=True)
        target = folder / ("source" + extension)
        with target.open("wb") as output:
            remaining = size
            while remaining:
                block = self.rfile.read(min(1024 * 1024, remaining))
                if not block:
                    raise ValueError("檔案傳入中斷，請重新匯入")
                output.write(block)
                remaining -= len(block)
        state = {"id": job_id, "title": name, "source": target.name, "created": jobs.now(),
                 "updated": jobs.now(), "state": "new", "stage": "已匯入", "progress": {}}
        (folder / "state.json").write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
        self.reply(state)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8797)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    jobs.DATA.mkdir(parents=True, exist_ok=True)
    jobs.inventory()
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    server.daemon_threads = True
    url = f"http://127.0.0.1:{server.server_port}/"
    print("中英錄音轉文字 " + __version__)
    print("未經功能／Mac 實機驗證；錄音與成品只存本機。")
    print(url)
    if not args.no_browser:
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        for job_id in list(jobs.ACTIVE):
            jobs.cancel(job_id)
        server.server_close()


if __name__ == "__main__":
    main()
