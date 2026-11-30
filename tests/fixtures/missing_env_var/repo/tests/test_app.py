from app import get_dsn

def test_dsn():
    assert get_dsn().startswith("postgres://")
