"""Independent append-only audit service. No Django settings or application DB access."""
import hashlib
import hmac
import json
import os
import secrets
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from uuid import UUID


class IntegrityError(Exception):
    pass


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)


def fingerprint(event):
    return hashlib.sha256(canonical(event).encode()).hexdigest()


class Ledger:
    def __init__(self, directory, key):
        self.path = Path(directory) / 'events.sqlite3'
        if len(key) < 32:
            raise ValueError('Audit signing key must be at least 32 bytes')
        self.key = key

    def sign(self, *values):
        return hmac.new(self.key, canonical(values).encode(), 'sha256').hexdigest()

    def initialize(self):
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        fd = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        os.close(fd)
        with self.connection(write=True) as db:
            db.execute('CREATE TABLE entries(seq INTEGER PRIMARY KEY, uid TEXT UNIQUE NOT NULL, '
                       'payload TEXT NOT NULL, previous TEXT NOT NULL, signature TEXT NOT NULL)')
            for action in ('UPDATE', 'DELETE'):
                db.execute(f"CREATE TRIGGER deny_{action} BEFORE {action} ON entries "
                           "BEGIN SELECT RAISE(ABORT, 'append only'); END")
            db.execute('CREATE TABLE seal(singleton INTEGER PRIMARY KEY CHECK(singleton=1), '
                       'seq INTEGER NOT NULL, signature TEXT NOT NULL, mac TEXT NOT NULL)')
            db.execute('INSERT INTO seal VALUES(1, 0, ?, ?)', ('', self.sign('head', 0, '')))

    @contextmanager
    def connection(self, write=False):
        mode = 'rw' if write else 'ro'
        db = sqlite3.connect(self.path.resolve().as_uri() + '?mode=' + mode, uri=True, timeout=5)
        try:
            with db:
                db.execute('PRAGMA synchronous=FULL')
                db.execute('PRAGMA trusted_schema=OFF')
                db.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
                yield db
        finally:
            db.close()

    def _head(self, db):
        head = db.execute('SELECT seq,signature,mac FROM seal WHERE singleton=1').fetchone()
        last = db.execute('SELECT seq,signature FROM entries ORDER BY seq DESC LIMIT 1').fetchone()
        if (not head or not hmac.compare_digest(head[2], self.sign('head', *head[:2]))
                or (last or (0, '')) != head[:2]):
            raise IntegrityError('Archive head mismatch')
        return head[:2]

    def append(self, events):
        with self.connection(write=True) as db:
            seq, previous = self._head(db)
            for event in events:
                uid = str(UUID(event['archive_id']))
                if uid != event['archive_id']:
                    raise ValueError('Expected canonical event identifier')
                raw = canonical(event)
                found = db.execute('SELECT payload FROM entries WHERE uid=?', (uid,)).fetchone()
                if found:
                    if found[0] != raw:
                        raise IntegrityError('Conflicting event identifier')
                    continue
                seq += 1
                signature = self.sign('event', seq, uid, previous, raw)
                db.execute('INSERT INTO entries VALUES(?,?,?,?,?)', (seq, uid, raw, previous, signature))
                previous = signature
            db.execute('UPDATE seal SET seq=?, signature=?, mac=? WHERE singleton=1',
                       (seq, previous, self.sign('head', seq, previous)))
        return {'count': seq, 'head': previous}

    def verify(self, checkpoint=None):
        with self.connection() as db:
            end = self._head(db)
            seq, previous = 0, ''
            if not isinstance(checkpoint, dict) and checkpoint is not None:
                raise IntegrityError('Invalid checkpoint')
            if checkpoint:
                if (type(checkpoint.get('count')) is not int or checkpoint['count'] < 0 or
                        not isinstance(checkpoint.get('head'), str)):
                    raise IntegrityError('Invalid checkpoint')
                at = checkpoint['count']
                expected = db.execute('SELECT signature FROM entries WHERE seq=?', (at,)).fetchone()
                if (expected or (None,))[0] != checkpoint['head'] and checkpoint != {'count': 0, 'head': ''}:
                    raise IntegrityError('Checkpoint mismatch')
            for number, uid, raw, link, signature in db.execute('SELECT * FROM entries ORDER BY seq'):
                seq += 1
                if (number != seq or previous != link or
                        not hmac.compare_digest(signature, self.sign('event', seq, uid, link, raw))):
                    raise IntegrityError(f'Invalid archive entry {seq}')
                previous = signature
            if (seq, previous) != end:
                raise IntegrityError('Incomplete archive')
        return {'count': seq, 'head': previous}

    def compare(self, hashes):
        with self.connection() as db:
            for uid, digest in hashes.items():
                row = db.execute('SELECT payload FROM entries WHERE uid=?', (uid,)).fetchone()
                if not row or hashlib.sha256(row[0].encode()).hexdigest() != digest:
                    raise IntegrityError('Business audit data differs from archive')
        return {'matched': len(hashes)}


def service_ledger():
    return Ledger(os.environ['AUDIT_STORE_DIR'], Path(os.environ['AUDIT_STORE_KEY_FILE']).read_bytes())


def application(environ, start_response):
    """WSGI collector behind a TLS proxy. Never exposes payloads, keys or SQL."""
    def reply(status, data):
        start_response(status, [('Content-Type', 'application/json'), ('Cache-Control', 'no-store')])
        return [canonical(data).encode()]

    token = os.environ.get('AUDIT_STORE_TOKEN', '')
    if len(token) < 32 or not secrets.compare_digest(
            environ.get('HTTP_AUTHORIZATION', '').encode(), ('Bearer ' + token).encode()):
        return reply('403 Forbidden', {})
    path = environ.get('PATH_INFO')
    if environ.get('REQUEST_METHOD') != 'POST' or path not in ('/append', '/verify', '/compare'):
        return reply('404 Not Found', {})
    try:
        size = int(environ.get('CONTENT_LENGTH') or 0)
        if not 0 < size <= 2_000_000:
            return reply('413 Payload Too Large', {})
        data = json.loads(environ['wsgi.input'].read(size))
        archive = service_ledger()
        if path == '/append':
            if not isinstance(data, list) or not 1 <= len(data) <= 200:
                raise ValueError()
            result = archive.append(data)
        elif path == '/verify':
            result = archive.verify(data)
        else:
            if not isinstance(data, dict) or len(data) > 200:
                raise ValueError()
            result = archive.compare(data)
        return reply('200 OK', result)
    except IntegrityError:
        return reply('409 Conflict', {})
    except (ValueError, TypeError, KeyError, AttributeError, OverflowError, RecursionError):
        return reply('400 Bad Request', {})
    except (OSError, sqlite3.Error):
        return reply('503 Service Unavailable', {})


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('command', choices=['init', 'verify'])
    args = parser.parse_args()
    if args.command == 'init':
        service_ledger().initialize()
    print(canonical(service_ledger().verify()))
