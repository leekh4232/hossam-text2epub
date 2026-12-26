"""자동 업데이트: 버전 비교, 릴리스 응답 해석, 첨부 파일 고르기, 건너뛴 버전, 받기, 보조 스크립트."""
import hashlib
import http.client
import http.server
import io
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import urllib.error
import zipfile
from pathlib import Path, PureWindowsPath

import pytest

from txt2epub import __version__
from txt2epub import update as U

BASE = f"https://github.com/{U.REPO}/releases/download/v0.2.0/"
MAC, WIN = U.ASSET_NAMES["darwin"], U.ASSET_NAMES["win32"]


def release_json(tag="v0.2.0", **extra):
    data = {
        "tag_name": tag, "draft": False, "prerelease": False, "body": "## 바뀐 점\n- 자동 업데이트",
        "html_url": f"https://github.com/{U.REPO}/releases/tag/{tag}",
        "assets": [
            {"name": MAC, "size": 300, "browser_download_url": BASE + MAC, "digest": "sha256:" + "a" * 64},
            {"name": WIN, "size": 400, "browser_download_url": BASE + WIN},
            {"name": "evil.exe", "size": 1, "browser_download_url": "https://example.com/evil.exe"},
        ],
    }
    data.update(extra)
    return data


def getter(data, sums=None):
    """가짜 GitHub. data 가 None 이면 api.github.com 이 조회 한도(403)로 막힌 것이고, sums 는 <파일>.sha256 의 내용이다."""
    def get(url):
        if url.startswith(U.API_URL):
            if data is None:
                raise urllib.error.HTTPError(url, 403, "rate limit", None, None)
            return json.dumps(data).encode()
        name = url.rsplit("/", 1)[1].removesuffix(".sha256")
        if name not in (sums or {}):
            raise urllib.error.HTTPError(url, 404, "Not Found", None, None)
        return f"{sums[name]}  {name}\n".encode()
    return get


def latest(tag="v0.2.0"):
    return lambda url: f"https://github.com/{U.REPO}/releases/tag/{tag}"


# ------------------------------------------------------------ 버전


def test_https_uses_os_trust_store(monkeypatch):
    """묶은 프로그램에는 파이썬의 인증서 묶음이 없다. 그것 없이도 OS 저장소로 서버를 확인해야 한다."""
    import truststore
    seen = {}

    def fake_urlopen(req, timeout, context):
        seen.update(timeout=timeout, context=context)
        return io.BytesIO(b"{}")

    monkeypatch.undo()  # conftest 의 네트워크 차단을 풀고 진짜 urlopen 이 넘기는 인자를 본다
    monkeypatch.setattr(U.urllib.request, "urlopen", fake_urlopen)
    assert U._http_get(U.API_URL) == b"{}"
    assert isinstance(seen["context"], truststore.SSLContext) and seen["timeout"] == 15


@pytest.mark.parametrize("text, expected", [
    ("v0.1.0", (0, 1, 0)), ("1.20.3", (1, 20, 3)), (" v2.0.0 ", (2, 0, 0)),
    ("v1.2", None), ("v1.2.3-beta", None), ("nightly", None), ("", None),
])
def test_parse_version(text, expected):
    assert U.parse_version(text) == expected


@pytest.mark.parametrize("latest, current, newer", [
    ("0.2.0", "0.1.0", True), ("v0.10.0", "0.9.9", True), ("1.0.0", "0.99.99", True),
    ("0.1.0", "0.1.0", False), ("0.1.0", "0.2.0", False), ("이상한값", "0.1.0", False),
])
def test_is_newer_compares_numbers_not_text(latest, current, newer):
    assert U.is_newer(latest, current) is newer


def test_program_version_is_comparable_and_matches_pyproject():
    assert U.parse_version(__version__) is not None
    pyproject = (Path(__file__).parent.parent / "pyproject.toml").read_text(encoding="utf-8")
    assert f'version = "{__version__}"' in pyproject


# ------------------------------------------------------------ 릴리스 응답


