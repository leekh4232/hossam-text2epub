"""한 번만 실행: 두 번째 실행은 자리를 얻지 못하고 첫 실행에 창 띄우기를 알린다."""
import os
import shutil
import subprocess
import sys
import tempfile
import uuid

import pytest
from PySide6.QtCore import QThread
from PySide6.QtWidgets import QApplication, QWidget

from txt2epub import app as app_module
from txt2epub import single

only_mac = pytest.mark.skipif(sys.platform != "darwin", reason="맥에서만 생기는 문제")

# 시험이 끝나도 자리를 살려 둔다. 파이썬이 먼저 지우면 Qt 가 늦게 오는 신호를 지운 객체에 보낼 수 있다
_kept = []


@pytest.fixture(autouse=True)
def _home(monkeypatch):
    """잠금 파일을 사용자의 홈 폴더에 만들지 않게 한다. 맥의 소켓 경로는 104바이트까지라 짧은 폴더를 쓴다."""
    if sys.platform != "darwin":
        yield
        return
    home = tempfile.mkdtemp(prefix="t2e-", dir="/tmp")
    monkeypatch.setenv("HOME", home)
    yield
    shutil.rmtree(home, ignore_errors=True)


def _app():
    return QApplication.instance() or QApplication([])


def _pump(app, until, tries=50):
    for _ in range(tries):
        app.processEvents()
        if until():
            return True
        QThread.msleep(20)
    return False


def _first():
    name = "txt2epub-test-" + uuid.uuid4().hex[:8]
    inst = single.acquire(name)
    assert inst is not None
    _kept.append(inst)
    got = []
    inst.on_message(got.append)
    return name, inst, got


def _second(name, message=b"open", **env):
    """다른 프로세스에서 두 번째로 실행한다. 자리를 얻으면 1, 못 얻으면 0 을 출력한다."""
    code = ("from PySide6.QtCore import QCoreApplication; from txt2epub import single; "
            "app = QCoreApplication([]); "
            f"print(0 if single.acquire({name!r}, {message!r}) is None else 1)")
    return subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True,
                            env={**os.environ, **env})


def _result(app, p):
    assert _pump(app, lambda: p.poll() is not None, tries=500)
    return p.stdout.read().strip()


def test_두번째_실행은_자리를_얻지_못하고_창을_띄우게_알림():
    app = _app()
    name, _, got = _first()
    assert _result(app, _second(name)) == "0"
    assert _pump(app, lambda: got)
    assert got == [b"open"]


def test_자동시작으로_켠_두번째_실행은_tray_를_알림():
    app = _app()
    name, _, got = _first()
    assert _result(app, _second(name, b"tray")) == "0"
    assert _pump(app, lambda: got)
    assert got == [b"tray"]


def test_앞의_실행이_끝나면_다시_실행됨():
    app = _app()
    name, inst, _ = _first()
    inst.close()
    assert _result(app, _second(name)) == "1"


def test_이름은_사용자별():
    assert single.default_name("txt2epub").startswith("txt2epub-")


def test_강제로_끝난_실행의_잠금은_무시함():
    app = _app()
    name = "txt2epub-test-" + uuid.uuid4().hex[:8]
    code = ("import sys, time; from PySide6.QtCore import QCoreApplication; from txt2epub import single; "
            f"app = QCoreApplication([]); i = single.acquire({name!r}); print(1, flush=True); time.sleep(60)")
    p = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True)
    assert p.stdout.readline().strip() == "1"
    p.kill()
    p.wait()
    inst = single.acquire(name)
    assert inst is not None
    _kept.append(inst)


@only_mac
def test_임시_폴더가_달라도_한_번만_실행됨(tmp_path):
    """터미널이나 다른 프로그램이 TMPDIR 을 바꾼 채 실행해도 같은 잠금을 본다."""
    app = _app()
    name, _, got = _first()
    assert _result(app, _second(name, TMPDIR=str(tmp_path))) == "0"
    assert _pump(app, lambda: got)
    assert got == [b"open"]


@only_mac
def test_최소화된_창은_펼친_뒤_다시_앞으로_가져옴(monkeypatch):
    """맥은 펼치는 중인 창의 활성화 요청을 무시하므로 조금 뒤 다시 요청해야 한다."""
    app = _app()
    w = QWidget()
    w.showMinimized()
    calls = []
    monkeypatch.setattr(w, "activateWindow", lambda: calls.append(w.isMinimized()))
    app_module.bring_to_front(w)
    assert _pump(app, lambda: len(calls) == 2)
    assert calls == [False, False]
    w.close()
