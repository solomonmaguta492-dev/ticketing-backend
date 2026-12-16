import uuid
import pytest


class FakeDocSnapshot:
    def __init__(self, doc_id: str, data: dict | None):
        self.id = doc_id
        self._data = dict(data) if data is not None else None
        self.exists = data is not None

    def to_dict(self):
        return dict(self._data) if self._data is not None else None


class FakeDocRef:
    def __init__(self, store: dict, doc_id: str):
        self._store = store
        self.id = doc_id

    def get(self, transaction=None):
        return FakeDocSnapshot(self.id, self._store.get(self.id))

    def set(self, data: dict):
        self._store[self.id] = dict(data)

    def update(self, data: dict):
        self._store[self.id].update(data)

    def delete(self):
        self._store.pop(self.id, None)


class FakeQuery:
    def __init__(self, store: dict, filters=None, limit_val=None):
        self._store = store
        self._filters = filters or []
        self._limit = limit_val

    def where(self, field: str, op: str, value):
        return FakeQuery(self._store, self._filters + [(field, op, value)], self._limit)

    def limit(self, count: int):
        return FakeQuery(self._store, self._filters, count)

    def stream(self):
        results = []
        for doc_id, data in list(self._store.items()):
            if all(op == "==" and data.get(f) == val for f, op, val in self._filters):
                results.append(FakeDocSnapshot(doc_id, data))
                if self._limit and len(results) >= self._limit:
                    break
        return results


class FakeCollection(FakeQuery):
    def __init__(self, store: dict):
        super().__init__(store)

    def document(self, doc_id: str | None = None):
        return FakeDocRef(self._store, doc_id or uuid.uuid4().hex[:20])

    def add(self, data: dict):
        doc_id = uuid.uuid4().hex[:20]
        self._store[doc_id] = dict(data)
        return None, FakeDocRef(self._store, doc_id)


class FakeTransaction:
    # Writes are held until commit, like a real Firestore transaction
    def __init__(self):
        self._writes = []

    def get(self, doc_ref):
        return doc_ref.get(transaction=self)

    def update(self, doc_ref, data: dict):
        self._writes.append(lambda: doc_ref.update(data))

    def set(self, doc_ref, data: dict):
        self._writes.append(lambda: doc_ref.set(data))

    def commit(self):
        for write in self._writes:
            write()
        self._writes.clear()


class FakeFirestore:
    def __init__(self):
        self._collections: dict[str, dict] = {}

    def collection(self, name: str):
        if name not in self._collections:
            self._collections[name] = {}
        return FakeCollection(self._collections[name])

    def transaction(self):
        return FakeTransaction()


@pytest.fixture()
def fake_db(monkeypatch):
    db = FakeFirestore()

    def fake_run_in_transaction(func, *args):
        # Same logic as the real helper, minus firestore.transactional
        transaction = db.transaction()
        result = func(transaction, *args)
        transaction.commit()
        return result

    monkeypatch.setattr("app.firebase_config.db", db)
    monkeypatch.setattr("app.auth.db", db)
    monkeypatch.setattr("app.routers.auth.db", db)
    monkeypatch.setattr("app.routers.events.db", db)
    monkeypatch.setattr("app.routers.bookings.db", db)
    monkeypatch.setattr(
        "app.routers.bookings.run_in_transaction", fake_run_in_transaction
    )
    return db