def test_parse_release_reads_version_notes_and_own_assets_only():
    r = U.parse_release(release_json())
    assert r.version == "0.2.0" and "자동 업데이트" in r.notes and r.page.endswith("/tag/v0.2.0")
    assert [a.name for a in r.assets] == [MAC, WIN]
    assert r.assets[0].sha256 == "a" * 64 and r.assets[0].size == 300 and r.assets[1].sha256 == ""


@pytest.mark.parametrize("data", [
    release_json(draft=True), release_json(prerelease=True), release_json(tag="nightly"), {}, [],
])
def test_parse_release_ignores_drafts_prereleases_and_odd_tags(data):
    assert U.parse_release(data) is None


def test_pick_asset_per_os():
    r = U.parse_release(release_json())
    assert U.pick_asset(r, "darwin").name == MAC
    assert U.pick_asset(r, "win32").name == WIN
    assert U.pick_asset(r, "linux") is None
    assert U.pick_asset(U.parse_release(release_json(assets=[])), "darwin") is None


def test_asset_and_app_names_match_the_build():
    root = Path(__file__).parent.parent
    workflow = (root / ".github/workflows/build.yml").read_text(encoding="utf-8")
    # v0.1.3 까지의 판이 찾는 옛 이름 첨부도 함께 올린다
    for name in (*U.ASSET_NAMES.values(), "txt2epub-macos-arm64.zip", "txt2epub-windows-x64.exe"):
        assert name in workflow
    spec = (root / "txt2epub.spec").read_text(encoding="utf-8")
    assert f'"TXT2EPUB_EXE_NAME", "{U.APP_NAME}"' in spec and 'name=f"{name}.app"' in spec


def test_latest_tag_follows_redirects_to_the_end(monkeypatch):
    """저장소 이름이 바뀌면 한 번 더 넘겨준다."""
    class Handler(http.server.BaseHTTPRequestHandler):
        def do_HEAD(self):
            hop = {"/latest": "/renamed", "/renamed": "/releases/tag/v0.2.0"}.get(self.path)
            self.send_response(302 if hop else 200)
            if hop:
                self.send_header("Location", hop)
            self.end_headers()
        do_GET = do_HEAD

        def log_message(self, *a):
            pass

    monkeypatch.undo()  # conftest 의 네트워크 차단을 풀고 이 컴퓨터의 가짜 서버에만 닿는다
    with http.server.HTTPServer(("127.0.0.1", 0), Handler) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{server.server_port}"
        assert U._final_url(base + "/latest") == base + "/releases/tag/v0.2.0"
        server.shutdown()


def test_latest_tag_no_release_and_errors():
    def limited(url):
        raise urllib.error.HTTPError(url, 403, "rate limit", None, None)

    def offline(url):
        raise urllib.error.URLError("no network")

    assert U.latest_tag("jgm/pandoc", lambda url: "https://github.com/jgm/pandoc/releases/tag/3.15") == "3.15"
    assert U.latest_tag(resolve=lambda url: f"https://github.com/{U.REPO}/releases") is None
    for bad in (limited, offline, lambda url: "https://github.com/login"):
        with pytest.raises(U.UpdateError):
            U.latest_tag(resolve=bad)


def test_update_is_found_and_checked_while_the_api_is_limited():
    r = U.read_release("v0.2.0", getter(None, {WIN: "c" * 64}), "win32")
    assert (r.version, r.notes, r.page) == ("0.2.0", "", f"https://github.com/{U.REPO}/releases/tag/v0.2.0")
    assert r.assets == (U.Asset(WIN, BASE + WIN, 0, "c" * 64),)


def test_file_without_a_checksum_is_not_offered():
    """.sha256 이 없는 판은 API 의 해시를 쓰고, 그것도 없으면 릴리스 페이지로 안내한다."""
    assert U.read_release("v0.2.0", getter(release_json()), "darwin").assets[0].sha256 == "a" * 64
    assert U.read_release("v0.2.0", getter(release_json()), "win32").assets == ()
    assert U.read_release("v0.2.0", getter(None), "darwin").assets == ()


def test_no_network_is_an_update_error_not_a_crash():
    """네트워크가 없으면(conftest 가 막아 둠) UpdateError 로 알릴 뿐 다른 예외가 새지 않는다."""
    with pytest.raises(U.UpdateError, match="연결하지 못했습니다"):
        U.find_update("0.1.0")


