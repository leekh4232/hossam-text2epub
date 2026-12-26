"""자동 업데이트: GitHub 릴리스에서 새 버전을 찾아 받고, 프로그램이 끝난 뒤 실행 파일을 바꿔 다시 시작한다.

실행 중인 자기 파일은 스스로 바꿀 수 없으므로, 바꾸는 일은 따로 띄운 보조 스크립트가 한다.
보조 스크립트는 프로그램이 끝나기를 기다렸다가 파일을 바꾸고, 실패하면 원래 파일을 되돌린 뒤
오류를 파일에 적어 둔다. 다시 시작한 프로그램이 그 파일을 읽어 알려 준다.

화면(PySide6)을 쓰지 않는다. 화면 쪽은 app.py 의 UpdateDialog 가 맡는다.
"""
from __future__ import annotations

import ctypes
import hashlib
import http.client
import json
import os
import re
import ssl
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from dataclasses import dataclass, field, replace
from pathlib import Path

import truststore

REPO = "leekh4232/hossam-text2epub"
# 로그인하지 않은 api.github.com 은 인터넷 주소마다 시간당 60번뿐이다. 바뀐 점을 읽을 때만 쓴다
API_URL = f"https://api.github.com/repos/{REPO}/releases/tags/"
PAGE_URL = f"https://github.com/{REPO}/releases/latest"
_DOWNLOAD_PREFIX = f"https://github.com/{REPO}/releases/download/"
# .github/workflows/build.yml 이 릴리스에 붙이는 파일 이름과 같아야 한다.
# 그 워크플로는 v0.1.3 까지의 옛 이름(txt2epub-macos-arm64.zip 등) 첨부도 함께 올린다. 옛 판은 그 이름만 찾기 때문이다.
ASSET_NAMES = {"darwin": "Hossam-Text2Epub-macos-arm64.zip", "win32": "Hossam-Text2Epub-windows-x64.exe"}
APP_NAME = "Hossam Text2Epub"
_MAC_APP = f"{APP_NAME}.app"  # zip 안의 앱 이름
_MAC_BINARY = f"Contents/MacOS/{APP_NAME}"
_WIN_EXE = f"{APP_NAME}.exe"
# 윈도우 업데이트가 옮겨 둔 옛 실행 파일. 배포한 적이 있는 이름과, 브라우저가 겹친 이름에 붙이는 (1) 만 인정한다
_WIN_OLD_EXE = re.compile(r"(Hossam[ -]Text2Epub|txt2epub)(-windows-x64)?( \(\d+\))?\.exe\.old", re.IGNORECASE)
CONFIG_DIR = Path.home() / ".config" / "txt2epub"  # 자동 설치한 pandoc 과 업데이트 오류 기록을 두는 곳


class UpdateError(Exception):
    pass


class Cancelled(UpdateError):
    pass


@dataclass(frozen=True)
class Asset:
    name: str
    url: str
    size: int
    sha256: str = ""


@dataclass(frozen=True)
class Release:
    version: str  # 앞의 v 를 뗀 것
    notes: str
    page: str
    assets: tuple[Asset, ...] = field(default_factory=tuple)


# ------------------------------------------------------------ 버전


def parse_version(text: str) -> tuple[int, int, int] | None:
    """`v1.2.3` 또는 `1.2.3` → (1, 2, 3). 그 밖의 모양은 None."""
    m = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", (text or "").strip())
    return tuple(int(x) for x in m.groups()) if m else None


def is_newer(latest: str, current: str) -> bool:
    a, b = parse_version(latest), parse_version(current)
    return a is not None and b is not None and a > b


# ------------------------------------------------------------ 릴리스 읽기


