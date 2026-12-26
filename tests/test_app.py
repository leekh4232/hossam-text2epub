"""EPUB 변환기 창: 명령줄 인자 호환, pandoc 명령 구성, 실제 변환, 업데이트 확인 시점."""
import json
import os
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path

import pytest
from PySide6.QtCore import QMimeData, QPointF, Qt
from PySide6.QtGui import QDropEvent

from conftest import PANDOC, needs_pandoc

app_mod = pytest.importorskip("txt2epub.app")
from txt2epub import update  # noqa: E402

BOOK = """---
title: "시험 도서"
author: "호쌤"
lang: ko-KR
---

# 시험 도서

## 1권

### 1장 첫 만남

#### 첫 만남 (1)

비가 그친 아침이었다.

#### 첫 만남 (2)

우리는 말없이 걸었다.
"""


def pump(qapp, until, timeout=60):
    end = time.time() + timeout
    while time.time() < end and not until():
        qapp.processEvents()
        time.sleep(0.02)
    return until()


# ------------------------------------------------------------ 명령줄 인자


def test_command_line_arguments_are_unchanged():
    """text-to-epub 스킬이 쓰는 인자를 그대로 받는다."""
    o = app_mod.parse_args(["--input", "책.md", "--output", "책.epub", "--cover", "", "--meta", "title=제목",
                            "--meta", "author=작가", "--auto", "--close-on-done", "--result-json", "결과.json"])
    assert (o.input, o.output, o.cover, o.meta) == ("책.md", "책.epub", "", ["title=제목", "author=작가"])
    assert o.auto and o.close_on_done and o.result_json == "결과.json" and not o.check and o.selftest is None
    assert app_mod.parse_args(["--check"]).check
    assert app_mod.parse_args(["--selftest"]).selftest == "" and app_mod.parse_args(["--selftest", "결과.txt"]).selftest == "결과.txt"


def test_check_reports_pandoc_and_builtin_resources():
    r = subprocess.run([sys.executable, "-m", "txt2epub", "--check"], capture_output=True, encoding="utf-8",
                       env={**__import__("os").environ, "PYTHONUTF8": "1"})
    if PANDOC:
        assert r.returncode == 0 and "내장 리소스: 정상" in r.stdout
    else:
        assert r.returncode == 1 and "pandoc 없음" in r.stdout


def test_builtin_resources_exist_with_their_licenses():
    names = {p.name for p in app_mod.RES_DIR.iterdir()}
    assert {"style.css", *app_mod.BAT_DEFAULTS["fonts"]} <= names
    for font in app_mod.BAT_DEFAULTS["fonts"]:
        assert app_mod.font_signature_ok(app_mod.RES_DIR / font)
        assert font.split("-")[0] + "-LICENSE.txt" in names  # 글꼴마다 라이선스 전문을 함께 둔다
    css = (app_mod.RES_DIR / "style.css").read_text(encoding="utf-8")
    for font in app_mod.BAT_DEFAULTS["fonts"]:
        assert f'url("../fonts/{font}")' in css


# ------------------------------------------------------------ 작은 함수


def test_epub_filename_rule():
    assert app_mod.epub_filename("시험 도서", "호쌤") == "시험 도서ㅣ호쌤.epub"
    assert app_mod.epub_filename('제목: "부제"?', "") == "제목_ _부제__.epub"
    assert app_mod.epub_filename("", "호쌤") is None


def test_glob_escape_keeps_special_characters_literal():
    assert app_mod.glob_escape("/책/[소설] 원고/a*b?.otf") == "/책/[[]소설] 원고/a[*]b[?].otf"
    assert app_mod.glob_escape(r"C:\글꼴\KoPub.otf") == r"C:\글꼴\KoPub.otf"


def test_read_yaml_meta():
    assert app_mod.read_yaml_meta(BOOK) == {"title": "시험 도서", "author": "호쌤", "lang": "ko-KR"}
    assert app_mod.read_yaml_meta("# 제목만 있는 글\n") == {}


# ------------------------------------------------------------ 창