# ------------------------------------------------------------ 새 버전 찾기와 건너뛰기


def test_find_update_only_when_newer():
    def no_api(url):
        raise AssertionError("같거나 옛 판이면 더 묻지 않는다")

    assert U.find_update("0.1.0", get=getter(release_json()), resolve=latest()).version == "0.2.0"
    assert U.find_update("0.2.0", get=no_api, resolve=latest()) is None
    assert U.find_update("0.3.0", get=no_api, resolve=latest()) is None


def test_skipped_version_is_quiet_on_start_but_shown_on_manual_check():
    get = getter(None)
    assert U.find_update("0.1.0", skipped="0.2.0", get=get, resolve=latest()) is None
    assert U.find_update("0.1.0", skipped="0.2.0", manual=True, get=get, resolve=latest()).version == "0.2.0"
    # 건너뛴 것보다 더 새 버전이 나오면 다시 알린다
    assert U.find_update("0.1.0", skipped="0.2.0", get=get, resolve=latest("v0.3.0")).version == "0.3.0"


# ------------------------------------------------------------ 받기와 확인


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


def app_zip() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("Hossam Text2Epub.app/Contents/MacOS/Hossam Text2Epub", "#!/bin/sh\n")
    return buf.getvalue()


def asset_for(name: str, body: bytes, **kw) -> U.Asset:
    return U.Asset(name, BASE + name, kw.pop("size", len(body)), kw.pop("sha256", hashlib.sha256(body).hexdigest()))


def test_download_reports_progress_and_verifies(tmp_path):
    body = app_zip()
    seen = []
    path = U.download(asset_for(MAC, body), tmp_path, lambda done, total: seen.append((done, total)),
                      opener=lambda req, timeout: FakeResponse(body))
    assert path.read_bytes() == body and seen[-1] == (len(body), len(body))


@pytest.mark.parametrize("name, body, kw, message", [
    (WIN, b"MZ" + b"0" * 10, {"size": 99}, "크기"),
    (WIN, b"MZ" + b"0" * 10, {"sha256": "b" * 64}, "해시"),
    (WIN, b"<html>error</html>", {}, "실행 파일"),
    (MAC, b"PK not a zip", {}, "zip"),
])
def test_download_rejects_wrong_size_hash_or_format(tmp_path, name, body, kw, message):
    with pytest.raises(U.UpdateError, match=message):
        U.download(asset_for(name, body, **kw), tmp_path, opener=lambda req, timeout: FakeResponse(body))
    assert not (tmp_path / name).exists()  # 잘못 받은 파일은 남기지 않는다


def test_download_rejects_zip_without_the_app(tmp_path):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("readme.txt", "x")
    with pytest.raises(U.UpdateError, match="zip"):
        U.download(asset_for(MAC, buf.getvalue()), tmp_path, opener=lambda req, timeout: FakeResponse(buf.getvalue()))


def test_install_target_checks_real_folder_permissions(tmp_path, monkeypatch):
    """윈도우의 os.access 는 Program Files 에도 쓸 수 있다고 답한다."""
    monkeypatch.setattr(U.tempfile, "TemporaryFile", lambda dir: (_ for _ in ()).throw(PermissionError()))
    assert U.install_target(str(tmp_path / "a.exe"), frozen=True, platform="win32") is None


def test_download_reports_a_broken_response(tmp_path):
    def opener(req, timeout):
        raise http.client.BadStatusLine("x")
    with pytest.raises(U.UpdateError):
        U.download(asset_for(WIN, b"MZ"), tmp_path, opener=opener)


def test_download_cancel_and_network_error(tmp_path):
    body = b"MZ" + b"0" * (1 << 17)
    asset = asset_for(WIN, body)
    with pytest.raises(U.Cancelled):
        U.download(asset, tmp_path, cancelled=lambda: True, opener=lambda req, timeout: FakeResponse(body))

    def offline(req, timeout):
        raise urllib.error.URLError("no network")

    with pytest.raises(U.UpdateError, match="받지 못했습니다"):
        U.download(asset, tmp_path, opener=offline)
    assert not (tmp_path / asset.name).exists()


