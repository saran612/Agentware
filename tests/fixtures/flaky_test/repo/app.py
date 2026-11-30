import time

def work() -> float:
    t0 = time.monotonic()
    time.sleep(0.01)
    return time.monotonic() - t0
