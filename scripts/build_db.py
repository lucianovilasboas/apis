#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build_db.py — reconstrói db/apis.db a partir de data/apis.csv (fonte versionada).

Útil depois de um clone: o .db não vai para o Git, o CSV sim.
    python3 scripts/build_db.py
"""
import csv
import os
import sqlite3
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.path.join(ROOT, 'db', 'apis.db')
CSV_PATH = os.path.join(ROOT, 'data', 'apis.csv')
SCHEMA = os.path.join(ROOT, 'db', 'schema.sql')

INT_COLS = {'health', 'reliability', 'latency_ms', 'popularidade', 'dead_count',
            'http_status', 'destaque', 'prioridade', 'confianca', 'falhas_seguidas'}
REAL_COLS = {'score'}


def main():
    if not os.path.exists(CSV_PATH):
        raise SystemExit(f'sem {CSV_PATH}')
    if os.path.exists(DB):
        os.remove(DB)
        for suf in ('-wal', '-shm'):
            if os.path.exists(DB + suf):
                os.remove(DB + suf)

    con = sqlite3.connect(DB)
    con.executescript(open(SCHEMA, encoding='utf-8').read())

    rows = list(csv.DictReader(open(CSV_PATH, encoding='utf-8')))
    cols = list(rows[0].keys())
    vals = []
    for r in rows:
        out = []
        for c in cols:
            v = r.get(c, '')
            if c in INT_COLS:
                out.append(int(float(v)) if v not in ('', None) else 0)
            elif c in REAL_COLS:
                out.append(float(v) if v not in ('', None) else 0.0)
            else:
                out.append(v)
        vals.append(out)

    con.executemany(
        f"INSERT OR REPLACE INTO apis ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})", vals)
    con.execute('INSERT INTO varreduras (data, fontes, total_fonte, total_banco, novas, alteracoes) '
                "VALUES (datetime('now','localtime'), '{}', ?, ?, 0, 0)", (len(rows), len(rows)))
    con.commit()
    n = con.execute('SELECT COUNT(*) FROM apis').fetchone()[0]
    print(f'db/apis.db reconstruído com {n} APIs a partir de data/apis.csv')
    con.close()


if __name__ == '__main__':
    sys.exit(main())
