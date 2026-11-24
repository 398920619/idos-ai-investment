"""账户系统：注册/登录，JWT 签发与校验（SQLite 存储，密码加盐哈希）。"""
import sqlite3
import hashlib
import hmac
import os
import json
import threading
import time
import jwt
import config

DB_PATH = config.DB_PATH
_AUTH_INIT = set()
_AUTH_LOCK = threading.Lock()


def _conn():
    conn = sqlite3.connect(DB_PATH, timeout=15)
    conn.execute("PRAGMA busy_timeout=15000")
    key = os.path.abspath(str(DB_PATH))
    if key not in _AUTH_INIT or not os.path.exists(DB_PATH):
        with _AUTH_LOCK:
            if key not in _AUTH_INIT or not os.path.exists(DB_PATH):
                try:
                    conn.execute("PRAGMA journal_mode=WAL")
                except sqlite3.OperationalError:
                    pass
                conn.execute("""CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT UNIQUE NOT NULL,
                    salt TEXT NOT NULL,
                    pwd_hash TEXT NOT NULL,
                    plan TEXT DEFAULT 'free',
                    created_at TEXT DEFAULT (datetime('now'))
                )""")
                conn.execute("""CREATE TABLE IF NOT EXISTS analysis_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT NOT NULL,
                    code TEXT,
                    model TEXT,
                    created_at TEXT DEFAULT (datetime('now')),
                    payload TEXT
                )""")
                conn.commit()
                _AUTH_INIT.add(key)
    return conn


def _hash(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"),
                               salt.encode("utf-8"), 100000).hex()


def register(username, password):
    if not username or not password or len(password) < 6:
        return {"ok": False, "msg": "用户名/密码(≥6位)无效"}
    conn = _conn()
    try:
        salt = os.urandom(16).hex()
        ph = _hash(password, salt)
        conn.execute("INSERT INTO users (username, salt, pwd_hash) VALUES (?,?,?)",
                     (username, salt, ph))
        conn.commit()
    except sqlite3.IntegrityError:
        return {"ok": False, "msg": "用户名已存在"}
    finally:
        conn.close()
    return {"ok": True, "token": issue_token(username), "username": username}


def login(username, password):
    conn = _conn()
    try:
        row = conn.execute("SELECT salt, pwd_hash FROM users WHERE username=?", (username,)).fetchone()
    finally:
        conn.close()
    if not row:
        return {"ok": False, "msg": "用户不存在"}
    salt, ph = row
    if not hmac.compare_digest(_hash(password, salt), ph):
        return {"ok": False, "msg": "密码错误"}
    return {"ok": True, "token": issue_token(username), "username": username}


def issue_token(username):
    payload = {"sub": username, "exp": int(time.time()) + config.TOKEN_EXPIRE_HOURS * 3600}
    return jwt.encode(payload, config.JWT_SECRET, algorithm=config.JWT_ALGO)


def verify_token(token):
    try:
        data = jwt.decode(token, config.JWT_SECRET, algorithms=[config.JWT_ALGO])
        return data["sub"]
    except Exception:
        return None


def save_history(username, code, model, payload):
    conn = None
    try:
        conn = _conn()
        conn.execute("INSERT INTO analysis_history (username, code, model, payload) VALUES (?,?,?,?)",
                     (username, code, model, json.dumps(payload, ensure_ascii=False)))
        conn.commit()
    except Exception as e:
        print("save_history err", e)
    finally:
        if conn is not None:
            conn.close()
