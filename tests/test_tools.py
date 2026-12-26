"""txt2md · merge_txt · check_epub: 모듈로도, `txt2epub <도구>` 명령으로도 같은 일을 한다."""
import json
import subprocess
import sys
import unicodedata
import zipfile
from pathlib import Path

import pytest

from conftest import PANDOC, needs_pandoc
from txt2epub import merge_txt, txt2md
from txt2epub.app import BAT_DEFAULTS

# 직접 쓴 짧은 원고 (형식 A: N권 / N장 제목(n))
MANUSCRIPT = """1권

1장 첫 만남(1)

비가 그친 아침이었다.

☆ ☆ ☆

골목 끝에서 누군가 손을 흔들었다.

1장 첫 만남(2)

?

우리는 말없이 걸었다.

2권

2장 다시 봄(1)

계절이 한 바퀴 돌았다.
"""


def run(*args):
    """빌드한 실행 파일과 같은 시작점(`python -m txt2epub`)으로 도구를 실행한다."""
    return subprocess.run([sys.executable, "-m", "txt2epub", *map(str, args)], capture_output=True,
                          encoding="utf-8", env={**__import__("os").environ, "PYTHONUTF8": "1"})


# ------------------------------------------------------------ txt2md


def test_convert_builds_heading_structure():
    md, rep = txt2md.convert(MANUSCRIPT.splitlines(), "시험 도서", "호쌤", date="2026-12-10")
    headings = [line for line in md.splitlines() if line.startswith("#")]
    assert headings == ["# 시험 도서", "## 1권", "### 1장 첫 만남", "#### 첫 만남 (1)", "#### 첫 만남 (2)",
                        "## 2권", "### 2장 다시 봄", "#### 다시 봄 (1)"]
    assert (rep["volumes"], rep["chapters"], rep["episodes"], rep["removed_broken"]) == (2, 2, 3, 1)
    assert md.startswith('---\ntitle: "시험 도서"\nauthor: "호쌤"\nlang: ko-KR\ndate: "2026-12-10"\n---\n')
    assert '<p class="scene-break">☆ ☆ ☆</p>' in md


@pytest.mark.parametrize("text, expected", [
    ("1장 첫(1)\n가\n2장 둘(1)\n나", ["## 본편", "### 1장 첫", "#### 첫 (1)", "### 2장 둘", "#### 둘 (1)"]),
    ("프롤로그(1)\n가\n1장 첫(1)\n나", ["## 본편", "### 프롤로그", "#### 프롤로그 (1)", "### 1장 첫", "#### 첫 (1)"]),
    ("프롤로그(1)\n가\n프롤로그(2)\n나\n1권\n1장 첫(1)\n다",
     ["## 프롤로그", "#### 프롤로그 (1)", "#### 프롤로그 (2)", "## 1권", "### 1장 첫", "#### 첫 (1)"]),
    ("서장 ― 처음\n가\n1권\n1장 첫(1)\n나", ["## 서장 처음", "## 1권", "### 1장 첫", "#### 첫 (1)"]),
    ("프롤로그(1)\n가\n# 2\n책 1권 (2화)\n1장 ― 첫 (1)\n나",
     ["## 프롤로그", "#### 프롤로그 (1)", "## 1권", "### 1장 첫", "#### 첫 (1)"]),
    ("서장 ― 처음\n가\n1장 ― 첫 (1)\n나", ["## 본편", "### 서장 처음", "### 1장 첫", "#### 첫 (1)"]),
    # 앞 본문이나 소개가 있어도 장은 본편 아래에 둔다
    ("머리글\n1장 첫(1)\n가", ["## 작품 소개", "## 본편", "### 1장 첫", "#### 첫 (1)"]),
    ("소개\n---\n프롤로그(1)\n가\n1장 첫(1)\n나",
     ["## 작품 소개", "## 본편", "### 프롤로그", "#### 프롤로그 (1)", "### 1장 첫", "#### 첫 (1)"]),
    ("소개\n---\n1장 ― 첫 (1)\n가", ["## 작품 소개", "## 본편", "### 1장 첫", "#### 첫 (1)"]),
    # 소개 뒤, 권 앞의 프롤로그와 서장은 권과 같은 수준에 둔다
    ("소개\n---\n프롤로그(1)\n가\n1권\n1장 첫(1)\n나",
     ["## 작품 소개", "## 프롤로그", "#### 프롤로그 (1)", "## 1권", "### 1장 첫", "#### 첫 (1)"]),
    ("소개\n---\n서장 ― 처음\n가\n# 2\n책 1권 (2화)\n1장 ― 첫 (1)\n나",
     ["## 작품 소개", "## 서장 처음", "## 1권", "### 1장 첫", "#### 첫 (1)"]),
    # 권 줄 없이 나온 장은 뒤에 권이 있어도 본편 아래에 둔다
    ("소개\n---\n1장 첫(1)\n가\n2권\n2장 둘(1)\n나",
     ["## 작품 소개", "## 본편", "### 1장 첫", "#### 첫 (1)", "## 2권", "### 2장 둘", "#### 둘 (1)"]),
    # 권 줄이 앞에 있는 원고는 전과 같다
    ("소개\n---\n1권\n1장 첫(1)\n가", ["## 작품 소개", "## 1권", "### 1장 첫", "#### 첫 (1)"]),
])
def test_convert_without_a_leading_volume_line(text, expected):
    """권 줄 없이 장이나 프롤로그로 시작해도 본문이 「작품 소개」 아래로 들어가지 않는다."""
    md, _ = txt2md.convert(text.splitlines(), "책", "호쌤")
    assert [line for line in md.splitlines() if line.startswith("#")] == ["# 책", *expected]


