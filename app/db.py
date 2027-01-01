"""Local durable queue: SQLite transactions serialize credit and job mutations."""
import os, sqlite3, time, secrets, hashlib
from contextlib import contextmanager
from pathlib import Path

DB = Path(os.environ.get("DB_PATH", "data/demo.sqlite"))
SCHEMA = """
CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY, token_hash TEXT UNIQUE NOT NULL,
 balance INTEGER NOT NULL CHECK(balance>=0), reserved INTEGER NOT NULL CHECK(reserved BETWEEN 0 AND balance));
CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id),
 idem TEXT NOT NULL, prompt TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('queued','running','succeeded','failed')),
 attempts INTEGER DEFAULT 0, lease TEXT, lease_until REAL, created REAL NOT NULL, updated REAL NOT NULL,
 fail INTEGER NOT NULL DEFAULT 0, result TEXT, UNIQUE(user_id,idem));
CREATE INDEX IF NOT EXISTS queue_index ON jobs(status,created);
CREATE TABLE IF NOT EXISTS heartbeats(worker TEXT PRIMARY KEY, updated REAL NOT NULL);
"""
def connect():
    DB.parent.mkdir(parents=True, exist_ok=True)
    c=sqlite3.connect(DB,timeout=10,isolation_level=None)
    c.row_factory=sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    c.execute("PRAGMA busy_timeout=10000")
    return c

def init():
    os.umask(0o077)  # private DB/WAL and newly created directories
    with connect() as c:
        c.execute("PRAGMA journal_mode=WAL")
        c.executescript(SCHEMA)
    os.chmod(DB,0o600)

@contextmanager
def txn():
    c=connect()
    try:
        c.execute("BEGIN IMMEDIATE")
        yield c
        c.commit()
    except BaseException:
        c.rollback()
        raise
    finally:
        c.close()

def token_hash(token): return hashlib.sha256(token.encode()).hexdigest()

def signup():
    uid=secrets.token_hex(12); token=secrets.token_urlsafe(32)
    with txn() as c:
        c.execute("INSERT INTO users VALUES(?,?,100,0)",(uid,token_hash(token)))
    return uid, token

def user(token):
    if not token: return None
    with connect() as c:
        return c.execute("SELECT id,balance,reserved FROM users WHERE token_hash=?",(token_hash(token),)).fetchone()

def enqueue(uid,idem,prompt,fail):
    with txn() as c:
        found=c.execute("SELECT id,prompt,fail FROM jobs WHERE user_id=? AND idem=?",(uid,idem)).fetchone()
        if found:
            if found["prompt"]!=prompt or bool(found["fail"])!=fail: raise ValueError("Idempotency key already used for different input")
            return found["id"],False
        if not c.execute("UPDATE users SET reserved=reserved+1 WHERE id=? AND balance-reserved>=1",(uid,)).rowcount:
            raise ValueError("Insufficient available credits")
        job=secrets.token_hex(16); now=time.time()
        c.execute("INSERT INTO jobs(id,user_id,idem,prompt,status,created,updated,fail) VALUES(?,?,?,?,'queued',?,?,?)",
                  (job,uid,idem,prompt,now,now,int(fail)))
        return job,True

def heartbeat(name):
    with txn() as c: c.execute("INSERT INTO heartbeats VALUES(?,?) ON CONFLICT(worker) DO UPDATE SET updated=excluded.updated",(name,time.time()))

def claim():
    now=time.time()
    with txn() as c:
        stale=c.execute("SELECT id,user_id,attempts FROM jobs WHERE status='running' AND lease_until<?",(now,)).fetchall()
        for j in stale:
            if j["attempts"]>=3:
                c.execute("UPDATE jobs SET status='failed',lease=NULL,lease_until=NULL,updated=? WHERE id=?",(now,j["id"]))
                c.execute("UPDATE users SET reserved=reserved-1 WHERE id=?",(j["user_id"],))
            else: c.execute("UPDATE jobs SET status='queued',lease=NULL,lease_until=NULL,updated=? WHERE id=?",(now,j["id"]))
        j=c.execute("SELECT * FROM jobs WHERE status='queued' ORDER BY created LIMIT 1").fetchone()
        if not j: return None
        lease=secrets.token_hex(16)
        c.execute("UPDATE jobs SET status='running',attempts=attempts+1,lease=?,lease_until=?,updated=? WHERE id=?",
                  (lease,now+120,now,j["id"]))
        return dict(j)|{"lease":lease,"attempts":j["attempts"]+1}

def finish(j,success):
    with txn() as c:
        row=c.execute("SELECT * FROM jobs WHERE id=? AND status='running' AND lease=?",(j["id"],j["lease"])).fetchone()
        if not row: return "stale_lease"
        if success:
            state="succeeded"
            c.execute("UPDATE users SET balance=balance-1,reserved=reserved-1 WHERE id=?",(row["user_id"],))
        elif row["attempts"]<3: state="queued"
        else:
            state="failed"
            c.execute("UPDATE users SET reserved=reserved-1 WHERE id=?",(row["user_id"],))
        c.execute("UPDATE jobs SET status=?,lease=NULL,lease_until=NULL,updated=?,result=? WHERE id=?",
                  (state,time.time(),"synthetic video ready" if success else None,row["id"]))
        return state

def read_job(uid,jid):
    with connect() as c:
        r=c.execute("SELECT id,status,attempts,created,updated,result FROM jobs WHERE user_id=? AND id=?",(uid,jid)).fetchone()
        return dict(r) if r else None

def snapshot():
    with connect() as c:
        counts={r["status"]:r["n"] for r in c.execute("SELECT status,COUNT(*) n FROM jobs GROUP BY status")}
        latest=c.execute("SELECT MAX(updated) FROM heartbeats").fetchone()[0]
    return {"queued":counts.get("queued",0),"running":counts.get("running",0),
            "succeeded":counts.get("succeeded",0),"failed":counts.get("failed",0),
            "worker_age_seconds":round(time.time()-latest,2) if latest else None}
