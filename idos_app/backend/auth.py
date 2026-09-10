"""账户系统：注册/登录，JWT 签发与校验（SQLite 存储，密码加盐哈希）。"""
import sqlite3
import hashlib
import os
import json
import time
import jwt
import config

DB_PATH = config.DB_PATH


def _conn():
    conn = sqlite3.connect(DB_PATH)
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
        conn.close()
        return {"ok": False, "msg": "用户名已存在"}
    conn.close()
    return {"ok": True, "token": issue_token(username), "username": username}


def login(username, password):
    conn = _conn()
    row = conn.execute("SELECT salt, pwd_hash FROM users WHERE username=?", (username,)).fetchone()
    conn.close()
    if not row:
        return {"ok": False, "msg": "用户不存在"}
    salt, ph = row
    if _hash(password, salt) != ph:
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
    try:
        conn = _conn()
        conn.execute("INSERT INTO analysis_history (username, code, model, payload) VALUES (?,?,?,?)",
                     (username, code, model, json.dumps(payload, ensure_ascii=False)))
        conn.commit()
        conn.close()
    except Exception as e:
        print("save_history err", e)