@pytest.mark.parametrize("text, expected", [
    # 본문의 구분선(---) 앞에 회차가 있으면 소개가 아니다
    ("1권\n1장 첫(1)\n가\n---\n나", ["## 1권", "### 1장 첫", "#### 첫 (1)"]),
    # 형식 B·D·E 에 권 줄이 있으면 본편을 따로 열지 않는다
    ("1권\n1. 첫 (1)\n가\n2권\n2. 둘 (1)\n나", ["## 1권", "### 첫", "#### 첫 (1)", "## 2권", "### 둘", "#### 둘 (1)"]),
    ("1권\n1화. 첫\n가", ["## 1권", "### 첫"]),
    ("1권\n[001] 첫 1.\n가", ["## 1권", "### 첫", "#### 첫 (1)"]),
    # 권마다 있는 에필로그
    ("1권\n에필로그 : 하나 (1)\n가\n2권\n1장 둘(1)\n나\n에필로그 : 셋 (1)\n다",
     ["## 1권", "## 에필로그", "### 하나", "#### 하나 (1)", "## 2권", "### 1장 둘", "#### 둘 (1)",
      "## 에필로그", "### 셋", "#### 셋 (1)"]),
    # 작가의 말은 다음 권에서 끝난다
    ("1권\n1장 첫(1)\n가\n==========\n후기\n2권\n1장 둘(1)\n나",
     ["## 1권", "### 1장 첫", "#### 첫 (1)", "## 작가의 말", "## 2권", "### 1장 둘", "#### 둘 (1)"]),
    ("1권\n1장 첫(1)\n가\n= 독자님들께 드리는 편지 =\n후기\n책 2권 (2화)\n1장 ― 둘\n나",
     ["## 1권", "### 1장 첫", "#### 첫 (1)", "## 작가의 말", "## 2권", "### 1장 둘"]),
    # 뒤에 회차가 이어지는 구분선은 작가의 말이 아니다
    ("1장 첫(1)\n가\n==========\n나\n2장 둘(1)\n다", ["## 본편", "### 1장 첫", "#### 첫 (1)", "### 2장 둘", "#### 둘 (1)"]),
    # 권 줄과 연재 표시 줄이 같은 권을 가리킬 때(merge_txt --mark-volumes)
    ("1권\n책 1권 (1화)\n1장 ― 첫\n가", ["## 1권", "### 1장 첫"]),
    # 40자가 넘는 도서명
    ("아주 긴 도서명 " * 5 + "2권 (31화)\n1장 ― 첫\n가", ["## 2권", "### 1장 첫"]),
    # 제목 줄 앞의 빈 줄
    ("\n\n# 책\n1장 첫(1)\n가", ["## 본편", "### 1장 첫", "#### 첫 (1)"]),
])
def test_convert_keeps_volumes_and_chapters_apart(text, expected):
    md, _ = txt2md.convert(text.splitlines(), "책", "호쌤")
    assert [line for line in md.splitlines() if line.startswith("#")] == ["# 책", *expected]


