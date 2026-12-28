import duckdb
import pytest


@pytest.fixture(scope="session")
def db():
    with duckdb.connect("data/homecredit.duckdb", read_only=True) as c:
        yield c


@pytest.fixture
def con(db):
    with db.cursor() as cur:           # one cursor per test: no unfinished results left over
        yield cur
