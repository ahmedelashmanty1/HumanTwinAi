"""Application record store (SQLite stand-in for PostgreSQL 18, same tables in spirit as ERD-1).

Twin versions are append-only: a change always creates a new version (FR16, FR17).
Recommendations keep the twin version they used and become OUTDATED when a relevant input changes (FR39).
Sharing permissions are checked on every dietitian request (FR36, NFR07).
"""
import sqlite3, json, threading, datetime, hashlib, secrets, pathlib

SCHEMA = """
CREATE TABLE IF NOT EXISTS account(user TEXT PRIMARY KEY, email TEXT UNIQUE, role TEXT, name TEXT, password_hash TEXT, salt TEXT);
CREATE TABLE IF NOT EXISTS twin_version(user TEXT, v INTEGER, at TEXT, why TEXT, state TEXT, PRIMARY KEY(user, v));
CREATE TABLE IF NOT EXISTS meal(id INTEGER PRIMARY KEY, user TEXT, at TEXT, meal_time TEXT, items TEXT, source TEXT, v INTEGER, replaced_by INTEGER);
CREATE TABLE IF NOT EXISTS recommendation(id INTEGER PRIMARY KEY, user TEXT, v INTEGER, at TEXT, status TEXT, name TEXT, items TEXT, checks TEXT, msg TEXT, why_outdated TEXT, of_id INTEGER, sig TEXT);
CREATE TABLE IF NOT EXISTS review(id INTEGER PRIMARY KEY, rec_id INTEGER, dietitian TEXT, decision TEXT, reason TEXT, at TEXT, result TEXT, new_rec INTEGER);
CREATE TABLE IF NOT EXISTS feedback(id INTEGER PRIMARY KEY, rec_id INTEGER, user TEXT, adherence TEXT, reason TEXT, energy INTEGER, at TEXT);
CREATE TABLE IF NOT EXISTS comparison(id INTEGER PRIMARY KEY, rec_id INTEGER, v INTEGER, original TEXT, alternative TEXT, at TEXT);
CREATE TABLE IF NOT EXISTS sharing(id INTEGER PRIMARY KEY, user TEXT, dietitian TEXT, scope TEXT, status TEXT, granted_at TEXT, revoked_at TEXT);
CREATE TABLE IF NOT EXISTS chat(id INTEGER PRIMARY KEY, user TEXT, role TEXT, text TEXT, at TEXT);
CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY, at TEXT, actor TEXT, tag TEXT, text TEXT, kind TEXT);
"""
DEMO_ACCOUNTS = [('sara', 'sara@demo.humantwin', 'user', 'Sara', 'sara-demo')]


def now():
    return datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')


def _hash(pw, salt):
    return hashlib.pbkdf2_hmac('sha256', pw.encode(), bytes.fromhex(salt), 200_000).hex()


