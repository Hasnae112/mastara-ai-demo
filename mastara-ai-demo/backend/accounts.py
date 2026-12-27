"""Sessions opaques et historique minimal. Ne stocke aucun fichier citoyen."""
import hashlib
import hmac
import os
import re
import secrets
import sqlite3
import time
from contextlib import closing, contextmanager
from pathlib import Path

from backend.contracts import StorageError

ROOT = Path(__file__).resolve().parents[1]
IDLE_LIMIT = 3600
ABSOLUTE_LIMIT = 8 * 3600
RENEW_STEP = 60  # une session active n'est réécrite qu'une fois par minute
LOGIN_WINDOW = 300
LOGIN_ACCOUNT_LIMIT = 5
LOGIN_GLOBAL_LIMIT = 100


@contextmanager
def database():
    path = Path(os.getenv("MASTARA_DB", ROOT / "private" / "mastara.sqlite"))
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(path, timeout=10)
    except (OSError, sqlite3.Error) as error:
        raise StorageError("Base de données indisponible.") from error
    db.row_factory = sqlite3.Row
    try:
        with closing(db), db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY,email TEXT UNIQUE,
                name TEXT,role TEXT CHECK(role IN ('admin','citizen')),salt BLOB,digest BLOB);
            CREATE TABLE IF NOT EXISTS sessions(key TEXT PRIMARY KEY,owner INTEGER,expires REAL);
            CREATE TABLE IF NOT EXISTS history(id INTEGER PRIMARY KEY,owner INTEGER,created TEXT
                DEFAULT CURRENT_TIMESTAMP,procedure TEXT,score INTEGER,summary TEXT);
            CREATE TABLE IF NOT EXISTS links(dependent TEXT, prerequisite TEXT, reference TEXT,
                excerpt TEXT, author INTEGER, updated TEXT DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY(dependent,prerequisite));
            CREATE TABLE IF NOT EXISTS reviews(procedure TEXT PRIMARY KEY,status TEXT,
                note TEXT,author INTEGER,updated TEXT DEFAULT CURRENT_TIMESTAMP);
            CREATE TABLE IF NOT EXISTS review_basis(procedure TEXT PRIMARY KEY,basis TEXT);
            CREATE TABLE IF NOT EXISTS corrections(procedure TEXT PRIMARY KEY,changes TEXT,
                fingerprint TEXT,revision TEXT,author INTEGER,updated TEXT DEFAULT CURRENT_TIMESTAMP);
            CREATE TABLE IF NOT EXISTS catalog_events(id INTEGER PRIMARY KEY,procedure TEXT,action TEXT,
                note TEXT,reference TEXT,detail TEXT,author INTEGER,updated TEXT DEFAULT CURRENT_TIMESTAMP);
            CREATE TABLE IF NOT EXISTS session_limits(key TEXT PRIMARY KEY,absolute REAL);
            CREATE TABLE IF NOT EXISTS login_attempts(email TEXT, attempted REAL);
            CREATE INDEX IF NOT EXISTS login_attempt_time ON login_attempts(attempted);
            CREATE TABLE IF NOT EXISTS login_pending(id TEXT PRIMARY KEY, email TEXT, attempted REAL);
            CREATE TABLE IF NOT EXISTS link_events(id INTEGER PRIMARY KEY, dependent TEXT,
                prerequisite TEXT, action TEXT, reference TEXT, excerpt TEXT,
                author INTEGER, updated TEXT DEFAULT CURRENT_TIMESTAMP);
            """)
            yield db
    except sqlite3.IntegrityError:
        raise
    except sqlite3.Error as error:
        busy = "locked" in str(error) or "busy" in str(error)
        raise StorageError("La base est momentanément occupée. Réessayez dans quelques secondes." if busy else
                           "Base de données indisponible.") from error


def _hash(password, salt):
    return hashlib.scrypt(password.encode(), salt=salt, n=2**15, r=8, p=3, maxmem=67108864)


def _create(email, password, name, role):
    email = email.strip().casefold()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email) or len(email) > 254:
        raise ValueError("Adresse électronique invalide.")
    if not 12 <= len(password) <= 256 or not 1 <= len(name.strip()) <= 100:
        raise ValueError("Nom requis et mot de passe de 12 à 256 caractères.")
    salt = secrets.token_bytes(16)
    try:
        with database() as db:
            db.execute("INSERT INTO users(email,name,role,salt,digest) VALUES(?,?,?,?,?)",
                       (email, name.strip(), role, salt, _hash(password, salt)))
    except sqlite3.IntegrityError:
        raise ValueError("Inscription impossible avec cette adresse.") from None


def register(email, password, name):
    _create(email, password, name, "citizen")


def _key(token):
    return hashlib.sha256(token.encode()).digest()


def open_local_space(role):
    """Profils internes pour cette édition locale, sans formulaire ni mot de passe."""
    names = {"admin": "Administrateur", "citizen": "Citoyen"}
    if role not in names:
        raise ValueError("Espace inconnu")
    token = secrets.token_urlsafe(32)
    now = time.time()
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("INSERT OR IGNORE INTO users(email,name,role,salt,digest) VALUES(?,?,?,?,?)",
                   (role, names[role], role, secrets.token_bytes(16), b""))
        uid = db.execute("SELECT id FROM users WHERE email=? AND role=?", (role, role)).fetchone()["id"]
        db.execute("DELETE FROM session_limits WHERE key IN (SELECT key FROM sessions WHERE expires<=?)", (now,))
        db.execute("DELETE FROM sessions WHERE expires<=?", (now,))
        db.execute("INSERT INTO sessions VALUES(?,?,?)", (_key(token), uid, now + IDLE_LIMIT))
        db.execute("INSERT INTO session_limits VALUES(?,?)", (_key(token), now + ABSOLUTE_LIMIT))
    return token


def login(email, password):
    email = email.strip().casefold()
    if len(email) > 254:
        raise PermissionError("Identifiants incorrects ou connexion temporairement limitée.")
    now = time.time()
    attempt_id = secrets.token_urlsafe(16)
    refusal = "Identifiants incorrects ou connexion temporairement limitée."
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("DELETE FROM login_attempts WHERE attempted<=?", (now - LOGIN_WINDOW,))
        db.execute("DELETE FROM login_pending WHERE attempted<=?", (now - LOGIN_WINDOW,))
        count, account_count = db.execute(
            """SELECT COUNT(*), COALESCE(SUM(email=?),0) FROM (
                   SELECT email FROM login_attempts UNION ALL SELECT email FROM login_pending
               )""", (email,)
        ).fetchone()
        if count >= LOGIN_GLOBAL_LIMIT or account_count >= LOGIN_ACCOUNT_LIMIT:
            raise PermissionError(refusal)
        db.execute("INSERT INTO login_pending VALUES(?,?,?)", (attempt_id, email, now))
        row = db.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
    digest = _hash(password[:257], row["salt"] if row else bytes(16))
    if not row or not hmac.compare_digest(digest, row["digest"]):
        with database() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("""INSERT INTO login_attempts(email,attempted)
                SELECT email,attempted FROM login_pending WHERE id=?""", (attempt_id,))
            db.execute("DELETE FROM login_pending WHERE id=?", (attempt_id,))
        raise PermissionError(refusal)
    token = secrets.token_urlsafe(32)
    now = time.time()
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("DELETE FROM login_pending WHERE id=?", (attempt_id,))
        db.execute("DELETE FROM login_attempts WHERE email=?", (email,))
        db.execute("DELETE FROM session_limits WHERE key IN (SELECT key FROM sessions WHERE expires<=?)", (now,))
        db.execute("DELETE FROM sessions WHERE expires<=?", (now,))
        db.execute("INSERT INTO sessions VALUES(?,?,?)", (_key(token), row["id"], now + IDLE_LIMIT))
        db.execute("INSERT INTO session_limits VALUES(?,?)", (_key(token), now + ABSOLUTE_LIMIT))
    return token


def require(token, role=None, *, renew=True):
    if not isinstance(token, str) or not token:
        raise PermissionError("Accès refusé ou session expirée.")
    with database() as db:
        now = time.time()
        key = _key(token)
        row = db.execute("""SELECT id,email,name,role,expires,absolute
            FROM users JOIN sessions ON owner=id
            LEFT JOIN session_limits USING(key)
            WHERE key=? AND expires>? AND (absolute IS NULL OR absolute>?)""",
                         (key, now, now)).fetchone()
        if not row or (role and row["role"] != role):
            raise PermissionError("Accès refusé ou session expirée.")
        expiry = row["expires"]
        if renew and row["absolute"] is not None:
            wanted = min(max(expiry, now + IDLE_LIMIT), row["absolute"])
            # Sinon simple lecture : aucun verrou d'écriture.
            if wanted - expiry >= RENEW_STEP or expiry < wanted == row["absolute"]:
                db.execute("UPDATE sessions SET expires=? WHERE key=? AND expires<?", (wanted, key, wanted))
                expiry = wanted
        if row["absolute"] is not None:
            expiry = min(expiry, row["absolute"])
        return {**{name: row[name] for name in ("id", "email", "name", "role")},
                "expires_at": float(expiry)}


def logout(token):
    if not token:
        return
    with database() as db:
        db.execute("DELETE FROM sessions WHERE key=?", (_key(token),))
        db.execute("DELETE FROM session_limits WHERE key=?", (_key(token),))


def save_result(token, result):
    owner = require(token, "citizen")["id"]
    with database() as db:
        db.execute("INSERT INTO history(owner,procedure,score,summary) VALUES(?,?,?,?)",
                   (owner, result.procedure_name, result.completeness if result.computable else None,
                    result.summary))


def history(token):
    owner = require(token, "citizen")["id"]
    with database() as db:
        return [dict(r) for r in db.execute("""SELECT created,procedure,score,summary FROM history
            WHERE owner=? ORDER BY id DESC""", (owner,))]


def clear_history(token):
    owner = require(token, "citizen")["id"]
    with database() as db:
        db.execute("DELETE FROM history WHERE owner=?", (owner,))


def _decisions(db):
    return {r["procedure"]: dict(r) for r in db.execute("SELECT * FROM reviews")}


def decisions():
    with database() as db:
        return _decisions(db)


def review_blockers(token, procedure_id):
    from backend import central
    return central.blockers(central.correction(token, procedure_id)["current"])


def review(token, procedure_id, status, note):
    from backend import central
    return central.decide(token, procedure_id, status, note)


if __name__ == "__main__":
    from getpass import getpass
    import argparse
    cli = argparse.ArgumentParser()
    cli.add_argument("--token", action="store_true", help="Ouvrir une session API")
    options = cli.parse_args()
    address = input("Courriel administrateur : ")
    password = getpass("Mot de passe : ")
    if options.token:
        session = login(address, password)
        require(session, "admin")
        print(session)
    else:
        _create(address, password, input("Nom : "), "admin")
        print("Administrateur créé.")
