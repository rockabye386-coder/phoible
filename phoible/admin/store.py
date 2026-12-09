"""Persistence of admin edits to the CLDF dataset (CSV files and sources.bib).

Every write is transactional with respect to the web request: original file contents are
kept in memory and restored if the request's database transaction is aborted.
"""
import csv
import io
import json
import os
import re
import threading
import logging
from pathlib import Path

import transaction

log = logging.getLogger(__name__)
_LOCK = threading.RLock()
REGISTRY = 'admin-additions.json'
TABLES = {
    'languages': 'languages.csv',
    'contributions': 'contributions.csv',
    'parameters': 'parameters.csv',
    'values': 'values.csv',
}
REGISTRY_KEYS = ('languages', 'segments', 'inventories', 'sources', 'families')


class StoreError(Exception):
    pass


class CldfStore:
    """`sync` controls whether edits are mirrored to the CLDF files:

    - 'true':  always (error if the directory is missing),
    - 'false': never, edits only go to the database (e.g. on a host with an ephemeral disk),
    - 'auto':  mirror if the CLDF directory exists, otherwise database only.
    """
    def __init__(self, directory, sync='auto'):
        self.dir = Path(directory).resolve() if directory else None
        sync = str(sync).strip().lower() if sync is not None else 'auto'
        if sync in ('false', '0', 'no', 'off'):
            self.sync = False
        elif sync in ('true', '1', 'yes', 'on'):
            self.sync = True
        else:
            self.sync = self._exists()

    def _exists(self):
        return bool(self.dir) and (self.dir / 'StructureDataset-metadata.json').exists()

    @property
    def available(self):
        return self._exists()

    @property
    def db_only(self):
        return not self.sync

    def _check(self):
        if not self.available:
            raise StoreError(
                'CLDF directory not found ({0}); set phoible.cldf_dir in development.ini'.format(
                    self.dir))

    # -- transaction support -------------------------------------------------------------
    def _backup(self, path):
        """Remember the original content of `path` for the current transaction."""
        txn = transaction.get()
        backups = getattr(txn, '_phoible_backups', None)
        if backups is None:
            backups = {}
            txn._phoible_backups = backups

            def restore(success, backups=backups):
                if success:
                    return
                with _LOCK:
                    for p, content in backups.items():
                        if content is None:
                            if p.exists():
                                p.unlink()
                        else:
                            _atomic_write(p, content)
                    log.warning('restored %s CLDF file(s) after aborted transaction', len(backups))

            txn.addAfterCommitHook(restore)
            txn.addAfterAbortHook(restore, args=(False,))
        if path not in backups:
            backups[path] = path.read_bytes() if path.exists() else None

    # -- CSV -----------------------------------------------------------------------------
    def _path(self, table):
        self._check()
        return self.dir / TABLES[table]

    def header(self, table):
        with self._path(table).open(encoding='utf8', newline='') as f:
            return next(csv.reader(f))

    def rows(self, table):
        with self._path(table).open(encoding='utf8', newline='') as f:
            return list(csv.DictReader(f))

    def ids(self, table):
        if self.db_only:
            return []
        with self._path(table).open(encoding='utf8', newline='') as f:
            r = csv.reader(f)
            next(r)
            return [row[0] for row in r if row]

    def append(self, table, rows):
        if self.db_only:
            return
        if not rows:
            return
        with _LOCK:
            p = self._path(table)
            self._backup(p)
            header = self.header(table)
            for row in rows:
                unknown = set(row) - set(header)
                if unknown:
                    raise StoreError('unknown columns for {0}: {1}'.format(table, unknown))
            raw = p.read_bytes()
            out = io.StringIO(newline='')
            if raw and not raw.endswith(b'\n'):
                out.write('\r\n')
            w = csv.writer(out, lineterminator='\r\n')
            for row in rows:
                w.writerow([_cell(row.get(col)) for col in header])
            with p.open('ab') as f:
                f.write(out.getvalue().encode('utf8'))

    def remove(self, table, ids=None, where=None):
        """Remove rows whose ID is in `ids` or for which `where(row_dict)` is true."""
        if self.db_only:
            return 0
        ids = set(ids or [])
        with _LOCK:
            p = self._path(table)
            self._backup(p)
            with p.open(encoding='utf8', newline='') as f:
                rows = list(csv.reader(f))
            header, keep, removed = rows[0], [rows[0]], 0
            for row in rows[1:]:
                d = dict(zip(header, row))
                if (row and row[0] in ids) or (where and where(d)):
                    removed += 1
                else:
                    keep.append(row)
            if removed:
                out = io.StringIO(newline='')
                csv.writer(out, lineterminator='\r\n').writerows(keep)
                _atomic_write(p, out.getvalue().encode('utf8'))
            return removed

    def replace(self, table, row):
        """Replace the row with the same ID (appends if it does not exist)."""
        if self.db_only:
            return
        with _LOCK:
            self.remove(table, ids=[row['ID']])
            self.append(table, [row])

    # -- BibTeX --------------------------------------------------------------------------
    @property
    def bibpath(self):
        self._check()
        return self.dir / 'sources.bib'

    def append_bib(self, entries):
        """`entries`: list of BibTeX strings."""
        if not entries or self.db_only:
            return
        with _LOCK:
            p = self.bibpath
            self._backup(p)
            text = p.read_text(encoding='utf8')
            add = ''.join('\n' + e.strip() + '\n' for e in entries)
            if text and not text.endswith('\n'):
                add = '\n' + add
            with p.open('a', encoding='utf8') as f:
                f.write(add)

    def remove_bib(self, keys):
        keys = set(keys)
        if not keys or self.db_only:
            return 0
        with _LOCK:
            p = self.bibpath
            self._backup(p)
            text = p.read_text(encoding='utf8')
            # split at the start of entries ("@type{" at beginning of a line)
            parts = re.split(r'(?m)^(?=@\w+\s*\{)', text)
            keep, removed = [], 0
            for i, part in enumerate(parts):
                m = re.match(r'@\w+\s*\{\s*([^,\s]+)\s*,', part)
                if m and m.group(1) in keys:
                    removed += 1
                    continue
                keep.append(part)
            if removed:
                # entries are separated by a blank line which belongs to the preceding entry;
                # if the (new) last entry still carries one, drop it.
                while keep and keep[-1].endswith('\n\n') and keep[-1].strip():
                    keep[-1] = keep[-1][:-1]
                _atomic_write(p, ''.join(keep).encode('utf8'))
            return removed

    # -- registry of things added through the admin --------------------------------------
    @property
    def regpath(self):
        self._check()
        return self.dir / REGISTRY

    def _db_dataset(self):
        from clld.db.meta import DBSession
        from clld.db.models.common import Dataset
        return DBSession.query(Dataset).first()

    def registry(self):
        if self.db_only:
            # no CLDF directory: the list of admin-added items lives in the dataset's jsondata
            ds = self._db_dataset()
            reg = dict((ds.jsondata or {}).get('admin_additions') or {}) if ds else {}
            for k in REGISTRY_KEYS:
                reg[k] = list(reg.get(k, []))
            return reg
        if not self.available or not self.regpath.exists():
            return {k: [] for k in REGISTRY_KEYS}
        reg = json.loads(self.regpath.read_text(encoding='utf8'))
        for k in REGISTRY_KEYS:
            reg.setdefault(k, [])
        return reg

    def register(self, kind, oid, add=True):
        if self.db_only:
            ds = self._db_dataset()
            reg = self.registry()
            if add and oid not in reg[kind]:
                reg[kind].append(oid)
            elif not add and oid in reg[kind]:
                reg[kind].remove(oid)
            data = dict(ds.jsondata or {})
            data['admin_additions'] = reg
            ds.jsondata = data  # assign a new dict so that the change is detected
            return
        with _LOCK:
            p = self.regpath
            self._backup(p)
            reg = self.registry()
            if add and oid not in reg[kind]:
                reg[kind].append(oid)
            elif not add and oid in reg[kind]:
                reg[kind].remove(oid)
            if any(reg[k] for k in REGISTRY_KEYS):
                _atomic_write(p, json.dumps(reg, indent=2, ensure_ascii=False).encode('utf8'))
            elif p.exists():
                p.unlink()  # nothing added through the admin any more

    def is_admin_added(self, kind, oid):
        return oid in self.registry()[kind]


def _cell(v):
    if v is None:
        return ''
    if isinstance(v, bool):
        return 'true' if v else 'false'
    return str(v)


def _atomic_write(path, content):
    tmp = path.with_name('.' + path.name + '.tmp')
    tmp.write_bytes(content)
    os.replace(tmp, path)