@pytest.fixture
def window(qapp, tmp_path, monkeypatch):
    monkeypatch.setattr(app_mod.QMessageBox, "question", lambda *a, **k: app_mod.QMessageBox.Yes)
    for name in ("warning", "critical", "information"):
        monkeypatch.setattr(app_mod.QMessageBox, name, lambda *a, **k: None)
    made = []

    def make(*argv):
        w = app_mod.App(app_mod.parse_args(list(argv)))
        made.append(w)
        return w

    yield make
    for w in made:
        w.poller.stop()
        w.close()


def test_selecting_a_book_fills_metadata_and_output_name(window, tmp_path):
    md = tmp_path / "책.md"
    md.write_text(BOOK, encoding="utf-8")
    w = window()
    assert w.v_meta["title"].get() == "" and w.v_meta["lang"].get() == "ko-KR"  # 다른 책의 예시값을 채워 두지 않는다
    w.set_input(str(md))
    assert (w.v_meta["title"].get(), w.v_meta["author"].get()) == ("시험 도서", "호쌤")
    assert w.v_output.get() == str(tmp_path / "시험 도서ㅣ호쌤.epub")


def test_settings_are_kept_away_from_the_users_own(window):
    """테스트가 이 컴퓨터에서 쓰는 앱의 설정을 덮어쓴 적이 있다."""
    w = window()
    assert Path(w.settings.fileName()) == Path(os.environ["TXT2EPUB_SETTINGS"])
    w.close()
    w.settings.sync()
    assert Path(os.environ["TXT2EPUB_SETTINGS"]).is_file()


def write_book(folder, name="책.md", cover=False):
    folder.mkdir(exist_ok=True)
    (folder / name).write_text(BOOK, encoding="utf-8")
    if cover:
        assert app_mod.make_icon_pixmap(64).save(str(folder / "cover.png"))
    return folder / name


def test_cover_of_the_previous_book_is_cleared(window, tmp_path):
    first = write_book(tmp_path / "첫 책", cover=True)
    second = write_book(tmp_path / "둘째 책")
    w = window()
    w.set_input(str(first))
    assert w.v_cover.get() == str(first.parent / "cover.png")
    w.set_input(str(second))
    assert w.v_cover.get() == ""


def test_cover_chosen_for_this_book_is_kept(window, tmp_path):
    book, cover = write_book(tmp_path / "책"), str(tmp_path / "고른 표지.png")
    app_mod.make_icon_pixmap(64).save(cover)
    w = window()
    w.v_cover.set(cover)
    w.set_input(str(book))  # 첫 원고보다 먼저 고른 표지
    assert w.v_cover.get() == cover
    w.set_input(str(write_book(book.parent, "책.txt")))  # 같은 원고의 txt 와 md 를 오갈 때
    assert w.v_cover.get() == cover


def test_cover_dropped_together_with_a_new_book_is_kept(window, tmp_path):
    cover = tmp_path / "표지.png"
    app_mod.make_icon_pixmap(64).save(str(cover))
    w = window()
    w.set_input(str(write_book(tmp_path / "첫 책", cover=True)))
    data = QMimeData()
    data.setUrls([app_mod.QUrl.fromLocalFile(str(p)) for p in (cover, write_book(tmp_path / "둘째 책"))])
    w.dropEvent(QDropEvent(QPointF(5, 5), Qt.CopyAction, data, Qt.LeftButton, Qt.NoModifier))
    assert (Path(w.v_input.get()).parent.name, Path(w.v_cover.get())) == ("둘째 책", cover)


def test_cover_shrinks_instead_of_covering_the_buttons(window, qapp, tmp_path):
    w = window("--input", str(write_book(tmp_path / "책", cover=True)))  # 시작할 때의 업데이트 확인이 섞이지 않게
    w.set_input(w.opts.input)
    w.show()
    w.resize(w.minimumSize())
    w.result_banner.show_msg("ok", "EPUB 을 만들었습니다", "크기\n폴더", [("폴더 열기", lambda: None, "primary")])
    pick = next(b for b in w.findChildren(app_mod.QPushButton) if b.text() == "커버 고르기")
    view = w.cover_view
    assert pump(qapp, lambda: view.height() < 320, timeout=5)
    assert view.geometry().bottom() < w.lbl_cover.geometry().top() < pick.geometry().top()
    assert view.pixmap().height() <= view.height()
    w.result_banner.hide()
    w.resize(1200, 800)
    assert pump(qapp, lambda: view.height() == 320, timeout=5) and view.pixmap().height() > 200


