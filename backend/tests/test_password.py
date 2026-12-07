import threading
import time

from app.services import auth


def test_at_most_four_hashes_run_at_once(monkeypatch):
    running, peak, lock = 0, 0, threading.Lock()

    def slow_scrypt(*args, **kwargs):
        nonlocal running, peak
        with lock:
            running += 1
            peak = max(peak, running)
        time.sleep(0.05)
        with lock:
            running -= 1
        return b"x"

    monkeypatch.setattr(auth.hashlib, "scrypt", slow_scrypt)
    threads = [threading.Thread(target=auth.hash_password, args=("password",)) for _ in range(12)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert peak == 4


def test_password_round_trip():
    stored = auth.hash_password("correct horse battery", n=2**10)
    assert auth.password_matches("correct horse battery", stored)
    assert not auth.password_matches("wrong horse battery", stored)
