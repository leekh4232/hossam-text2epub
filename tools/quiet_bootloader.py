"""윈도우 빌드용: 임시 폴더를 못 지웠다는 경고 창이 없는 PyInstaller 부트로더를 만든다. txt2epub.spec 이 부른다.

한 파일로 묶은 프로그램은 끝날 때 임시 폴더를 지운다. 백신 등이 풀어 둔 DLL 을 15초 넘게 붙잡고 있으면
PyInstaller 의 바깥 프로세스가 경고 창을 띄우고, 누가 닫을 때까지 끝나지 않는다. 명령줄로 부른 쪽은 계속
기다리고 업데이트는 실패한다. 남은 임시 파일은 해가 없으므로 이 창만 뺀다.
"""
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

import PyInstaller
from PyInstaller import PLATFORM

WARNING = 'PYI_WARNING("Failed to remove temporary directory: %s\\n", pyi_ctx->application_home_dir);'


def install():
    """설치된 PyInstaller 와 같은 버전의 소스에서 창을 띄우는 줄만 바꿔 빌드하고, 설치된 부트로더(runw.exe)와 바꾼다."""
    package = f"pyinstaller=={PyInstaller.__version__}"
    with tempfile.TemporaryDirectory(prefix="pyinstaller_src_") as tmp:
        subprocess.run([sys.executable, "-m", "pip", "download", "--no-deps", "--no-binary", "pyinstaller", "-d", tmp, package],
                       check=True)
        with tarfile.open(next(Path(tmp).glob("pyinstaller-*.tar.gz"))) as archive:
            archive.extractall(tmp, filter="data")
        source = next(p for p in Path(tmp).glob("pyinstaller-*") if p.is_dir())
        code = source / "bootloader" / "src" / "pyi_main.c"
        text = code.read_text(encoding="utf-8")
        if text.count(WARNING) != 1:
            sys.exit(f"{package} 의 부트로더에서 경고 창 자리를 찾지 못했습니다: {code.name}")
        code.write_text(text.replace(WARNING, WARNING.replace("PYI_WARNING", "PYI_DEBUG")), encoding="utf-8")
        subprocess.run([sys.executable, "./waf", "configure", "all"], cwd=source / "bootloader", check=True)
        shutil.copy2(source / "PyInstaller" / "bootloader" / PLATFORM / "runw.exe",
                     Path(PyInstaller.__file__).parent / "bootloader" / PLATFORM / "runw.exe")