@pytest.mark.parametrize("line, episode", [
    ("[012] 첫 만남 1.", ("첫 만남", 1)), ("[012 첫 만남 1.", ("첫 만남", 1)), ("[012회] 끝 [완결]", ("끝", None)),
    ("[100골드를 획득했습니다.]", None), ("[100 골드를 획득했습니다.]", None), ("[2024년 3월 5일]", None), ("[30]", None),
])
def test_bracketed_body_lines_are_not_episodes(line, episode):
    m = txt2md.match_serial(line)
    assert (m and m[1:]) == episode


# 본문 줄이 EPUB 에서 그대로 보여야 한다. 번호나 기호로 시작하면 pandoc 이 목록·정의·구역으로 읽는다
BODY_LINES = ["(1) 첫째", "1. 첫째", "1.", "2)", "a. 가", "b) 나", "(c) 다", "II. 로마", "iv) 넷", "Mr. 김", ": 뜻", "::: 구역",
              ":::", "- 대화", "+ 더하기", "> 인용", "# 해시", "|세로|", "[100골드를 획득했습니다.]", "<b>태그</b>", "*별* _밑_",
              "~~~", "```", "\\", "50% & $3", "[^1]: 각주", "---"]


@needs_pandoc
@pytest.mark.parametrize("mark", ["* * *", "***", "# # #", "☆ ☆ ☆"])
def test_body_lines_and_scene_breaks_survive_pandoc(mark):
    import xml.etree.ElementTree as ET
    text = ["1장 첫(1)", *BODY_LINES, mark, "끝"]
    md, _ = txt2md.convert(text, "책", "")
    r = subprocess.run([PANDOC, f"--from={BAT_DEFAULTS['from']}", "--to=html", "--wrap=none"], input=md,
                       capture_output=True, encoding="utf-8")
    body = ET.fromstring(f"<body>{r.stdout}</body>".replace("&nbsp;", " "))
    assert ["".join(p.itertext()).strip() for p in body.iter("p")] == [*BODY_LINES, mark, "끝"]


def test_control_characters_are_removed():
    assert txt2md.clean_text("가\x00나\x1f다\ufffe\t라\x0c마\r\n") == "가나다\t라\n마\r\n"


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "cp949", "utf-16", "utf-16-le"])
def test_decode_reads_common_encodings(encoding):
    assert txt2md.decode(MANUSCRIPT.encode(encoding))[0] == MANUSCRIPT


def test_decode_refuses_a_damaged_file():
    """한 바이트가 깨진 UTF-8 을 UTF-16 으로 읽어 책 전체가 한자가 된 적이 있다."""
    data = "비가 그친 아침이었다.".encode()
    broken = data[:3] + b"\xff" + data[4:]
    assert txt2md.decode(broken) == txt2md.decode(broken + b"\n") == (None, None)


def test_book_title_comes_from_the_first_line_or_the_file_name():
    assert txt2md.book_title(["", "# 책 "], "이름") == "책"
    assert txt2md.book_title(["# 12", "본문"], "이름") == "이름"
    assert txt2md.book_title([], unicodedata.normalize("NFD", "가나")) == "가나"


def test_convert_omits_missing_author():
    md, _ = txt2md.convert(MANUSCRIPT.splitlines(), "책", "")
    assert "author" not in md


def test_convert_escapes_markdown_in_body():
    md, _ = txt2md.convert(["1장 시험(1)", "*별표*와 [괄호]와 #샵", "1. 숫자로 시작하는 문장"], "책", "")
    assert r"\*별표\*와 \[괄호\]와 \#샵" in md and r"1\. 숫자로 시작하는 문장" in md


def test_unexpected_tool_error_is_printed_and_ends(monkeypatch, capsys):
    from txt2epub import __main__ as entry
    monkeypatch.setattr(txt2md, "main", lambda: 1 / 0)
    assert entry.main(["txt2md", "원고.txt"]) == 1 and "ZeroDivisionError" in capsys.readouterr().err


def test_txt2md_command_analyze_and_convert(tmp_path):
    src = tmp_path / "원고.txt"
    src.write_text(MANUSCRIPT, encoding="cp949")  # 옛 인코딩 원고도 읽는다
    r = run("txt2md", src, "--analyze")
    assert r.returncode == 0, r.stderr
    assert "인코딩: cp949" in r.stdout and "장 회차: 3개" in r.stdout and "지원하는 제목 패턴입니다" in r.stdout

    r = run("txt2md", src, "--title", "시험 도서", "--author", "호쌤")
    assert r.returncode == 0, r.stderr
    assert "회차 3" in r.stdout
    assert (tmp_path / "원고.md").read_text(encoding="utf-8").count("\n#### ") == 3