class Store:
    def __init__(self, path):
        pathlib.Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.lock = threading.RLock()
        self.sessions = {}
        self.db.executescript(SCHEMA)
        self._seed()

    def _seed(self):
        with self.lock:
            for u, e, r, n, pw in DEMO_ACCOUNTS:
                if not self.db.execute('SELECT 1 FROM account WHERE user=?', (u,)).fetchone():
                    s = secrets.token_hex(16)
                    self.db.execute('INSERT INTO account VALUES(?,?,?,?,?,?)', (u, e, r, n, _hash(pw, s), s))
            self.db.commit()

    def reset(self):
        with self.lock:
            for t in ['twin_version', 'meal', 'recommendation', 'review', 'feedback', 'comparison', 'sharing', 'chat', 'audit']:
                self.db.execute(f'DELETE FROM {t}')
            self.db.commit()

    def reset_user(self, user):
        """Clear one account's records (used by the stage demo); other accounts are not touched."""
        with self.lock:
            for t in ['twin_version', 'meal', 'recommendation', 'feedback', 'sharing', 'chat']:
                self.db.execute(f'DELETE FROM {t} WHERE user=?', (user,))
            self.db.execute('DELETE FROM audit WHERE actor=?', (user,))
            self.db.commit()

    def add_account(self, user, email, role, name):
        """Create an account with a random password if it is missing (stage seats sign in by token only)."""
        with self.lock:
            if not self.db.execute('SELECT 1 FROM account WHERE user=?', (user,)).fetchone():
                s = secrets.token_hex(16)
                self.db.execute('INSERT INTO account VALUES(?,?,?,?,?,?)', (user, email, role, name, _hash(secrets.token_hex(16), s), s))
                self.db.commit()

    def token_for(self, user):
        tok = secrets.token_urlsafe(24)
        self.sessions[tok] = user
        return tok

    # ---- accounts (FR01) ----
    def login(self, email, pw):
        with self.lock:
            a = self.db.execute('SELECT * FROM account WHERE email=?', (email.strip().lower(),)).fetchone()
        if not a or _hash(pw, a['salt']) != a['password_hash']:
            return None
        tok = secrets.token_urlsafe(24)
        self.sessions[tok] = a['user']
        return {'token': tok, 'user': a['user'], 'role': a['role'], 'name': a['name']}

    def who(self, tok):
        u = self.sessions.get(tok or '')
        if not u:
            return None
        with self.lock:
            a = self.db.execute('SELECT user, role, name FROM account WHERE user=?', (u,)).fetchone()
        return dict(a) if a else None

    def logout(self, tok):
        self.sessions.pop(tok, None)

    # ---- audit trail ----
    def log(self, actor, tag, text, kind=''):
        with self.lock:
            self.db.execute('INSERT INTO audit(at,actor,tag,text,kind) VALUES(?,?,?,?,?)', (now(), actor, tag, text, kind))
            self.db.commit()

    def audit(self, limit=200):
        with self.lock:
            return [dict(r) for r in self.db.execute('SELECT * FROM audit ORDER BY id DESC LIMIT ?', (limit,))][::-1]

    # ---- twin versions (C4) ----
    def latest(self, user):
        with self.lock:
            r = self.db.execute('SELECT * FROM twin_version WHERE user=? ORDER BY v DESC LIMIT 1', (user,)).fetchone()
        return {**dict(r), 'state': json.loads(r['state'])} if r else None

    def versions(self, user):
        with self.lock:
            return [{**dict(r), 'state': json.loads(r['state'])} for r in self.db.execute('SELECT * FROM twin_version WHERE user=? ORDER BY v', (user,))]

    def new_version(self, user, state, why, signature, dislike_hit):
        with self.lock:
            last = self.latest(user)
            if last and json.dumps(last['state'], sort_keys=True) == json.dumps(state, sort_keys=True):
                return {'v': last['v'], 'unchanged': True, 'outdated': []}
            v = (last['v'] if last else 0) + 1
            self.db.execute('INSERT INTO twin_version VALUES(?,?,?,?,?)', (user, v, now(), why, json.dumps(state)))
            outdated = []
            sig = signature(state)
            for r in self.db.execute("SELECT * FROM recommendation WHERE user=? AND status='RELEASED'", (user,)).fetchall():
                items = json.loads(r['items'] or '[]')
                h = dislike_hit(items, state)
                why_o = ('Her rules or goal changed after this lunch was checked. It must be checked again.' if r['sig'] != sig
                         else f'It contains {h.lower()}, which is now on her dislike list.' if h else None)
                if why_o:
                    self.db.execute("UPDATE recommendation SET status='OUTDATED', why_outdated=? WHERE id=?", (why_o, r['id']))
                    outdated.append(r['id'])
            self.db.commit()
        self.log(user, 'Twin', f'Version v{v} saved: {why}.')
        for o in outdated:
            self.log('system', 'Guard', f'R{o} marked OUTDATED.', 'F')
        return {'v': v, 'unchanged': False, 'outdated': outdated}

    # ---- meals ----
    def save_meal(self, user, items, meal_time, source, v, replaces=None):
        with self.lock:
            cur = self.db.execute('INSERT INTO meal(user,at,meal_time,items,source,v) VALUES(?,?,?,?,?,?)', (user, now(), meal_time, json.dumps(items), source, v))
            if replaces:
                self.db.execute('UPDATE meal SET replaced_by=? WHERE id=? AND user=?', (cur.lastrowid, replaces, user))
            self.db.commit()
            return cur.lastrowid

    def meals(self, user):
        with self.lock:
            return [{**dict(r), 'items': json.loads(r['items'])} for r in self.db.execute('SELECT * FROM meal WHERE user=? ORDER BY id', (user,))]

    # ---- recommendations (C5) ----
    def save_rec(self, user, v, status, pick, msg, rows, of_id=None):
        from safety import signature
        st = self.latest(user)['state']
        with self.lock:
            cur = self.db.execute('INSERT INTO recommendation(user,v,at,status,name,items,checks,msg,of_id,sig) VALUES(?,?,?,?,?,?,?,?,?,?)',
                                  (user, v, now(), status, pick['n'] if pick else None, json.dumps(pick['items'] if pick else []),
                                   json.dumps(pick['cells'] if pick else rows[-1]['cells'] if rows else []), msg, of_id, signature(st)))
            self.db.commit()
            rid = cur.lastrowid
        self.log('coordinator', 'Validator', f'R{rid}: {status}' + (f' ({pick["n"]}, twin v{v}).' if pick else '.'), 'P' if status == 'RELEASED' else 'F')
        return self.rec(rid)

    def rec(self, rid):
        with self.lock:
            r = self.db.execute('SELECT * FROM recommendation WHERE id=?', (rid,)).fetchone()
        return {**dict(r), 'items': json.loads(r['items']), 'checks': json.loads(r['checks'])} if r else None

    def recs(self, user):
        with self.lock:
            return [{**dict(r), 'items': json.loads(r['items']), 'checks': json.loads(r['checks'])} for r in self.db.execute('SELECT * FROM recommendation WHERE user=? ORDER BY id', (user,))]

    def set_status(self, rid, status, why=None):
        with self.lock:
            self.db.execute('UPDATE recommendation SET status=?, why_outdated=COALESCE(?, why_outdated) WHERE id=?', (status, why, rid))
            self.db.commit()

    def rejected_names(self, user):
        with self.lock:
            return [r['name'] for r in self.db.execute("SELECT r.name FROM review v JOIN recommendation r ON r.id=v.rec_id WHERE r.user=? AND v.decision='Reject'", (user,))]

    # ---- feedback, comparisons, reviews ----
    def add(self, table, **kw):
        kw['at'] = now()
        with self.lock:
            cur = self.db.execute(f'INSERT INTO {table}({",".join(kw)}) VALUES({",".join("?" * len(kw))})', [json.dumps(v) if isinstance(v, (list, dict)) else v for v in kw.values()])
            self.db.commit()
            return cur.lastrowid

    def rows(self, sql, *a):
        with self.lock:
            return [dict(r) for r in self.db.execute(sql, a)]

    # ---- sharing (FR36) ----
    def share(self, user, dietitian, scope):
        with self.lock:
            self.db.execute("UPDATE sharing SET status='REVOKED', revoked_at=? WHERE user=? AND dietitian=? AND status='ACTIVE'", (now(), user, dietitian))
            self.db.execute("INSERT INTO sharing(user,dietitian,scope,status,granted_at) VALUES(?,?,?,?,?)", (user, dietitian, json.dumps(scope), 'ACTIVE', now()))
            self.db.commit()
        self.log(user, 'Guard', f'{dietitian} may open: {", ".join(k for k, v in scope.items() if v)}.', 'P')

    def revoke(self, user, dietitian):
        with self.lock:
            self.db.execute("UPDATE sharing SET status='REVOKED', revoked_at=? WHERE user=? AND dietitian=? AND status='ACTIVE'", (now(), user, dietitian))
            self.db.commit()
        self.log(user, 'Guard', f'Permission for {dietitian} withdrawn. Review history kept.', 'P')

    def permission(self, user, dietitian):
        with self.lock:
            r = self.db.execute("SELECT * FROM sharing WHERE user=? AND dietitian=? ORDER BY id DESC LIMIT 1", (user, dietitian)).fetchone()
        return {**dict(r), 'scope': json.loads(r['scope'])} if r else None