def test_finished_pandoc_install_is_announced(window, qapp, monkeypatch):
    monkeypatch.setattr(app_mod, "find_pandoc", lambda custom=None: Path("pandoc"))
    monkeypatch.setattr(app_mod, "pandoc_version", lambda exe: ((3, 1, 0), "3.1"))
    w = window("--input", "없는.md")
    assert pump(qapp, lambda: w.pandoc_exe, timeout=5)  # 창을 열 때의 확인이 끝난 뒤에 설치를 시작한 것처럼
    w.installing = True
    w.msgq.put(("dl_done", True, "pandoc"))
    assert pump(qapp, lambda: not w.installing, timeout=5)
    assert not w.pandoc_banner.isHidden() and w.pandoc_banner.title.text() == "pandoc 을 받았습니다"


def test_message_box_buttons_are_korean(qapp):
    assert app_mod.use_korean(qapp)
    box = app_mod.QMessageBox()
    texts = [box.addButton(getattr(app_mod.QMessageBox, name)).text() for name in ("Yes", "No", "Cancel")]
    assert texts == (["예", "아니요", "취소"] if app_mod.IS_MAC else ["예(&Y)", "아니요(&N)", "취소"])
    assert app_mod.QApplication.translate("없는 갈래", "Hello") == "Hello"  # 번역이 없으면 원문 그대로


@needs_pandoc
def test_txt_without_author_leaves_no_empty_creator(window, qapp, tmp_path):
    txt = tmp_path / "원고.txt"
    txt.write_text("1권\n\n1장 첫 만남(1)\n\n비가 그쳤다.\n", encoding="utf-8")
    w = window("--input", str(txt), "--auto")
    assert pump(qapp, lambda: w.result.get("status") != "closed")
    assert w.result["status"] == "done", w.result
    with zipfile.ZipFile(w.result["output"]) as z:
        opf = next(z.read(n).decode("utf-8") for n in z.namelist() if n.endswith(".opf"))
    assert "<dc:creator" not in opf


def test_build_cmd_uses_builtin_resources_and_defaults(window, tmp_path):
    w = window()
    w.pandoc_ver = (3, 1, 0)
    cmd = w.build_cmd(tmp_path / "책.md", tmp_path / "책.epub", w.css_source())
    for arg in ("--to=epub3", "--toc-depth=2", "--shift-heading-level-by=-1", "--split-level=3", "--toc",
                f"--css={app_mod.RES_DIR / 'style.css'}", "--metadata=lang=ko-KR"):
        assert arg in cmd
    fonts = [a for a in cmd if a.startswith("--epub-embed-font=")]
    assert fonts == [f"--epub-embed-font={app_mod.glob_escape(app_mod.RES_DIR / n)}" for n in app_mod.BAT_DEFAULTS["fonts"]]
    w.pandoc_ver = (2, 19, 0)  # pandoc 3 미만은 옛 옵션 이름을 쓴다
    assert "--epub-chapter-level=3" in w.build_cmd("a.md", "a.epub", w.css_source())


