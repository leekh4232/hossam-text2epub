"""테스트 공통 준비: 화면 없이 돌리고, 사용자의 설정·홈 폴더·네트워크를 건드리지 않게 한다."""
import atexit
import os
import shutil
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
# 창 크기·테마·업데이트 설정을 임시 파일에 저장한다. 환경 변수라서 테스트가 띄우는 다른 프로세스에도 듣는다
SETTINGS_DIR = tempfile.mkdtemp(prefix="txt2epub-test-settings-")
atexit.register(shutil.rmtree, SETTINGS_DIR, ignore_errors=True)
os.environ["TXT2EPUB_SETTINGS"] = os.path.join(SETTINGS_DIR, "settings.ini")

import pytest

from txt2epub import update
from txt2epub.app import find_pandoc

PANDOC = find_pandoc()  # 프로그램과 같은 방법으로 찾는다 (PATH 밖의 Program Files·Homebrew 포함)
needs_pandoc = pytest.mark.skipif(PANDOC is None, reason="pandoc 이 있어야 실제 변환을 해 볼 수 있다")


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    """업데이트 오류 기록은 임시 폴더에 두고, 테스트가 실제 GitHub 에 닿지 않게 막는다."""
    monkeypatch.setattr(update, "CONFIG_DIR", tmp_path / "config")

    def no_network(req, timeout):
        raise OSError("테스트에서는 네트워크를 쓰지 않는다")

    monkeypatch.setattr(update, "urlopen", no_network)


@pytest.fixture(scope="session")
def qapp():
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])
