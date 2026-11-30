from app import work

def test_timing():
    assert work() < 0.05