# ------------------------------------------------------------ 바꿔 끼울 대상


def test_install_target(tmp_path):
    exe = tmp_path / "Applications" / "txt2epub.app" / "Contents" / "MacOS" / "txt2epub"
    exe.parent.mkdir(parents=True)
    assert U.install_target(str(exe), frozen=False, platform="darwin") is None  # 소스 실행
    assert U.install_target(str(exe), frozen=True, platform="darwin") == tmp_path / "Applications" / "txt2epub.app"
    assert U.install_target(str(tmp_path / "txt2epub.exe"), frozen=True, platform="win32") == tmp_path / "txt2epub.exe"
    moved = tmp_path / "AppTranslocation" / "X" / "d" / "txt2epub.app" / "Contents" / "MacOS" / "txt2epub"
    moved.parent.mkdir(parents=True)
    assert U.install_target(str(moved), frozen=True, platform="darwin") is None
    assert U.install_target("/usr/bin/txt2epub", frozen=True, platform="linux") is None


def test_install_target_needs_write_permission(tmp_path, monkeypatch):
    monkeypatch.setattr(os, "access", lambda path, mode: False)
    assert U.install_target(str(tmp_path / "txt2epub.exe"), frozen=True, platform="win32") is None


def test_installed_path_uses_the_app_name_in_the_same_folder():
    assert U.installed_path(Path("/Apps/txt2epub.app"), "darwin") == Path("/Apps/Hossam Text2Epub.app")
    assert U.installed_path(Path("/Apps/Hossam Text2Epub.app"), "darwin") == Path("/Apps/Hossam Text2Epub.app")
    assert U.installed_path(Path("C:/a/txt2epub-windows-x64.exe"), "win32") == Path("C:/a/Hossam Text2Epub.exe")


def test_take_error_reads_once():
    assert U.take_error() == ""
    U.error_file().parent.mkdir(parents=True, exist_ok=True)
    U.error_file().write_text("\ufeff교체 실패\n", encoding="utf-8")  # PowerShell 은 BOM 을 붙여 쓴다
    assert U.take_error() == "교체 실패" and U.take_error() == ""


def test_remove_old_exes_touches_only_files_left_by_updates(tmp_path):
    left = ["Hossam-Text2Epub-windows-x64.exe.old", "Hossam-Text2Epub-windows-x64 (1).exe.old",
            "Hossam Text2Epub.exe.old", "txt2epub-windows-x64.exe.old", "txt2epub.exe.old"]
    others = ["Hossam Text2Epub.exe", "Hossam Viewer.exe.old", "내 Hossam Text2Epub.exe.old", "txt2epub.old", "원고.txt.old"]
    for name in left + others:
        (tmp_path / name).write_bytes(b"MZ")
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / left[0]).write_bytes(b"MZ")
    U.remove_old_exes(tmp_path, tries=1, wait=0)
    assert sorted(p.name for p in tmp_path.iterdir()) == sorted([*others, "sub"])
    assert (tmp_path / "sub" / left[0]).exists()


def test_remove_old_exes_retries_while_the_file_is_in_use(tmp_path, monkeypatch):
    old = tmp_path / "Hossam Text2Epub.exe.old"
    old.write_bytes(b"MZ")
    unlink, calls = Path.unlink, []

    def busy_twice(path, *args, **kw):
        calls.append(path)
        if len(calls) < 3:
            raise PermissionError
        unlink(path, *args, **kw)
    monkeypatch.setattr(Path, "unlink", busy_twice)
    U.remove_old_exes(tmp_path, tries=5, wait=0)
    assert calls == [old] * 3 and not old.exists()


