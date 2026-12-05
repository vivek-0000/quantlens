import os, sqlite3, time, hashlib, secrets, hmac, jwt
from fastapi import APIRouter, Depends, HTTPException, Header
from pydantic import BaseModel

DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
os.makedirs(DIR, exist_ok=True)
DB = os.path.join(DIR, "users.db")
GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID", "")
_kf = os.path.join(DIR, "secret.key")
if not os.path.exists(_kf):
    open(_kf, "w").write(secrets.token_hex(32))
SECRET = os.getenv("JWT_SECRET") or open(_kf).read()
router = APIRouter(prefix="/api/auth")

def _db():
    c = sqlite3.connect(DB)
    c.execute("CREATE TABLE IF NOT EXISTS users(email TEXT PRIMARY KEY, name TEXT, pw TEXT, provider TEXT)")
    return c

def _hash(pw, salt=None):
    salt = salt or secrets.token_hex(16)
    return salt + "$" + hashlib.pbkdf2_hmac("sha256", pw.encode(), salt.encode(), 200_000).hex()

def _check(pw, stored):
    salt = stored.split("$")[0]
    return hmac.compare_digest(_hash(pw, salt), stored)

def _issue(email, name):
    tok = jwt.encode({"sub": email, "name": name, "exp": int(time.time()) + 7 * 86400}, SECRET, "HS256")
    return {"token": tok, "user": {"email": email, "name": name}}

def current_user(authorization: str = Header(default="")):
    try:
        return jwt.decode(authorization.replace("Bearer ", ""), SECRET, algorithms=["HS256"])
    except Exception:
        raise HTTPException(401, "Please sign in")

class Reg(BaseModel):
    email: str
    password: str
    name: str = ""

class Log(BaseModel):
    email: str
    password: str

class Goo(BaseModel):
    credential: str

@router.post("/register")
def register(b: Reg):
    email = b.email.strip().lower()
    if "@" not in email or "." not in email.split("@")[-1]:
        raise HTTPException(400, "Enter a valid email address")
    if len(b.password) < 8:
        raise HTTPException(400, "Password must be at least 8 characters")
    name = b.name.strip() or email.split("@")[0]
    with _db() as c:
        if c.execute("SELECT 1 FROM users WHERE email=?", (email,)).fetchone():
            raise HTTPException(409, "An account with this email already exists. Sign in instead.")
        c.execute("INSERT INTO users VALUES(?,?,?,?)", (email, name, _hash(b.password), "password"))
    return _issue(email, name)

@router.post("/login")
def login(b: Log):
    email = b.email.strip().lower()
    row = _db().execute("SELECT name, pw FROM users WHERE email=?", (email,)).fetchone()
    if not row or not row[1] or not _check(b.password, row[1]):
        raise HTTPException(401, "Incorrect email or password")
    return _issue(email, row[0])

@router.post("/google")
def google(b: Goo):
    if not GOOGLE_CLIENT_ID:
        raise HTTPException(503, "Google sign-in is not configured. Set GOOGLE_CLIENT_ID on the backend.")
    from google.oauth2 import id_token
    from google.auth.transport import requests as greq
    try:
        info = id_token.verify_oauth2_token(b.credential, greq.Request(), GOOGLE_CLIENT_ID)
    except Exception:
        raise HTTPException(401, "Google sign-in could not be verified")
    email, name = info["email"].lower(), info.get("name") or info["email"].split("@")[0]
    with _db() as c:
        if not c.execute("SELECT 1 FROM users WHERE email=?", (email,)).fetchone():
            c.execute("INSERT INTO users VALUES(?,?,?,?)", (email, name, None, "google"))
    return _issue(email, name)

@router.get("/me")
def me(u=Depends(current_user)):
    return {"email": u["sub"], "name": u["name"]}
