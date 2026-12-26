import os, re, json, time, secrets, sqlite3, asyncio
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlparse, parse_qs
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import HTMLResponse, StreamingResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

BASE = Path(__file__).parent
STATIC_DIR = BASE / "static"
STATIC_DIR.mkdir(parents=True, exist_ok=True)

DB_PATH = os.getenv("DATABASE_PATH", str(BASE / "data.sqlite3"))
Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)

MAX_QUEUE = int(os.getenv("MAX_QUEUE", "150"))
ROOM_TTL = int(os.getenv("ROOM_TTL_HOURS", "36")) * 3600

FALLBACK_HTML = """
<!DOCTYPE html>
<html lang="th">
<head>
  <meta charset="UTF-8">
  <title>TING KARAOKE PARTY 2027</title>
  <style>
    body { font-family: sans-serif; background: #111; color: #fff; text-align: center; padding: 50px; }
    .box { max-width: 500px; margin: auto; padding: 30px; border: 1px solid #333; border-radius: 12px; background: #1a1a1a; }
    code { background: #333; padding: 2px 6px; border-radius: 4px; color: #ffcc00; }
  </style>
</head>
<body>
  <div class="box">
    <h2>✅ เซิร์ฟเวอร์ทำงานปกติแล้ว!</h2>
    <p>แต่ยังไม่พบไฟล์ <code>static/index.html</code></p>
    <p>กรุณาแตกไฟล์ <code>TING_KARAOKE_PARTY_2027.zip</code> และอัปโหลดโฟลเดอร์ <code>static</code> ขึ้นไปบน GitHub ให้อยู่ระดับเดียวกับ <code>app.py</code></p>
  </div>
</body>
</html>
"""

def serve_index():
    index_file = STATIC_DIR / "index.html"
    if index_file.exists():
        return index_file.read_text(encoding="utf-8")
    return FALLBACK_HTML

