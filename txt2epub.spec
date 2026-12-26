# PyInstaller 빌드 설정. 맥은 「Hossam Text2Epub.app」, 윈도우는 「Hossam Text2Epub.exe」 한 파일을 만든다.
#   pyinstaller --noconfirm txt2epub.spec
import os
import re
import subprocess
import sys
from pathlib import Path

version = re.search(r'__version__ = "(.+?)"', Path("txt2epub/__init__.py").read_text(encoding="utf-8")).group(1)

# 아이콘은 프로그램이 직접 그리는 그림을 쓴다 (png 를 icns·ico 로 바꾸는 일은 PyInstaller 가 Pillow 로 한다)
icon = Path("build") / "icon.png"
icon.parent.mkdir(exist_ok=True)
subprocess.run([sys.executable, "-m", "txt2epub", "--make-icon", str(icon)], check=True,
               env={**os.environ, "QT_QPA_PLATFORM": "offscreen"})

# 내장 CSS·글꼴과 그 라이선스 전문을 프로그램 안에 함께 넣는다
a = Analysis(["run.py"], pathex=["."], excludes=["tkinter", "pytest"],
             datas=[("txt2epub/resources", "txt2epub/resources")])
pyz = PYZ(a.pure)
# 실행 파일 이름. 워크플로가 v0.1.3 까지의 판이 자동 업데이트로 받을 옛 이름(txt2epub) 앱을 따로 빌드할 때 바꾼다
name = os.environ.get("TXT2EPUB_EXE_NAME", "Hossam Text2Epub")

if sys.platform == "darwin":
    exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name=name, console=False)
    coll = COLLECT(exe, a.binaries, a.datas, name=name)
    app = BUNDLE(
        coll,
        name=f"{name}.app",
        bundle_identifier="io.github.leekh4232.txt2epub",
        version=version,
        icon=str(icon),
        info_plist={"NSHighResolutionCapable": True, "CFBundleName": "Hossam Text2Epub",
                    "CFBundleDisplayName": "Hossam Text2Epub",
                    # 파일 창의 단추(열기·저장)를 한국어로 나오게 한다
                    "CFBundleDevelopmentRegion": "ko", "CFBundleLocalizations": ["ko"],
                    "LSApplicationCategoryType": "public.app-category.productivity"},
    )
else:
    if sys.platform == "win32":
        sys.path.insert(0, "tools")
        import quiet_bootloader
        quiet_bootloader.install()
    exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], name=name, console=False, icon=str(icon))