def parse_release(data: dict) -> Release | None:
    """GitHub API 의 릴리스 응답을 해석한다. 초안·시험판이거나 태그가 vX.Y.Z 꼴이 아니면 None."""
    if not isinstance(data, dict) or data.get("draft") or data.get("prerelease"):
        return None
    version = parse_version(str(data.get("tag_name", "")))
    if version is None:
        return None
    assets = []
    for a in data.get("assets") or []:
        url = str(a.get("browser_download_url", ""))
        if not url.startswith(_DOWNLOAD_PREFIX):
            continue  # 이 저장소의 릴리스 첨부 파일만 받는다
        digest = str(a.get("digest") or "")
        assets.append(Asset(str(a.get("name", "")), url, int(a.get("size") or 0),
                            digest.removeprefix("sha256:") if digest.startswith("sha256:") else ""))
    return Release(".".join(map(str, version)), str(data.get("body") or "").strip(),
                   str(data.get("html_url") or PAGE_URL), tuple(assets))


def urlopen(req, timeout: float):
    """OS 의 인증서 저장소로 서버를 확인하며 연다.

    PyInstaller 로 묶은 프로그램에는 파이썬이 기본으로 찾는 인증서 묶음이 없어,
    그대로 열면 CERTIFICATE_VERIFY_FAILED 로 실패한다.
    """
    return urllib.request.urlopen(req, timeout=timeout, context=truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT))


def _http_get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "txt2epub",
                                               "Accept": "application/vnd.github+json"})
    with urlopen(req, timeout=15) as r:
        return r.read()


def _final_url(url: str) -> str:
    """넘겨주는 주소를 끝까지 따라간 주소."""
    req = urllib.request.Request(url, headers={"User-Agent": "txt2epub"}, method="HEAD")
    with urlopen(req, timeout=15) as r:
        return r.geturl()


def latest_tag(repo: str = REPO, resolve=_final_url) -> str | None:
    """가장 새 릴리스의 태그. 릴리스가 하나도 없으면 None, 알아내지 못하면 UpdateError.

    releases/latest 가 넘겨주는 주소에서 읽으므로 api.github.com 의 조회 한도와 상관없다.
    """
    try:
        url = resolve(f"https://github.com/{repo}/releases/latest")
    except urllib.error.HTTPError as e:
        raise UpdateError(f"GitHub 이 요청을 받지 않았습니다 (HTTP {e.code}).") from e
    except (OSError, ValueError, http.client.HTTPException) as e:
        raise UpdateError(f"GitHub 에 연결하지 못했습니다.\n{e}") from e
    m = re.fullmatch(r"https://github\.com/[^/]+/[^/]+/releases(?:/tag/([^/?#]+))?/?", url)
    if not m:
        raise UpdateError(f"가장 새 버전을 확인할 수 없습니다.\n{url}")
    return m[1] and urllib.parse.unquote(m[1])


def read_release(tag: str, get=_http_get, platform: str | None = None) -> Release | None:
    """태그의 바뀐 점과, 이 OS 에서 받을 파일. 태그가 vX.Y.Z 꼴이 아니면 None.

    파일은 릴리스의 <파일>.sha256 으로 확인한다. 그 파일이 없는 판은 api.github.com 이 알려 주는 해시를 쓰고,
    둘 다 없으면 받을 파일을 비워 두어 릴리스 페이지로 안내하게 한다.
    """
    version = parse_version(tag)
    if version is None:
        return None
    try:
        release = parse_release(json.loads(get(API_URL + tag)))
    except (OSError, ValueError, http.client.HTTPException):
        release = None
    release = release or Release(".".join(map(str, version)), "", f"https://github.com/{REPO}/releases/tag/{tag}")
    asset = pick_asset(release, platform)
    name = ASSET_NAMES.get(platform or sys.platform)
    if name:
        url = f"{_DOWNLOAD_PREFIX}{tag}/{name}"
        try:
            m = re.match(r"[0-9a-fA-F]{64}\b", get(url + ".sha256").decode("ascii"))
        except (OSError, ValueError, http.client.HTTPException):
            m = None
        if m:
            asset = Asset(name, url, asset.size if asset else 0, m[0])
    return replace(release, assets=(asset,) if asset and asset.sha256 else ())