@needs_pandoc
def test_auto_convert_writes_epub_and_result_json(window, qapp, tmp_path):
    """--auto --close-on-done --result-json: 창이 뜨자마자 변환하고, 결과를 JSON 으로 남기고, 스스로 닫힌다."""
    folder = tmp_path / "[소설] 원고"  # 대괄호가 든 폴더에서도 된다
    folder.mkdir()
    md = folder / "책.md"
    md.write_text(BOOK, encoding="utf-8")
    result = tmp_path / "결과.json"
    w = window("--input", str(md), "--cover", "", "--auto", "--close-on-done", "--result-json", str(result))
    w.show()
    assert pump(qapp, lambda: w.result.get("status") != "closed"), "변환이 끝나지 않음"
    data = json.loads(result.read_text(encoding="utf-8"))
    assert data["status"] == "done" and w.exit_code == 0, data
    assert data["toc_items"] == 2 and data["fonts"] == len(app_mod.BAT_DEFAULTS["fonts"]) and data["warnings"] == 0
    assert Path(data["output"]) == folder / "시험 도서ㅣ호쌤.epub"
    with zipfile.ZipFile(data["output"]) as z:
        assert z.testzip() is None
    assert pump(qapp, lambda: not w.isVisible(), timeout=10), "변환 뒤 창이 닫히지 않음"


@needs_pandoc
def test_fonts_in_a_folder_with_brackets_are_embedded(tmp_path):
    """pandoc 은 글꼴 경로를 glob 으로 읽는다. 대괄호가 든 폴더의 글꼴도 담겨야 한다."""
    fonts = tmp_path / "[글꼴] 모음"
    fonts.mkdir()
    font = shutil.copy(app_mod.RES_DIR / "Crimson-Roman.otf", fonts)
    (tmp_path / "책.md").write_text(BOOK, encoding="utf-8")
    out = tmp_path / "책.epub"
    r = subprocess.run([PANDOC, str(tmp_path / "책.md"), "-o", str(out), f"--epub-embed-font={app_mod.glob_escape(font)}"],
                       capture_output=True, encoding="utf-8")
    assert r.returncode == 0 and "WARNING" not in r.stderr, r.stderr
    with zipfile.ZipFile(out) as z:
        assert any(n.endswith("Crimson-Roman.otf") for n in z.namelist())


def test_missing_input_is_recorded_as_failure(window, qapp, tmp_path):
    result = tmp_path / "결과.json"
    w = window("--input", str(tmp_path / "없는.md"), "--auto", "--result-json", str(result))
    assert pump(qapp, lambda: result.exists(), timeout=10)
    assert json.loads(result.read_text(encoding="utf-8"))["status"] == "fail" and w.exit_code == 1


# ------------------------------------------------------------ 업데이트


RELEASE = update.Release("9.9.9", "## 바뀐 점\n- 시험", f"https://github.com/{update.REPO}/releases/tag/v9.9.9",
                         tuple(update.Asset(name, "", 1) for name in update.ASSET_NAMES.values()))


def test_update_check_runs_on_plain_start_only(window, qapp, monkeypatch, tmp_path):
    """명령줄로 변환을 맡긴 실행에서는 업데이트 알림이 끼어들지 않는다."""
    calls = []
    monkeypatch.setattr(app_mod.App, "check_update", lambda self, manual=True: calls.append((self, manual)))
    monkeypatch.setattr(app_mod.App, "finish_update", lambda self: calls.append((self, "error")))
    plain, job = window(), window("--input", "없는.md", "--result-json", str(tmp_path / "r.json"))
    off = window()
    off.settings.setValue("update_check", False)
    quiet = window()  # '시작할 때 업데이트 확인'을 끈 뒤에 연 창
    pump(qapp, lambda: False, timeout=2.6)
    off.settings.setValue("update_check", True)
    assert (plain, False) in calls and (plain, "error") in calls
    assert not [c for c in calls if c[0] is job]
    assert (quiet, False) not in calls


def test_update_leftovers_are_cleaned_unless_the_last_update_failed(window, qapp, monkeypatch, tmp_path):
    cleaned, shown = [], []
    monkeypatch.setattr(app_mod, "IS_WIN", True)
    exe = tmp_path / "Hossam Text2Epub.exe"
    monkeypatch.setattr(update, "install_target", lambda: exe)
    monkeypatch.setattr(update, "clean_up", cleaned.append)
    monkeypatch.setattr(app_mod.App, "warn_box", lambda self, title, text: shown.append(title))
    w = window("--input", "없는.md")  # 명령줄 작업에서는 저절로 불리지 않는다
    monkeypatch.setattr(update, "take_error", lambda: "교체 실패")
    w.finish_update()
    assert shown == ["업데이트 실패"] and not cleaned
    monkeypatch.setattr(update, "take_error", lambda: "")
    w.finish_update()
    assert pump(qapp, lambda: cleaned == [exe], timeout=5)