@pytest.mark.parametrize("sddl, private", [
    ("D:P(A;;FA;;;OW)(A;;FA;;;SY)(A;;FA;;;BA)", True),
    ("D:AI(A;ID;FA;;;SY)(A;ID;FA;;;BA)(A;ID;FA;;;OW)", True),
    ("D:P(A;;FA;;;OW)(A;;FA;;;SY)(A;;FA;;;BA)(A;;0x1200a9;;;BU)", False),
    ("D:P(D;;FA;;;OW)(A;;FA;;;SY)(A;;FA;;;BA)", False),
    ("D:P(A;;FA;;;S-1-5-21-1-2-3-1001)(A;;FA;;;SY)(A;;FA;;;BA)", False),  # 사용자가 자기 계정만 남긴 경우
    ("", False),
])
def test_is_private_dacl(sddl, private):
    assert U.is_private_dacl(sddl) is private


# ------------------------------------------------------------ 보조 스크립트


def ended_pid() -> int:
    p = subprocess.Popen([sys.executable, "-c", "pass"])
    p.wait()
    return p.pid


def test_windows_script_waits_replaces_restores_and_relaunches():
    # 맥·리눅스에서도 윈도우 경로로 다뤄야 같은 폴더의 새 이름($dest)이 맞게 나온다
    s = U.windows_script(PureWindowsPath(r"C:\Users\O'Neil\앱\txt2epub.exe"), PureWindowsPath(r"C:\Temp\new.exe"), 4321,
                         PureWindowsPath(r"C:\cfg\update-error.txt"))
    assert "$exe = 'C:\\Users\\O''Neil\\앱\\txt2epub.exe'" in s  # 작은따옴표는 두 번 써서 넘긴다
    assert "$dest = 'C:\\Users\\O''Neil\\앱\\Hossam Text2Epub.exe'" in s  # 새 이름으로 놓는다
    assert "Get-Process -Id 4321" in s
    order = [s.index(x) for x in ("Get-Process -Id", "Move-Item -LiteralPath $exe -Destination $old",
                                  "Move-Item -LiteralPath $new -Destination $dest",
                                  "Move-Item -LiteralPath $old -Destination $exe", "Set-Content -LiteralPath $err",
                                  "icacls.exe\" $dest /reset", "Start-Process -FilePath $run", "for ($i = 0; $replaced")]
    assert order == sorted(order)
    assert "Start-Process" not in U.windows_script(Path("a.exe"), Path("b.exe"), 1, Path("e"), relaunch=False)