def pick_asset(release: Release, platform: str | None = None) -> Asset | None:
    """이 OS 에서 쓸 첨부 파일. 없으면 None."""
    name = ASSET_NAMES.get(platform or sys.platform)
    return next((a for a in release.assets if a.name == name), None)


def find_update(current: str, skipped: str = "", manual: bool = False, get=_http_get,
                resolve=_final_url) -> Release | None:
    """current 보다 새 릴리스가 있으면 돌려준다.

    「이 버전 건너뛰기」로 넘긴 버전(skipped)은 시작할 때의 자동 확인에서는 알리지 않는다.
    메뉴에서 직접 확인했을 때(manual)는 건너뛴 버전도 알린다.
    """
    tag = latest_tag(resolve=resolve)
    if tag is None or not is_newer(tag, current):
        return None
    if not manual and tag.removeprefix("v") == skipped:
        return None
    return read_release(tag, get)


# ------------------------------------------------------------ 받기


def verify(path: Path, asset: Asset) -> None:
    """받은 파일의 크기·해시·형식을 확인한다. 맞지 않으면 UpdateError."""
    size = path.stat().st_size
    if asset.size and size != asset.size:
        raise UpdateError(f"받은 파일의 크기가 다릅니다 ({size:,} / {asset.size:,} 바이트).")
    if asset.sha256:
        h = hashlib.sha256()
        with path.open("rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        if h.hexdigest() != asset.sha256.lower():
            raise UpdateError("받은 파일이 릴리스에 올라간 파일과 다릅니다 (해시 불일치).")
    if asset.name.endswith(".zip"):
        ok = zipfile.is_zipfile(path)
        if ok:
            with zipfile.ZipFile(path) as z:
                ok = f"{_MAC_APP}/{_MAC_BINARY}" in z.namelist()
        if not ok:
            raise UpdateError("받은 파일이 Hossam Text2Epub 앱을 담은 zip 이 아닙니다.")
    elif asset.name.endswith(".exe"):
        with path.open("rb") as f:
            if f.read(2) != b"MZ":
                raise UpdateError("받은 파일이 Windows 실행 파일이 아닙니다.")


def download(asset: Asset, folder: Path, progress=None, cancelled=None, opener=urlopen) -> Path:
    """첨부 파일을 folder 에 받고 확인까지 마친 경로를 돌려준다.

    progress(받은 바이트, 전체 바이트) 로 진행 상황을 알리고, cancelled() 가 참이면 멈춘다.
    """
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / asset.name
    req = urllib.request.Request(asset.url, headers={"User-Agent": "txt2epub"})
    try:
        with opener(req, timeout=30) as r, path.open("wb") as f:
            done = 0
            while chunk := r.read(1 << 16):
                if cancelled and cancelled():
                    raise Cancelled("받기를 취소했습니다.")
                f.write(chunk)
                done += len(chunk)
                if progress:
                    progress(done, asset.size)
        verify(path, asset)
    except UpdateError:
        path.unlink(missing_ok=True)
        raise
    except (OSError, ValueError, http.client.HTTPException) as e:
        path.unlink(missing_ok=True)
        raise UpdateError(f"업데이트 파일을 받지 못했습니다.\n{e}") from e
    return path


# ------------------------------------------------------------ 바꿔 끼우기


def is_frozen() -> bool:
    """PyInstaller 로 만든 실행 파일로 돌고 있는지. 소스로 실행 중이면 거짓."""
    return bool(getattr(sys, "frozen", False))


def install_target(executable: str | None = None, frozen: bool | None = None,
                   platform: str | None = None) -> Path | None:
    """바꿔 끼울 대상(맥은 .app 폴더, 윈도우는 exe). 스스로 바꿀 수 없는 실행 방식이면 None.

    소스로 실행 중이거나, 맥에서 앱이 읽기 전용 임시 위치(App Translocation)에서 돌고 있으면 바꾸지 않는다.
    """
    frozen = is_frozen() if frozen is None else frozen
    platform = platform or sys.platform
    if not frozen:
        return None
    exe = Path(executable or sys.executable)
    if platform == "win32":
        target = exe
    elif platform == "darwin":
        target = next((p for p in exe.parents if p.suffix == ".app"), None)
        if target is None or "AppTranslocation" in target.parts:
            return None
    else:
        return None
    return target if _writable(target.parent) else None


def _writable(folder: Path) -> bool:
    """folder 에 파일을 만들 수 있는지. 윈도우의 os.access 는 폴더 권한을 보지 않아 실제로 만들어 본다."""
    if not os.access(folder, os.W_OK):
        return False
    try:
        with tempfile.TemporaryFile(dir=folder):
            return True
    except OSError:
        return False


def installed_path(target: Path, platform: str | None = None) -> Path:
    """업데이트한 앱을 놓을 자리. target 과 같은 폴더에 정해진 이름으로 놓는다(옛 이름이면 새 이름으로 바뀐다)."""
    return target.with_name(_WIN_EXE if (platform or sys.platform) == "win32" else _MAC_APP)


def error_file() -> Path:
    return CONFIG_DIR / "update-error.txt"


def take_error() -> str:
    """지난 업데이트가 실패해 보조 스크립트가 남긴 오류. 읽고 나면 지운다. 없으면 빈 문자열."""
    path = error_file()
    try:
        text = path.read_text(encoding="utf-8-sig").strip()
    except OSError:
        return ""
    path.unlink(missing_ok=True)
    return text


def remove_old_exes(folder: Path, tries: int = 12, wait: float = 5.0) -> None:
    """윈도우 업데이트가 folder 에 남긴 옛 실행 파일을 지운다. 0.2.6 까지는 지우지 못하고 남겼다.

    교체 중인 다른 사본의 되돌릴 파일을 지우지 않도록 먼저 기다리고, 아직 잠겨 있으면 다시 해 본다.
    """
    for _ in range(tries):
        time.sleep(wait)
        left = [p for p in folder.glob("*.old") if _WIN_OLD_EXE.fullmatch(p.name) and p.is_file()]
        if not left:
            return
        for path in left:
            try:
                path.unlink()
            except OSError:
                pass


def _dacl(path: Path) -> str:
    """윈도우 파일의 접근 권한 목록을 SDDL 글로 읽는다. 읽지 못하면 빈 문자열."""
    advapi32, kernel32 = ctypes.WinDLL("advapi32"), ctypes.WinDLL("kernel32")
    descriptor, text = ctypes.c_void_p(), ctypes.c_wchar_p()
    file_object, dacl_only = 1, 4  # SE_FILE_OBJECT, DACL_SECURITY_INFORMATION
    if advapi32.GetNamedSecurityInfoW(ctypes.c_wchar_p(str(path)), file_object, dacl_only, None, None, None, None,
                                      ctypes.byref(descriptor)):
        return ""
    advapi32.ConvertSecurityDescriptorToStringSecurityDescriptorW(descriptor, 1, dacl_only, ctypes.byref(text), None)
    value = text.value or ""
    kernel32.LocalFree(text)
    kernel32.LocalFree(descriptor)
    return value


def is_private_dacl(sddl: str) -> bool:
    """mkdtemp 폴더의 권한 그대로인지. 소유자(OW)·시스템(SY)·관리자(BA)에게만 모든 권한을 준 꼴이다."""
    return sddl.count("(") == 3 and set(re.findall(r"\(A;\w*;FA;;;(\w+)\)", sddl)) == {"OW", "SY", "BA"}


def inherit_permissions(exe: Path) -> None:
    """업데이트가 임시 폴더의 좁은 권한을 남긴 실행 파일이면, 놓인 폴더의 권한을 물려받게 한다.

    0.2.7 까지의 업데이트를 거친 exe 는 같은 컴퓨터의 다른 계정이 실행하지 못했다.
    사용자가 따로 정한 권한은 건드리지 않는다.
    """
    if is_private_dacl(_dacl(exe)):
        icacls = Path(os.environ["SystemRoot"], "System32", "icacls.exe")
        subprocess.run([str(icacls), str(exe), "/reset", "/Q"], creationflags=subprocess.CREATE_NO_WINDOW,
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def clean_up(exe: Path) -> None:
    """앞 버전의 윈도우 업데이트가 남긴 것(좁은 권한, 옛 실행 파일)을 바로잡는다."""
    inherit_permissions(exe)
    remove_old_exes(exe.parent)


def _sh(value) -> str:
    return "'" + str(value).replace("'", "'\\''") + "'"


def _ps(value) -> str:
    return "'" + str(value).replace("'", "''") + "'"


def mac_script(app: Path, archive: Path, pid: int, work: Path, error: Path, relaunch: bool = True) -> str:
    """맥용 보조 스크립트(sh). 앱이 끝나기를 기다렸다가 zip 을 풀어 .app 을 바꾸고 다시 연다.

    새 앱은 같은 폴더의 정해진 이름(DEST)에 놓으므로, 옛 이름(txt2epub.app)의 앱은 새 이름으로 바뀐다.
    """
    return f"""#!/bin/sh
APP={_sh(app)}
DEST={_sh(installed_path(app, "darwin"))}
ZIP={_sh(archive)}
WORK={_sh(work)}
ERR={_sh(error)}
PID={int(pid)}
NEW="$WORK/new/{_MAC_APP}"
OLD="$APP.old"
RUN="$APP"

finish() {{
    {'open "$RUN"' if relaunch else ':'}
    exit "$1"
}}
fail() {{
    mkdir -p "$(dirname "$ERR")"
    printf '%s\\n' "$1" > "$ERR"
    finish 1
}}

i=0
while kill -0 "$PID" 2>/dev/null; do
    i=$((i + 1))
    [ "$i" -gt 120 ] && fail "프로그램이 끝나지 않아 업데이트하지 못했습니다."
    sleep 0.5
done

rm -rf "$WORK/new"
/usr/bin/ditto -x -k "$ZIP" "$WORK/new" || fail "받은 파일의 압축을 풀지 못했습니다."
[ -x "$NEW/{_MAC_BINARY}" ] || fail "받은 파일 안에 실행할 수 있는 앱이 없습니다."
/usr/bin/xattr -dr com.apple.quarantine "$NEW" 2>/dev/null

rm -rf "$OLD"
mv "$APP" "$OLD" || fail "지금 앱을 옮기지 못했습니다. 앱이 있는 폴더에 쓸 권한이 있는지 확인하세요."
# 옛 이름에서 바꾸는 중에 새 이름의 다른 사본이 있으면 그 자리를 비운다
rm -rf "$DEST"
if ! mv "$NEW" "$DEST"; then
    rm -rf "$DEST"
    mv "$OLD" "$APP"
    fail "새 앱을 제자리에 놓지 못해 원래 앱으로 되돌렸습니다."
fi
RUN="$DEST"
rm -rf "$OLD" "$WORK/new" "$ZIP"
finish 0
"""


def windows_script(exe: Path, new: Path, pid: int, error: Path, relaunch: bool = True) -> str:
    """윈도우용 보조 스크립트(PowerShell). 프로그램이 끝나기를 기다렸다가 exe 를 바꾸고 다시 실행한다.

    새 exe 는 같은 폴더의 정해진 이름($dest)에 놓으므로, 옛 이름의 exe 는 새 이름으로 바뀐다.
    """
    return f"""$exe = {_ps(exe)}
$dest = {_ps(installed_path(exe, "win32"))}
$new = {_ps(new)}
$err = {_ps(error)}
$old = "$exe.old"
$run = $exe
$replaced = $false
try {{
    for ($i = 0; $i -lt 120 -and (Get-Process -Id {int(pid)} -ErrorAction SilentlyContinue); $i++) {{
        Start-Sleep -Milliseconds 500
    }}
    # 백신 등이 잠시 붙잡고 있으면 풀릴 때까지 다시 해 본다
    Remove-Item -LiteralPath $old -Force -ErrorAction SilentlyContinue
    $moved = $false
    for ($i = 0; $i -lt 60 -and -not $moved; $i++) {{
        try {{
            Move-Item -LiteralPath $exe -Destination $old -Force -ErrorAction Stop
            $moved = $true
        }} catch {{
            Start-Sleep -Milliseconds 500
        }}
    }}
    if (-not $moved) {{ throw '프로그램이 끝나지 않아 실행 파일을 바꾸지 못했습니다.' }}
    try {{
        # 옛 이름에서 바꾸는 중에 새 이름의 다른 사본이 있으면 덮어쓴다
        Move-Item -LiteralPath $new -Destination $dest -Force -ErrorAction Stop
    }} catch {{
        Move-Item -LiteralPath $old -Destination $exe -Force
        throw '새 실행 파일을 제자리에 놓지 못해 원래 파일로 되돌렸습니다.'
    }}
    $run = $dest
    $replaced = $true
}} catch {{
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $err) | Out-Null
    Set-Content -LiteralPath $err -Value $_.Exception.Message -Encoding UTF8
}}
# 옮긴 파일에는 임시 폴더의 좁은 권한이 남아 다른 계정이 실행하지 못한다. 놓인 폴더의 권한을 물려받게 한다
if ($replaced) {{ & "$env:SystemRoot\\System32\\icacls.exe" $dest /reset /Q | Out-Null }}
{'Start-Process -FilePath $run' if relaunch else ''}
# 한 파일로 묶은 프로그램은 바깥 프로세스가 임시 폴더를 치우느라 더 늦게 끝난다. 그동안 옮길 수는 있어도 지울 수는 없다
for ($i = 0; $replaced -and $i -lt 60 -and (Test-Path -LiteralPath $old); $i++) {{
    Remove-Item -LiteralPath $old -Force -ErrorAction SilentlyContinue
    Start-Sleep -Milliseconds 500
}}
"""


def start_install(target: Path, downloaded: Path, pid: int | None = None, platform: str | None = None,
                  relaunch: bool = True) -> subprocess.Popen:
    """보조 스크립트를 만들어 따로 띄운다. 부른 쪽은 곧바로 프로그램을 끝내야 한다."""
    platform = platform or sys.platform
    pid = os.getpid() if pid is None else pid
    work = downloaded.parent
    env = dict(os.environ)
    # PyInstaller 로 묶은 프로그램이 넘겨주는 실행 환경을 새 프로그램이 물려받지 않게 한다
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    if platform == "win32":
        script = work / "update.ps1"
        script.write_text(windows_script(target, downloaded, pid, error_file(), relaunch), encoding="utf-8-sig")
        flags = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP
        return subprocess.Popen(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script)],
                                env=env, creationflags=flags, close_fds=True, stdin=subprocess.DEVNULL,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    script = work / "update.sh"
    script.write_text(mac_script(target, downloaded, pid, work, error_file(), relaunch), encoding="utf-8")
    log = (work / "update.log").open("wb")
    return subprocess.Popen(["/bin/sh", str(script)], env=env, start_new_session=True, close_fds=True,
                            stdin=subprocess.DEVNULL, stdout=log, stderr=log)


def work_dir() -> Path:
    """받은 파일과 보조 스크립트를 둘 임시 폴더."""
    return Path(tempfile.mkdtemp(prefix="txt2epub-update-"))