def test_txt2md_command_never_overwrites_the_manuscript(tmp_path):
    src = tmp_path / "책.md"
    src.write_text("1장 첫(1)\n\n손본 원고\n", encoding="utf-8")
    for args in ([src], [src, src]):
        r = run("txt2md", *args)
        assert r.returncode == 1 and "입력 파일과 같습니다" in r.stderr
    assert "손본 원고" in src.read_text(encoding="utf-8")


@pytest.mark.parametrize("tool, out", [("txt2md", "책.md"), ("merge_txt", "책.txt")])
def test_tools_keep_an_existing_file_unless_told_to_overwrite(tmp_path, tool, out):
    folder, out = tmp_path / "책", tmp_path / out
    folder.mkdir()
    for n in (1, 2):
        (folder / f"{n}권.txt").write_text(f"{n}장 제목(1)\n본문\n", encoding="utf-8")
    args = (folder,) if tool == "merge_txt" else (folder / "1권.txt", out)
    out.write_text("손본 글", encoding="utf-8")
    r = run(tool, *args)
    assert r.returncode == 1 and "--overwrite" in r.stderr and out.read_text(encoding="utf-8") == "손본 글"
    r = run(tool, *args, "--overwrite")
    assert r.returncode == 0 and "본문" in out.read_text(encoding="utf-8-sig")


def test_tools_report_a_missing_output_folder(tmp_path):
    for n in (1, 2):
        (tmp_path / f"{n}권.txt").write_text("1장 첫(1)\n가\n", encoding="utf-8")
    for r in (run("txt2md", tmp_path / "1권.txt", tmp_path / "없음" / "책.md"),
              run("merge_txt", tmp_path, "-o", tmp_path / "없음" / "책.txt")):
        assert r.returncode == 1 and "저장하지 못했습니다" in r.stderr and "Traceback" not in r.stderr


def test_write_text_keeps_the_old_file_when_it_fails(tmp_path, monkeypatch):
    old = tmp_path / "책.md"
    old.write_text("옛 글", encoding="utf-8")
    monkeypatch.setattr(txt2md.os, "replace", lambda *a: (_ for _ in ()).throw(OSError("실패")))
    with pytest.raises(OSError):
        txt2md.write_text(old, "새 글")
    assert old.read_text(encoding="utf-8") == "옛 글" and list(tmp_path.iterdir()) == [old]


def test_txt2md_command_reports_unsupported_pattern(tmp_path):
    src = tmp_path / "원고.txt"
    src.write_text("제목 줄이 없는 글\n\n본문만 있습니다.\n", encoding="utf-8")
    assert run("txt2md", src, "--analyze").returncode == 2


# ------------------------------------------------------------ merge_txt


def test_merge_txt_orders_by_number_and_marks_volumes(tmp_path):
    folder = tmp_path / "시험"
    folder.mkdir()
    for n in (10, 2, 1):
        (folder / f"시험 {n}권.txt").write_text(f"{n}장 제목(1)\n\n{n}권 본문\n", encoding="cp949" if n == 2 else "utf-8")
    r = run("merge_txt", folder, "--mark-volumes", "--dry-run")
    assert r.returncode == 2 and "번호 빠짐: [3, 4, 5, 6, 7, 8, 9]" in r.stdout  # 빠진 번호를 알린다
    assert not (tmp_path / "시험.txt").exists()  # dry-run 은 만들지 않는다

    r = run("merge_txt", folder, "--mark-volumes", "-o", tmp_path / "병합.txt")
    merged = (tmp_path / "병합.txt").read_text(encoding="utf-8-sig")
    lines = [line for line in merged.splitlines() if line.strip()]
    assert lines == ["1권", "1장 제목(1)", "1권 본문", "2권", "2장 제목(1)", "2권 본문", "10권", "10장 제목(1)", "10권 본문"]


