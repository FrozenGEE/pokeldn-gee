"""Session setup shared by the suite."""


def pytest_sessionstart(session):
    """Starts gui.views.sprites' worker pool while threading.Thread is the real one.

    The pool makes its threads on first use; some view tests replace `threading.Thread` in their module
    (which is the module itself), and a sprite the test shows would then try to start a pool thread
    through the fake. Warming the pool once here keeps every later submit on an existing thread.
    """
    from gui.views.sprites import WORKERS
    futures = [WORKERS.submit(lambda: None) for _ in range(WORKERS._max_workers)]
    for future in futures:
        future.result()
