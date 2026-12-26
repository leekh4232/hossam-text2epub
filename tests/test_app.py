"""EPUB 변환기 창: 명령줄 인자 호환, pandoc 명령 구성, 실제 변환, 업데이트 확인 시점."""
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import zipfile
from pathlib import Path

import pytest
from PySide6.QtCore import QEvent, QMimeData, QPointF, Qt
from PySide6.QtGui import QDropEvent, QFontDatabase, QMouseEvent
from PySide6.QtWidgets import QApplication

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
    text = """---
title: "큰 \\"따옴표\\"" # 주석
author: '작은 ''따옴표'''
date: 2026 # 주석
rights: C#4
description: |
  여러 줄 글은
  pandoc 이 읽는다
publisher: [가, 나]
---
"""
    assert app_mod.read_yaml_meta(text) == {"title": '큰 "따옴표"', "author": "작은 '따옴표'", "date": "2026", "rights": "C#4"}


@pytest.mark.parametrize("head", [b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff\xc0\x00\x11\x08", b"GIF89a"])
def test_image_size_of_a_truncated_file(tmp_path, head):
    (tmp_path / "표지.png").write_bytes(head)
    assert app_mod.image_size(tmp_path / "표지.png") == (None, None, None)


ARGS = ["a b", "C:\\책\\style.css", "--x=C:\\끝 폴더\\", "100% & 책", '그는 "말" & <했다> 50%', "^캐럿^", "a&b", "(괄호)",
        "가;나", "--metadata=title=가", "\\"]


def test_batch_arguments_survive_a_round_trip():
    for arg in ARGS:
        assert app_mod.split_windows_args(subprocess.list2cmdline([arg, "끝"])) == [arg, "끝"]
        assert app_mod.split_bat_line(f"pandoc {app_mod.bat_arg(arg)} 끝") == ["pandoc", arg, "끝"]


@pytest.mark.skipif(sys.platform != "win32", reason="cmd 로 실제 배치 파일을 돌려 본다")
def test_batch_arguments_reach_the_program(tmp_path):
    show = tmp_path / "show.py"
    show.write_text("import json, sys; print(json.dumps(sys.argv[1:]))", encoding="utf-8")
    bat = tmp_path / "x.bat"
    line = " ^\r\n  ".join(map(app_mod.bat_arg, [sys.executable, str(show), *ARGS]))
    bat.write_text(f"@echo off\r\nchcp 65001 >nul\r\n{line}\r\n", encoding="utf-8", newline="")
    r = subprocess.run(["cmd", "/c", str(bat)], capture_output=True, encoding="utf-8")
    assert json.loads(r.stdout) == ARGS, r.stderr


def test_parse_bat_reads_windows_paths_and_a_full_program_path():
    res = app_mod.parse_bat('@echo off\r\n"C:\\내 도구\\pandoc.exe" ^\r\n --css=C:\\책\\style.css ^\r\n "책 1.md" -o 책.epub --toc\r\n')
    assert (res["css"], res["input"], res["output"], res["toc_page"]) == ("C:\\책\\style.css", "책 1.md", "책.epub", True)


def test_newest_pandoc_is_used(tmp_path, monkeypatch):
    old, new = tmp_path / "옛" / "pandoc", tmp_path / "새" / ("pandoc.exe" if app_mod.IS_WIN else "pandoc")
    for p in (old, new):
        p.parent.mkdir()
        p.write_bytes(b"")
    monkeypatch.setattr(app_mod.shutil, "which", lambda name: str(old))
    monkeypatch.setattr(app_mod, "PANDOC_DIR", new.parent)
    monkeypatch.setattr(app_mod, "pandoc_version",
                        lambda exe: ((9, 9, 9) if exe == new else (1, 0, 0) if exe == old else (3, 0, 0), ""))
    assert app_mod.find_pandoc() == new and app_mod.find_pandoc(old) == old  # 직접 지정한 것은 그대로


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


def test_book_without_front_matter_does_not_inherit_the_previous_one(window, tmp_path):
    second = tmp_path / "둘째.md"
    second.write_text("# 둘째 책\n\n## 1권\n", encoding="utf-8")
    w = window()
    w.v_meta["author"].set("미리 적은 작가")
    w.set_input(str(second))
    assert w.v_meta["author"].get() == "미리 적은 작가"  # 첫 원고보다 먼저 적은 것은 둔다
    w.set_input(str(write_book(tmp_path / "첫 책")))
    w.set_input(str(second))
    assert (w.v_meta["title"].get(), w.v_meta["author"].get(), w.v_meta["lang"].get()) == ("", "", "ko-KR")


def test_saved_batch_file_brings_the_settings_back(window, tmp_path, monkeypatch):
    book = write_book(tmp_path / "[소설] 100% & 책")
    font = shutil.copy(app_mod.RES_DIR / "Crimson-Roman.otf", book.parent / "내 글꼴.otf")
    bat = tmp_path / "저장.bat"
    monkeypatch.setattr(app_mod.QFileDialog, "getSaveFileName", lambda *a: (str(bat), ""))
    w = window()
    w.set_input(str(book))
    w.add_fonts([font])
    w.v_meta["title"].set('"따옴표" & 50%')
    for var, value in ((w.v_toc_depth, 3), (w.v_split, 2), (w.v_shift, 0), (w.v_toc_page, False), (w.v_title_page, False),
                       (w.v_extra, "--number-sections")):
        var.set(value)
    w.save_bat()
    assert b"\r\r\n" not in bat.read_bytes()
    w = window()
    w.load_bat(str(bat))
    assert w.v_input.get() == str(book) and w.v_meta["title"].get() == '"따옴표" & 50%'
    assert [f["name"] for f in w.fonts] == [*app_mod.BAT_DEFAULTS["fonts"], "내 글꼴.otf"]
    assert (w.v_toc_depth.get(), w.v_split.get(), w.v_shift.get(), w.v_toc_page.get(), w.v_title_page.get(),
            w.v_extra.get()) == (3, 2, 0, False, False, "--number-sections")


def test_quoted_extra_argument_keeps_its_spaces(window):
    w = window()
    w.v_extra.set('--lua-filter="내 폴더/a.lua"')
    assert w.build_cmd("a.md", "a.epub", "a.css")[-1] == "--lua-filter=내 폴더/a.lua"


def test_wrong_pandoc_choice_keeps_the_working_one(window, tmp_path, monkeypatch):
    w = window()
    w.pandoc_exe = good = Path("좋은 pandoc")
    (tmp_path / "아무.txt").write_text("x")
    monkeypatch.setattr(app_mod.QFileDialog, "getOpenFileName", lambda *a: (str(tmp_path / "아무.txt"), ""))
    w.pick_pandoc()
    assert w.pandoc_exe == good


def test_names_that_look_like_tags_are_shown_as_they_are(window):
    w = window()
    w.v_meta["title"].set("<b>굵은</b> 제목")
    assert w.book_title.text() == "<b>굵은</b> 제목" and w.book_title.textFormat() == Qt.PlainText
    assert app_mod.plain("a <b>c</b>\nd") == "a &lt;b&gt;c&lt;/b&gt;<br>d" and app_mod.plain("그냥 글\n<제목>") == "그냥 글\n<제목>"


def test_log_and_banner_follow_the_theme(window):
    w = window()
    w.set_theme("dark")
    w.write_log("적은 글")
    dark = w.log.toHtml()
    w.set_theme("light")
    text = app_mod.THEMES["light"]["text"]
    assert text in w.log.toHtml() and text not in dark and w.log.toPlainText().count("적은 글") == 1
    w.clear_log()
    w.set_theme("system")
    assert w.log.toPlainText() == ""


def test_window_fits_a_small_scaled_screen(window):
    w = window()
    # 한글 글꼴이 없는 빌드 서버에서는 대체 글자가 넓게 나오므로, 프로그램에 든 글꼴로 잰다
    font = QFontDatabase.addApplicationFont(str(app_mod.RES_DIR / "Pretendard-Medium.otf"))
    w.setStyleSheet(f'* {{ font-family: "{QFontDatabase.applicationFontFamilies(font)[0]}"; }}')
    w.ensurePolished()
    hint = w.minimumSizeHint()
    assert w.minimumWidth() <= 853 and w.minimumHeight() <= 440  # 1280×720 의 150% 와 1920×1080 의 200%
    assert hint.width() <= w.minimumWidth() and hint.height() <= w.minimumHeight()


def test_opening_the_result_without_a_reader_is_explained(window, monkeypatch, tmp_path):
    said = []
    monkeypatch.setattr(app_mod, "open_path", lambda p: (_ for _ in ()).throw(OSError("연결된 프로그램 없음")))
    w = window()
    monkeypatch.setattr(w, "error_box", lambda title, text: said.append(text))
    w.open_result(tmp_path / "책.epub")
    assert "전자책 뷰어" in said[0]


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
    assert pick.parentWidget().height() >= pick.geometry().bottom()  # 자리가 모자라면 굴려서 닿는다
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


def finish(qapp, w):
    assert pump(qapp, lambda: w.result["status"] != "closed")
    return w.result


def ready(window, book, *argv):
    """원고를 고르고 바로 변환할 수 있는 창."""
    w = window(*(argv or ("--result-json", os.devnull)))  # 시작할 때의 업데이트 확인이 섞이지 않게
    w.check_pandoc()
    w.set_input(str(book))
    return w


@needs_pandoc
def test_text_kept_in_description_and_broken_characters_removed(window, qapp, tmp_path):
    txt = tmp_path / "원고.txt"
    txt.write_text("# 책\n*별* _밑줄_ 소개\n---\n1장 첫(1)\n본문\x00\x1f 끝\n* * *\n(1) 다음\n", encoding="utf-8")
    w = ready(window, txt)
    w.v_meta["author"].set("호쌤")
    w.start()
    result = finish(qapp, w)
    assert result["status"] == "done", result
    with zipfile.ZipFile(result["output"]) as z:
        assert "<dc:description>*별* _밑줄_ 소개</dc:description>" in z.read("EPUB/content.opf").decode()
    assert subprocess.run([sys.executable, "-m", "txt2epub", "check_epub", result["output"]]).returncode == 0


@needs_pandoc
def test_two_quick_clicks_convert_once(window, qapp, tmp_path, monkeypatch):
    w = ready(window, write_book(tmp_path / "책"))
    w.show()
    runs, run = [], w.run_pandoc
    monkeypatch.setattr(w, "run_pandoc", lambda *a: (runs.append(a), run(*a)))
    spot = QPointF(10, 10)
    for kind, down in ((QEvent.MouseButtonPress, Qt.LeftButton), (QEvent.MouseButtonRelease, Qt.NoButton)) * 2:
        QApplication.postEvent(w.btn_run, QMouseEvent(kind, spot, w.btn_run.mapToGlobal(spot), Qt.LeftButton, down, Qt.NoModifier))
    assert finish(qapp, w)["status"] == "done"
    pump(qapp, lambda: False, timeout=0.3)
    assert len(runs) == 1 and w.btn_run.isEnabled()


@needs_pandoc
def test_unexpected_error_ends_the_conversion(window, qapp, tmp_path, monkeypatch):
    monkeypatch.setattr(app_mod.zipfile.ZipFile, "testzip", lambda self: (_ for _ in ()).throw(RuntimeError("고장")))
    w = ready(window, write_book(tmp_path / "책"))
    w.start()
    assert "고장" in finish(qapp, w)["message"] and w.btn_run.isEnabled()


@needs_pandoc
def test_cancel_works_before_pandoc_starts_and_while_checking(window, qapp, tmp_path, monkeypatch):
    book = write_book(tmp_path / "책")
    old = book.parent / "시험 도서ㅣ호쌤.epub"
    old.write_bytes(b"old book")
    w = ready(window, book)
    w.start()
    w.cancel()
    assert finish(qapp, w)["status"] == "cancelled"
    w.result = {"status": "closed"}
    monkeypatch.setattr(app_mod.zipfile.ZipFile, "testzip", lambda self: w.cancel())
    w.start()
    assert finish(qapp, w)["status"] == "cancelled"
    assert sorted(p.name for p in book.parent.iterdir()) == ["시험 도서ㅣ호쌤.epub", "책.md"] and old.read_bytes() == b"old book"


@needs_pandoc
def test_md_is_not_overwritten_when_the_conversion_cannot_start(window, tmp_path):
    txt = tmp_path / "원고.txt"
    txt.write_text("1장 첫(1)\n\n본문\n", encoding="utf-8")
    md = tmp_path / "원고.md"
    md.write_text("손본 글", encoding="utf-8")
    w = ready(window, txt)
    (tmp_path / "표지.png").write_bytes(b"\x89PNG\r\n\x1a\n")  # 잘린 그림
    w.v_cover.set(str(tmp_path / "표지.png"))
    w.start()
    assert w.result["status"] == "fail" and "커버" in w.result["message"] and w.btn_run.isEnabled()
    assert md.read_text(encoding="utf-8") == "손본 글"


@needs_pandoc
def test_relative_paths_and_a_removed_temp_folder(window, qapp, tmp_path, monkeypatch):
    write_book(tmp_path / "폴더")
    (tmp_path / "ansi.css").write_bytes("p { margin: 0 } /* 한글 */".encode("cp949"))
    monkeypatch.chdir(tmp_path)
    w = ready(window, "폴더/책.md")
    w.v_output.set("결과.epub")
    w.v_css_custom.set(str(tmp_path / "ansi.css"))
    w.v_css_mode.set("custom")
    shutil.rmtree(w.tmp())  # 며칠 켜 두어 운영체제가 지운 경우
    w.start()
    result = finish(qapp, w)
    assert result["status"] == "done" and Path(result["output"]) == tmp_path / "폴더" / "결과.epub", result


@needs_pandoc
def test_epub2_counts_its_table_of_contents(window, qapp, tmp_path):
    w = ready(window, write_book(tmp_path / "책"))
    w.v_to.set("epub2")
    w.start()
    result = finish(qapp, w)
    r = subprocess.run([sys.executable, "-m", "txt2epub", "check_epub", result["output"], "--toc", str(result["toc_items"])])
    assert r.returncode == 0


@pytest.mark.parametrize("before", [None, '{"status": "done"}'])
def test_closing_the_window_is_recorded(window, tmp_path, before):
    result = tmp_path / "새 폴더" / "결과.json"
    if before:
        result.parent.mkdir()
        result.write_text(before)  # 지난번 결과를 이번 것으로 읽지 않게 한다
    window("--input", str(write_book(tmp_path / "책")), "--result-json", str(result)).close()
    assert json.loads(result.read_text(encoding="utf-8"))["status"] == "closed"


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


def test_manual_update_check_during_the_automatic_one_is_answered(window, qapp, monkeypatch):
    shown, go = [], threading.Event()
    monkeypatch.setattr(app_mod.QMessageBox, "information", lambda parent, title, text: shown.append(text))
    monkeypatch.setattr(update, "find_update", lambda *a: go.wait(10) and None)
    w = window("--input", "없는.md")
    w.check_update(manual=False)
    w.check_update(manual=True)
    go.set()
    assert pump(qapp, lambda: shown, timeout=10) and "가장 새 버전" in shown[0]


@pytest.mark.parametrize("broken", ["work_dir", "download"])
def test_update_dialog_reports_disk_errors(qapp, monkeypatch, broken):
    said = []
    monkeypatch.setattr(update, "install_target", lambda: Path("txt2epub.exe"))
    monkeypatch.setattr(update, "pick_asset", lambda release: release.assets[0])
    monkeypatch.setattr(update, broken, lambda *a: (_ for _ in ()).throw(OSError("공간 없음")))
    monkeypatch.setattr(app_mod.QMessageBox, "warning", lambda parent, title, text: said.append(text))
    d = app_mod.UpdateDialog(None, RELEASE, "0.1.0")
    d.start()
    assert pump(qapp, lambda: said, timeout=10) and "공간 없음" in said[0] and d.btn_go.isEnabled()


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


def test_pandoc_is_downloaded_without_the_github_api(tmp_path, monkeypatch):
    """api.github.com 의 조회 한도와 상관없이, 태그로 만든 주소에서 바로 받는다."""
    import io
    import zipfile
    exe = 'pandoc.exe' if app_mod.IS_WIN else 'pandoc'
    body = io.BytesIO()
    with zipfile.ZipFile(body, 'w') as z:
        z.writestr(f'pandoc-3.15/{exe}', 'x')
    urls = []

    class Response(io.BytesIO):
        headers = {'content-length': str(len(body.getvalue()))}

    monkeypatch.setattr(app_mod.update, 'latest_tag', lambda repo: '3.15')
    monkeypatch.setattr(app_mod.update, 'urlopen', lambda req, timeout: urls.append(req.full_url) or Response(body.getvalue()))
    monkeypatch.setattr(app_mod, 'PANDOC_DIR', tmp_path / 'bin')
    monkeypatch.setattr(app_mod, 'pandoc_version', lambda p: '3.15')
    monkeypatch.setattr(app_mod, 'IS_MAC', not app_mod.IS_WIN)
    assert app_mod.install_pandoc(lambda *a: None).read_bytes() == b'x'
    assert re.fullmatch(r'https://github\.com/jgm/pandoc/releases/download/3\.15/pandoc-3\.15-'
                        r'(windows-x86_64|arm64-macOS|x86_64-macOS)\.zip', urls[0]) and len(urls) == 1