def db():
    conn = sqlite3.connect(DB_PATH, timeout=15)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with db() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS rooms(
          id TEXT PRIMARY KEY, name TEXT NOT NULL, admin_hash TEXT NOT NULL,
          created REAL NOT NULL, updated REAL NOT NULL, is_open INTEGER NOT NULL DEFAULT 1,
          current_song TEXT, current_started REAL, playback TEXT NOT NULL DEFAULT 'playing'
        );
        CREATE TABLE IF NOT EXISTS guests(
          token TEXT PRIMARY KEY, room_id TEXT NOT NULL, nickname TEXT NOT NULL,
          created REAL NOT NULL, FOREIGN KEY(room_id) REFERENCES rooms(id)
        );
        CREATE TABLE IF NOT EXISTS songs(
          id TEXT PRIMARY KEY, room_id TEXT NOT NULL, guest_token TEXT NOT NULL,
          nickname TEXT NOT NULL, title TEXT NOT NULL, video_id TEXT NOT NULL,
          added REAL NOT NULL, status TEXT NOT NULL DEFAULT 'waiting'
        );
        CREATE INDEX IF NOT EXISTS songs_room_status ON songs(room_id,status,added);
        """)
        c.execute("DELETE FROM rooms WHERE updated < ?", (time.time()-ROOM_TTL,))
        c.commit()

@asynccontextmanager
async def lifespan(app):
    init_db()
    yield

app = FastAPI(title="TING KARAOKE PARTY 2027", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

def hash_pin(pin, salt=None):
    import hashlib
    salt = salt or secrets.token_hex(16)
    digest = hashlib.scrypt(pin.encode(), salt=salt.encode(), n=2**14, r=8, p=1).hex()
    return salt + "$" + digest

def verify_pin(pin, stored):
    import hashlib, hmac
    try:
        salt, digest = stored.split("$", 1)
        check = hashlib.scrypt(pin.encode(), salt=salt.encode(), n=2**14, r=8, p=1).hex()
        return hmac.compare_digest(check, digest)
    except Exception:
        return False

def get_room(room_id):
    with db() as c:
        row = c.execute("SELECT * FROM rooms WHERE id=?", (room_id,)).fetchone()
    if not row: raise HTTPException(404, "ไม่พบห้องนี้")
    if not row["is_open"]: raise HTTPException(410, "ห้องนี้ปิดแล้ว")
    return dict(row)

def guest(request, room_id):
    token = request.cookies.get("ting_guest")
    if not token: raise HTTPException(401, "กรุณาเข้าห้องด้วยชื่อเล่นก่อน")
    with db() as c:
        row = c.execute("SELECT * FROM guests WHERE token=? AND room_id=?", (token, room_id)).fetchone()
    if not row: raise HTTPException(401, "เซสชันหมดอายุ กรุณาเข้าห้องใหม่")
    return dict(row)

def admin_ok(request, room):
    pin = request.cookies.get("ting_admin_pin")
    return bool(pin and verify_pin(pin, room["admin_hash"]))

def video_id(url):
    try:
        u = urlparse(url.strip())
        host = (u.hostname or "").lower()
        if host in ("youtu.be", "www.youtu.be"):
            vid = u.path.strip("/").split("/")[0]
        elif host.endswith("youtube.com") or host.endswith("youtube-nocookie.com"):
            if u.path == "/watch": vid = parse_qs(u.query).get("v", [""])[0]
            elif u.path.startswith(("/shorts/", "/embed/", "/live/")): vid = u.path.split("/")[2]
            else: vid = ""
        else: return None
        return vid if re.fullmatch(r"[A-Za-z0-9_-]{11}", vid or "") else None
    except Exception: return None

def snapshot(room_id):
    with db() as c:
        room = c.execute("SELECT id,name,is_open,current_song,current_started,playback FROM rooms WHERE id=?", (room_id,)).fetchone()
        if not room: raise HTTPException(404, "ไม่พบห้อง")
        songs = c.execute("SELECT id,nickname,title,video_id,added,status FROM songs WHERE room_id=? AND status IN ('waiting','playing') ORDER BY CASE status WHEN 'playing' THEN 0 ELSE 1 END, added", (room_id,)).fetchall()
    return {"room": dict(room), "songs": [dict(s) for s in songs]}

class CreateRoom(BaseModel):
    name: str = Field(min_length=2, max_length=40)
    pin: str = Field(min_length=4, max_length=32)

class JoinRoom(BaseModel):
    nickname: str = Field(min_length=1, max_length=24)

class AddSong(BaseModel):
    url: str = Field(min_length=8, max_length=500)

class AdminAction(BaseModel):
    pin: str = Field(min_length=4, max_length=32)
    action: str
    song_id: str | None = None
    order: list[str] | None = None

@app.get("/", response_class=HTMLResponse)
async def home():
    return serve_index()

@app.get("/r/{room_id}", response_class=HTMLResponse)
async def guest_page(room_id: str):
    return serve_index()

@app.get("/host/{room_id}", response_class=HTMLResponse)
async def host_page(room_id: str):
    return serve_index()

@app.post("/api/rooms")
async def create_room(data: CreateRoom, request: Request):
    room_id = secrets.token_urlsafe(5).replace("-", "").replace("_", "")[:7].upper()
    now = time.time()
    with db() as c:
        c.execute("INSERT INTO rooms(id,name,admin_hash,created,updated) VALUES(?,?,?,?,?)",
                  (room_id, data.name.strip(), hash_pin(data.pin), now, now))
        c.commit()
    response = JSONResponse({"room_id": room_id, "name": data.name.strip(), "host_url": f"/host/{room_id}", "guest_url": f"/r/{room_id}"})
    response.set_cookie("ting_admin_pin", data.pin, httponly=True, samesite="strict", secure=request.url.scheme == "https", max_age=86400*3)
    return response

@app.post("/api/rooms/{room_id}/join")
async def join(room_id: str, data: JoinRoom, request: Request):
    get_room(room_id)
    token = secrets.token_urlsafe(32)
    nickname = data.nickname.strip()
    if not nickname: raise HTTPException(400, "กรุณาใส่ชื่อเล่น")
    with db() as c:
        c.execute("INSERT INTO guests(token,room_id,nickname,created) VALUES(?,?,?,?)", (token, room_id, nickname, time.time()))
        c.execute("UPDATE rooms SET updated=? WHERE id=?", (time.time(), room_id))
        c.commit()
    res = JSONResponse({"ok": True, "nickname": nickname})
    res.set_cookie("ting_guest", token, httponly=True, samesite="strict", secure=request.url.scheme == "https", max_age=86400*3)
    return res

@app.get("/api/rooms/{room_id}")
async def room_state(room_id: str, request: Request):
    get_room(room_id)
    state = snapshot(room_id)
    token = request.cookies.get("ting_guest")
    with db() as c:
        g = c.execute("SELECT nickname FROM guests WHERE token=? AND room_id=?", (token,room_id)).fetchone() if token else None
    state["joined"] = bool(g)
    state["nickname"] = g["nickname"] if g else ""
    return state

@app.post("/api/rooms/{room_id}/songs")
async def add_song(room_id: str, data: AddSong, request: Request):
    get_room(room_id)
    g = guest(request, room_id)
    vid = video_id(data.url)
    if not vid: raise HTTPException(400, "ลิงก์นี้ไม่ใช่ YouTube URL ที่รองรับ")
    with db() as c:
        waiting = c.execute("SELECT COUNT(*) n FROM songs WHERE room_id=? AND status='waiting'", (room_id,)).fetchone()["n"]
        if waiting >= MAX_QUEUE: raise HTTPException(429, "คิวเพลงเต็มแล้ว")
        count = c.execute("SELECT COUNT(*) n FROM songs WHERE room_id=? AND guest_token=? AND status IN ('waiting','playing')", (room_id,g["token"])).fetchone()["n"]
        if count >= 5: raise HTTPException(429, "เพิ่มได้สูงสุด 5 เพลงต่อคน")
        song_id = secrets.token_hex(8)
        c.execute("INSERT INTO songs(id,room_id,guest_token,nickname,title,video_id,added) VALUES(?,?,?,?,?,?,?)",
                  (song_id,room_id,g["token"],g["nickname"],"YouTube video",vid,time.time()))
        c.execute("UPDATE rooms SET updated=? WHERE id=?", (time.time(),room_id))
        c.commit()
    return {"ok": True, "song_id": song_id}

@app.delete("/api/rooms/{room_id}/songs/{song_id}")
async def remove_song(room_id: str, song_id: str, request: Request):
    g = guest(request, room_id)
    with db() as c:
        cur = c.execute("DELETE FROM songs WHERE id=? AND room_id=? AND guest_token=? AND status='waiting'", (song_id,room_id,g["token"]))
        c.commit()
    if not cur.rowcount: raise HTTPException(404, "ลบเพลงนี้ไม่ได้")
    return {"ok": True}

@app.post("/api/rooms/{room_id}/admin")
async def admin_action(room_id: str, data: AdminAction, request: Request):
    room = get_room(room_id)
    if not verify_pin(data.pin, room["admin_hash"]):
        raise HTTPException(403, "รหัสผู้ดูแลไม่ถูกต้อง")
    with db() as c:
        if data.action == "skip":
            c.execute("UPDATE songs SET status='done' WHERE room_id=? AND status='playing'", (room_id,))
            nxt = c.execute("SELECT id FROM songs WHERE room_id=? AND status='waiting' ORDER BY added LIMIT 1", (room_id,)).fetchone()
            if nxt: c.execute("UPDATE songs SET status='playing' WHERE id=?", (nxt["id"],))
            c.execute("UPDATE rooms SET current_song=?,current_started=?,updated=? WHERE id=?", (nxt["id"] if nxt else None,time.time(),time.time(),room_id))
        elif data.action == "clear":
            c.execute("DELETE FROM songs WHERE room_id=? AND status='waiting'", (room_id,))
        elif data.action == "close":
            c.execute("UPDATE rooms SET is_open=0,updated=? WHERE id=?", (time.time(),room_id))
        elif data.action == "pause":
            c.execute("UPDATE rooms SET playback='paused',updated=? WHERE id=?", (time.time(),room_id))
        elif data.action == "play":
            c.execute("UPDATE rooms SET playback='playing',updated=? WHERE id=?", (time.time(),room_id))
        elif data.action == "remove" and data.song_id:
            c.execute("DELETE FROM songs WHERE id=? AND room_id=? AND status='waiting'", (data.song_id,room_id))
        elif data.action == "start" and data.song_id:
            c.execute("UPDATE songs SET status='done' WHERE room_id=? AND status='playing'", (room_id,))
            c.execute("UPDATE songs SET status='playing' WHERE id=? AND room_id=? AND status='waiting'", (data.song_id,room_id))
            c.execute("UPDATE rooms SET current_song=?,current_started=?,updated=? WHERE id=?", (data.song_id,time.time(),time.time(),room_id))
        else:
            raise HTTPException(400, "คำสั่งไม่ถูกต้อง")
        c.commit()
    return {"ok": True, "state": snapshot(room_id)}

@app.get("/api/rooms/{room_id}/events")
async def events(room_id: str):
    get_room(room_id)
    async def stream():
        last = None
        while True:
            try:
                state = snapshot(room_id)
                encoded = json.dumps(state, ensure_ascii=False, separators=(",",":"))
                if encoded != last:
                    yield f"event: state\ndata: {encoded}\n\n"
                    last = encoded
                else:
                    yield ": keepalive\n\n"
                await asyncio.sleep(1.5)
            except asyncio.CancelledError:
                break
            except Exception:
                yield "event: room_closed\ndata: {}\n\n"
                break
    return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control":"no-cache","X-Accel-Buffering":"no"})

@app.get("/health")
async def health():
    return {"ok": True, "app": "TING KARAOKE PARTY 2027"}

@app.get("/api/qr/{room_id}")
async def qr_image(room_id: str, request: Request):
    get_room(room_id)
    import io, qrcode
    url = str(request.base_url).rstrip("/") + f"/r/{room_id}"
    img = qrcode.make(url)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return Response(buf.getvalue(), media_type="image/png", headers={"Cache-Control":"no-store"})