def test_update_check_failure_is_silent_on_start_and_reported_on_manual_check(window, qapp, monkeypatch):
    shown = []
    monkeypatch.setattr(app_mod.QMessageBox, "warning", lambda parent, title, text: shown.append(text))
    monkeypatch.setattr(app_mod.QMessageBox, "information", lambda parent, title, text: shown.append(text))
    w = window("--input", "없는.md")  # 시작할 때의 자동 확인이 섞이지 않게 명령줄 작업으로 연다
    for manual in (False, True):
        w.check_update(manual=manual)  # conftest 가 네트워크를 막아 두었으므로 실패한다
        assert pump(qapp, lambda: not w.update_checking, timeout=10)
        pump(qapp, lambda: False, timeout=0.2)
    assert len(shown) == 1 and "확인하지 못했습니다" in shown[0]  # 직접 확인했을 때만 알린다

    monkeypatch.setattr(update, "find_update", lambda current, skipped, manual: None)
    w.check_update(manual=True)
    assert pump(qapp, lambda: len(shown) == 2, timeout=10) and "가장 새 버전" in shown[1]


def test_help_button_opens_manual_page(window, monkeypatch):
    opened = []
    monkeypatch.setattr(app_mod.QDesktopServices, "openUrl", lambda url: opened.append(url.toString()))
    w = window()
    next(b for b in w.findChildren(app_mod.QPushButton) if b.text() == "도움말").click()
    assert opened == ["https://hossam.kr/apps/hossam-text2epub/manual.html"]


def test_update_dialog_offers_release_page_when_run_from_source(qapp, monkeypatch):
    opened = []
    monkeypatch.setattr(app_mod.QDesktopServices, "openUrl", lambda url: opened.append(url.toString()))
    d = app_mod.UpdateDialog(None, RELEASE, "0.1.0")
    assert not d.installable and d.btn_go.text() == "릴리스 페이지 열기" and "소스로 실행 중" in d.note.text()
    d.open_page()
    assert opened == [RELEASE.page]
    d = app_mod.UpdateDialog(None, RELEASE, "0.1.0")
    d.skip()
    assert d.skipped and not d.restart


def test_update_dialog_downloads_then_asks_to_restart(qapp, tmp_path, monkeypatch):
    target, started = tmp_path / "txt2epub.exe", []
    monkeypatch.setattr(update, "install_target", lambda: target)
    monkeypatch.setattr(update, "pick_asset", lambda release: release.assets[0])

    def fake_download(asset, folder, progress=None, cancelled=None):
        progress(5, 10)
        (folder / asset.name).write_bytes(b"new")
        return folder / asset.name

    monkeypatch.setattr(update, "download", fake_download)
    monkeypatch.setattr(update, "start_install", lambda target, path: started.append((target, path)))
    d = app_mod.UpdateDialog(None, RELEASE, "0.1.0")
    assert d.installable and d.btn_go.text() == "지금 업데이트"
    d.start()
    assert pump(qapp, lambda: d.restart, timeout=10)
    assert started and started[0][0] == target and started[0][1].read_bytes() == b"new"
    shutil.rmtree(started[0][1].parent, ignore_errors=True)


def test_update_dialog_refuses_to_restart_during_conversion(qapp, monkeypatch):
    monkeypatch.setattr(update, "install_target", lambda: Path("txt2epub.exe"))
    monkeypatch.setattr(update, "pick_asset", lambda release: release.assets[0])
    said = []
    monkeypatch.setattr(app_mod.QMessageBox, "information", lambda parent, title, text: said.append(text))
    d = app_mod.UpdateDialog(None, RELEASE, "0.1.0", busy=lambda: True)
    d.start()
    assert said and "변환이 진행 중" in said[0] and not d.timer.isActive()