def test_start_install_writes_powershell_script_with_bom(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(subprocess, "Popen", lambda args, **kw: calls.append((args, kw)))
    for name in ("CREATE_NO_WINDOW", "CREATE_NEW_PROCESS_GROUP"):
        monkeypatch.setattr(subprocess, name, 0, raising=False)
    new = tmp_path / WIN
    U.start_install(Path(r"C:\앱\txt2epub.exe"), new, pid=7, platform="win32")
    script = tmp_path / "update.ps1"
    assert script.read_bytes().startswith(b"\xef\xbb\xbf") and "C:\\앱\\txt2epub.exe" in script.read_text("utf-8")
    args, kw = calls[0]
    assert args[0] == "powershell" and args[-1] == str(script)
    assert kw["env"]["PYINSTALLER_RESET_ENVIRONMENT"] == "1"


win_only = pytest.mark.skipif(sys.platform != "win32", reason="PowerShell 로 실제 교체를 해 본다")


@win_only
def test_windows_script_replaces_exe(tmp_path):
    # 경로에 공백·따옴표·한글이 있어도 된다
    # 옛 이름(txt2epub.exe)은 새 이름으로 바뀐다
    installed = tmp_path / "내 앱's 폴더" / "txt2epub.exe"
    installed.parent.mkdir()
    installed.write_bytes(b"MZ old")
    work = tmp_path / "work"
    work.mkdir()
    new = work / WIN
    new.write_bytes(b"MZ new")
    p = U.start_install(installed, new, pid=ended_pid(), platform="win32", relaunch=False)
    assert p.wait(timeout=120) == 0
    assert U.installed_path(installed, "win32").read_bytes() == b"MZ new"
    assert not installed.exists() and not Path(f"{installed}.old").exists() and not new.exists()
    assert U.take_error() == ""


@win_only
def test_windows_script_waits_for_the_app_to_exit(tmp_path):
    installed = tmp_path / "Hossam Text2Epub.exe"
    installed.write_bytes(b"MZ old")
    new = tmp_path / "work" / WIN
    new.parent.mkdir()
    new.write_bytes(b"MZ new")
    running = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    try:
        p = U.start_install(installed, new, pid=running.pid, platform="win32", relaunch=False)
        with pytest.raises(subprocess.TimeoutExpired):
            p.wait(timeout=4)
        assert installed.read_bytes() == b"MZ old"  # 아직 손대지 않음
    finally:
        running.kill()
        running.wait()
    assert p.wait(timeout=120) == 0
    assert installed.read_bytes() == b"MZ new"


@win_only
def test_windows_script_removes_old_exe_that_is_still_running(tmp_path):
    """한 파일로 묶은 프로그램은 기다리던 프로세스가 끝난 뒤에도 바깥 프로세스가 잠시 남아 실행 파일을 붙잡는다."""
    installed = tmp_path / "Hossam-Text2Epub-windows-x64.exe"
    shutil.copy(Path(os.environ["SystemRoot"], "System32", "ping.exe"), installed)
    new = tmp_path / "work" / WIN
    new.parent.mkdir()
    new.write_bytes(b"MZ new")
    outer = subprocess.Popen([str(installed), "-n", "6", "127.0.0.1"], stdout=subprocess.DEVNULL)
    try:
        p = U.start_install(installed, new, pid=ended_pid(), platform="win32", relaunch=False)
        assert p.wait(timeout=120) == 0
    finally:
        outer.kill()
        outer.wait()
    assert U.installed_path(installed, "win32").read_bytes() == b"MZ new"
    assert not Path(f"{installed}.old").exists()


def icacls(path: Path, *args: str) -> None:
    subprocess.run(["icacls", str(path), *args], check=True, stdout=subprocess.DEVNULL)


@pytest.fixture
def shared_folder(tmp_path) -> Path:
    """다른 계정(Users)도 읽고 실행할 수 있는 폴더."""
    folder = tmp_path / "shared"
    folder.mkdir()
    icacls(folder, "/grant", "*S-1-5-32-545:(OI)(CI)RX")
    return folder


@win_only
def test_windows_script_gives_the_new_exe_the_permissions_of_its_folder(shared_folder):
    installed = shared_folder / "Hossam Text2Epub.exe"
    installed.write_bytes(b"MZ old")
    inherited = U._dacl(installed)
    new = U.work_dir() / WIN
    new.write_bytes(b"MZ new")
    p = U.start_install(installed, new, pid=ended_pid(), platform="win32", relaunch=False)
    assert p.wait(timeout=120) == 0
    assert installed.read_bytes() == b"MZ new"
    assert ";;;BU)" in inherited and U._dacl(installed) == inherited


@win_only
def test_inherit_permissions_fixes_only_what_old_updates_left(shared_folder):
    plain, moved, chosen = (shared_folder / f"{name}.exe" for name in ("plain", "moved", "chosen"))
    plain.write_bytes(b"MZ")
    new = U.work_dir() / WIN
    new.write_bytes(b"MZ")
    # 0.2.7 까지의 스크립트처럼 옮기기만 한다
    subprocess.run(["powershell", "-NoProfile", "-Command", f"Move-Item -LiteralPath '{new}' -Destination '{moved}'"],
                   check=True)
    assert U.is_private_dacl(U._dacl(moved))
    chosen.write_bytes(b"MZ")
    icacls(chosen, "/inheritance:r", "/grant", "*S-1-5-32-544:F")
    before = U._dacl(chosen)
    for exe in (plain, moved, chosen):
        U.inherit_permissions(exe)
    assert U._dacl(moved) == U._dacl(plain) and ";;;BU)" in U._dacl(moved)
    assert U._dacl(chosen) == before


@win_only
def test_windows_script_restores_old_exe_when_new_one_is_missing(tmp_path):
    installed = tmp_path / "txt2epub.exe"
    installed.write_bytes(b"MZ old")
    work = tmp_path / "work"
    work.mkdir()
    p = U.start_install(installed, work / "없는파일.exe", pid=ended_pid(), platform="win32", relaunch=False)
    assert p.wait(timeout=120) == 0
    assert installed.read_bytes() == b"MZ old"
    assert not Path(f"{installed}.old").exists()
    assert "되돌렸습니다" in U.take_error()


def fake_app(folder: Path, text: str, name: str = U.APP_NAME) -> Path:
    """version.txt 로 어느 쪽인지 알아볼 수 있는 가짜 앱."""
    app = folder / f"{name}.app"
    binary = app / "Contents" / "MacOS" / name
    binary.parent.mkdir(parents=True)
    binary.write_text("#!/bin/sh\n")
    binary.chmod(0o755)
    (app / "version.txt").write_text(text)
    return app


def zipped(app: Path, out: Path) -> Path:
    subprocess.run(["/usr/bin/ditto", "-c", "-k", "--keepParent", str(app), str(out)], check=True)
    return out


mac_only = pytest.mark.skipif(sys.platform != "darwin", reason="맥의 ditto 로 실제 교체를 해 본다")


@mac_only
def test_mac_script_replaces_app(tmp_path):
    # 경로에 공백·따옴표·한글이 있어도 된다
    # 옛 이름(txt2epub.app)은 새 이름으로 바뀐다
    installed = fake_app(tmp_path / "내 앱's 폴더", "old", name="txt2epub")
    work = tmp_path / "work"
    work.mkdir()
    archive = zipped(fake_app(tmp_path / "build", "new"), work / MAC)
    p = U.start_install(installed, archive, pid=ended_pid(), platform="darwin", relaunch=False)
    assert p.wait(timeout=60) == 0, (work / "update.log").read_text()
    dest = U.installed_path(installed, "darwin")
    assert (dest / "version.txt").read_text() == "new"
    assert os.access(dest / "Contents" / "MacOS" / U.APP_NAME, os.X_OK)
    assert not installed.exists() and not Path(f"{installed}.old").exists() and not archive.exists()
    assert U.take_error() == ""


@mac_only
def test_mac_script_waits_for_the_app_to_exit(tmp_path):
    installed = fake_app(tmp_path / "apps", "old")
    work = tmp_path / "work"
    work.mkdir()
    archive = zipped(fake_app(tmp_path / "build", "new"), work / "a.zip")
    running = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    try:
        p = U.start_install(installed, archive, pid=running.pid, platform="darwin", relaunch=False)
        with pytest.raises(subprocess.TimeoutExpired):
            p.wait(timeout=2)
        assert (installed / "version.txt").read_text() == "old"  # 아직 손대지 않음
    finally:
        running.kill()
        running.wait()
    assert p.wait(timeout=60) == 0
    assert (installed / "version.txt").read_text() == "new"


@mac_only
def test_mac_script_keeps_old_app_when_archive_is_bad(tmp_path):
    installed = fake_app(tmp_path / "apps", "old")
    work = tmp_path / "work"
    work.mkdir()
    (work / "bad.zip").write_bytes(b"not a zip")
    p = U.start_install(installed, work / "bad.zip", pid=ended_pid(), platform="darwin", relaunch=False)
    assert p.wait(timeout=60) == 1
    assert (installed / "version.txt").read_text() == "old"
    assert "압축" in U.take_error()


@mac_only
def test_mac_script_restores_old_app_when_new_one_cannot_be_placed(tmp_path):
    installed = fake_app(tmp_path / "apps", "old")
    work = tmp_path / "work"
    work.mkdir()
    archive = zipped(fake_app(tmp_path / "build", "new"), work / "a.zip")
    script = U.mac_script(installed, archive, ended_pid(), work, U.error_file(), relaunch=False)
    # 새 앱을 놓는 단계만 실패하게 만든다
    broken, n = re.subn(r'if ! mv "\$NEW" "\$DEST"; then', 'if ! false; then', script)
    assert n == 1
    path = work / "update.sh"
    path.write_text(broken, encoding="utf-8")
    assert subprocess.run(["/bin/sh", str(path)], capture_output=True).returncode == 1
    assert (installed / "version.txt").read_text() == "old"
    assert not Path(f"{installed}.old").exists()
    assert "되돌렸습니다" in U.take_error()
