"""Bounded local SQLite sync benchmark. Never contacts deployed services."""
from time import perf_counter
from statistics import median
from math import ceil
from sqlalchemy import event, func, select
from app.db import engine, SessionLocal
from app.models import Result
from tests.test_platform import API, create, results_for


def test_sync_replay_cost_and_batch_atomicity(client, user):
    iid, profile = create(client, user)
    rows = results_for(client, user, iid, profile)
    assert len(rows) > 10
    url = f'{API}/inspections/{iid}/results/batch'
    reads = []

    def count(conn, cursor, statement, parameters, context, executemany):
        if statement.startswith('SELECT') and 'FROM diagnostic_results' in statement:
            reads.append(1)

    def submit(items):
        return client.post(url, headers=user, json={'results': items})

    first = rows[0]
    conflict = dict(first, message='different')
    assert submit([first, conflict]).status_code == 409
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(Result)) == 0
    payload = [first, *rows]
    ids = [r['id'] for r in payload]
    assert submit(payload).json()['accepted_ids'] == ids
    assert submit([conflict]).status_code == 409
    times = []
    event.listen(engine, 'before_cursor_execute', count)
    try:
        for _ in range(20):
            start = perf_counter()
            assert submit(payload).json()['accepted_ids'] == ids
            times.append((perf_counter() - start) * 1000)
    finally:
        event.remove(engine, 'before_cursor_execute', count)
    print(f'rows={len(payload)} reads={len(reads)} p50={median(times):.1f}ms '
          f'p95={sorted(times)[ceil(.95*len(times))-1]:.1f}ms rps={20000/sum(times):.2f}')
    assert len(reads) == len(times)
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(Result)) == len(rows)