def test_merge_txt_reads_numbers_from_mac_and_odd_names(tmp_path):
    for n in (1, 2):
        (tmp_path / unicodedata.normalize("NFD", f"소설 {n}권 2024.txt")).write_text(f"본문{n}", encoding="utf-8")
    (tmp_path / "._소설 1권.txt").write_bytes(b"\0\5\x16\7Mac OS X")  # 맥이 USB 에 함께 만드는 파일
    r = run("merge_txt", tmp_path, "--mark-volumes", "-o", tmp_path / "합.txt")
    assert r.returncode == 0, r.stdout
    assert (tmp_path / "합.txt").read_text(encoding="utf-8-sig").split() == ["1권", "본문1", "2권", "본문2"]
    assert merge_txt.natural_key(Path("1²2.txt")) == ["", 1, "²", 2, ".txt"]


# ------------------------------------------------------------ check_epub


def make_epub(path, title="시험 도서", author="호쌤", nav_items=2, break_xml=False):
    """pandoc 없이 만든 아주 작은 EPUB 3."""
    opf = f"""<?xml version="1.0" encoding="UTF-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="id">
  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
    <dc:identifier id="id">urn:uuid:0</dc:identifier><dc:title>{title}</dc:title>
    <dc:creator>{author}</dc:creator><dc:language>ko-KR</dc:language>
  </metadata>
  <manifest>
    <item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>
    <item id="ch1" href="text/ch1.xhtml" media-type="application/xhtml+xml"/>
  </manifest>
  <spine><itemref idref="ch1"/></spine>
</package>"""
    items = "".join(f'<li><a href="text/ch1.xhtml#s{i}">{i}장</a></li>' for i in range(nav_items))
    nav = ('<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops"><body>'
           f'<nav epub:type="toc"><ol>{items}</ol></nav></body></html>')
    chapter = '<html xmlns="http://www.w3.org/1999/xhtml"><body><p>본문</p>' + ("" if break_xml else "</body></html>")
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("mimetype", "application/epub+zip", compress_type=zipfile.ZIP_STORED)
        z.writestr("META-INF/container.xml",
                   '<container xmlns="urn:oasis:names:tc:opendocument:xmlns:container" version="1.0"><rootfiles>'
                   '<rootfile full-path="EPUB/content.opf" media-type="application/oebps-package+xml"/>'
                   '</rootfiles></container>')
        z.writestr("EPUB/content.opf", opf)
        z.writestr("EPUB/nav.xhtml", nav)
        z.writestr("EPUB/text/ch1.xhtml", chapter)
    return path


def check_line(result):
    last = result.stdout.strip().splitlines()[-1]
    assert last.startswith("CHECK ")
    return json.loads(last[len("CHECK "):])


def test_check_epub_passes_a_sound_book(tmp_path):
    r = run("check_epub", make_epub(tmp_path / "책.epub"), "--title", "시험 도서", "--author", "호쌤", "--toc", "2")
    info = check_line(r)
    assert r.returncode == 0 and info["problems"] == [] and info["toc"] == 2 and info["title"] == "시험 도서"


def test_check_epub_reports_problems(tmp_path):
    r = run("check_epub", make_epub(tmp_path / "책.epub", break_xml=True), "--title", "다른 제목", "--toc", "5", "--cover")
    problems = " / ".join(check_line(r)["problems"])
    assert r.returncode == 1
    for expected in ("제목이 다름", "커버 이미지가 없음", "목차 항목 2개 (기대 5개)", "XML 오류"):
        assert expected in problems

    (tmp_path / "아님.epub").write_text("zip 이 아님")
    zipfile.ZipFile(tmp_path / "빈.epub", "w").close()
    with zipfile.ZipFile(tmp_path / "다른.epub", "w") as z:
        z.writestr("mimetype", "application/epub+zip")
    for name in ("아님", "빈", "다른"):
        r = run("check_epub", tmp_path / f"{name}.epub")
        assert r.returncode == 1 and check_line(r)["problems"]


@pytest.mark.parametrize("tool", ["txt2md", "merge_txt", "check_epub"])
def test_tool_scripts_still_run_on_their_own(tool):
    """`python txt2epub/<도구>.py` 로도 그대로 실행된다 (도움말이 나오면 인자 해석까지 간 것)."""
    script = Path(__file__).parent.parent / "txt2epub" / f"{tool}.py"
    r = subprocess.run([sys.executable, str(script), "--help"], capture_output=True, encoding="utf-8")
    assert r.returncode == 0 and "usage" in r.stdout
