# Hossam Text2Epub

소설 txt 원고의 권·장·회차 제목을 찾아 목차를 만들고, 표지와 글꼴을 담은 EPUB 전자책으로 바꾸는 프로그램입니다. macOS 와 Windows 에서 쓸 수 있습니다. 변환은 내 컴퓨터에서 하고, 원고를 어디에도 올리지 않습니다.

- 소개 페이지: <https://hossam.kr/apps/hossam-text2epub/>
- 사용법 매뉴얼: <https://hossam.kr/apps/hossam-text2epub/manual.html> (그림과 예제 파일로 따라 하기)
- 내려받기: [최신 릴리스](https://github.com/leekh4232/hossam-text2epub/releases/latest)

본인이 권리를 가졌거나 변환이 허용된 원고에만 사용해 주세요.

![Hossam Text2Epub 창](docs/assets/screen-main.png)

## AI로 쓰기

Claude Code 같은 AI 에이전트에 말로 부탁해 원고 정리, EPUB 변환, 완성한 책 점검까지 맡길 수 있습니다. 원고를 읽고 바꾸는 일은 Hossam Text2Epub 가 하므로, AI 가 소설 본문을 통째로 읽지 않아도 됩니다. 그만큼 AI 사용량이 줄어듭니다.

이렇게 부탁하면 됩니다.

- "이 txt 소설의 권·장 제목을 찾아서 목차와 표지가 있는 EPUB 으로 만들어 줘"
- "권마다 나뉜 txt 파일을 하나로 합쳐서 전자책 한 권으로 만들어 줘"
- "완성한 EPUB 에 목차와 표지가 제대로 들어갔는지 점검해 줘"

### 소통 방식

- AI 가 명령줄(글자로 프로그램을 실행하는 방식)로 Hossam Text2Epub 를 실행하고, 화면에 나온 짧은 결과와 결과 JSON 파일을 읽습니다.
- Claude Code 처럼 내 컴퓨터에서 명령을 실행할 수 있는 AI 에이전트면 됩니다. 명령을 실행하지 못하는 웹 채팅에서는 쓸 수 없습니다.
- MCP(AI 프로그램에 도구를 연결하는 규격)는 지원하지 않습니다. 따로 등록할 것 없이, 프로그램을 설치하고 AI 에게 이 README 주소를 알려 주면 됩니다.
- 변환할 때 프로그램 창이 잠깐 열렸다가 끝나면 닫힙니다. 원고 정리와 점검은 창 없이 합니다.
- 실행 파일 위치와 인자는 [명령줄](#명령줄)에 있습니다.

### AI 사용량 비교

> **실제로 측정한 값이 아니라 Claude Code가 추정한 값입니다. 작업과 모델, 대화 길이에 따라 달라집니다.**

| 작업 | AI에게 직접 시킬 때 | 이 앱을 쓰게 할 때 | 예상 감소율 |
| --- | --- | --- | --- |
| txt 소설에서 권·장 제목을 찾아 목차와 표지가 있는 EPUB 만들기 | 원고를 읽으며 제목 형식을 찾고, 스크립트를 쓰고, 오류를 읽으며 고침 | 정리·변환·점검 명령을 실행하고 짧은 결과만 확인 | 70~90% |
| 이미 제목이 정리된 md를 EPUB으로 변환하기 | pandoc 명령을 만들어 실행하고 결과 확인. pandoc이 있으면 짧게 끝남 | 변환 명령 한 번과 결과 JSON 확인 | 20~50% |
| 맞춤법이나 문장 다듬기 | 본문을 읽고 고침 | 앱에 없는 기능이라 똑같이 본문을 읽고 고침 | 거의 줄지 않음 |

- 감소율은 그 작업을 하며 AI 가 새로 읽고 쓰는 토큰(AI 가 글을 세는 단위)을 기준으로 합니다. 요금이나 구독 한도가 같은 비율로 줄어든다는 뜻은 아닙니다.
- 제목 줄이 [지원하는 형식](#원고-제목-형식)과 다르면 AI 가 원고를 살펴보고 고쳐야 하므로 덜 줄어듭니다.

## 내려받기

맥은 Homebrew, 윈도우는 Scoop으로 설치하는 방법을 권장함. 명령은 [설치와 첫 실행](#설치와-첫-실행)에 있음

### macOS

- [Hossam-Text2Epub-macos-arm64.zip](https://github.com/leekh4232/hossam-text2epub/releases/latest/download/Hossam-Text2Epub-macos-arm64.zip)
- Apple Silicon(M1 이후) Mac 전용입니다. 인텔 Mac 에서는 실행되지 않습니다.
- macOS 14.4 이상에서 실행됩니다.

### Windows

- [Hossam-Text2Epub-windows-x64.exe](https://github.com/leekh4232/hossam-text2epub/releases/latest/download/Hossam-Text2Epub-windows-x64.exe)
- Windows 10·11 64비트용입니다. 설치 과정 없이 바로 실행하는 파일 하나입니다.

### pandoc

- 변환에는 [pandoc](https://pandoc.org/) 이 필요합니다. 프로그램에 함께 넣지 않았습니다.
- 컴퓨터에 pandoc 이 없으면 프로그램이 알려 줍니다. 「자동 설치」를 누르면 [pandoc 공식 릴리스](https://github.com/jgm/pandoc/releases)에서 실행 파일을 받아 `~/.config/txt2epub/bin` 에 둡니다. 관리자 권한은 필요 없습니다.
- 직접 설치한 pandoc 이 있으면 그것을 씁니다. 여러 개가 있으면 가장 새 버전을 고르고, 「도구」 메뉴의 「pandoc 직접 지정…」으로 바꿀 수 있습니다.

## 설치와 첫 실행

Hossam Text2Epub 는 유료 개발자 인증서로 서명하지 않았습니다. 그래서 처음 열 때 운영체제가 경고를 띄웁니다. 아래 방법으로 한 번만 넘기면 됩니다.

### Homebrew로 설치

맥에서 권장하는 방법임. [Homebrew](https://brew.sh/)가 없으면 터미널에서 아래 명령으로 먼저 설치하고, 끝에 나오는 「Next steps」의 명령까지 실행함

```sh
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
```

이어서 앱을 설치함. 서명이 없는 앱이라 처음 열기 전에 둘째 명령을 한 번 실행함. 이 명령은 macOS의 확인 절차를 건너뛰므로 이 방법으로 받은 앱에만 써야 함

```sh
brew install --cask leekh4232/tap/hossam-text2epub
xattr -dr com.apple.quarantine "/Applications/Hossam Text2Epub.app"
```

직접 받은 앱이 「응용 프로그램」 폴더에 있으면 설치가 멈춤. 앱을 끝내고 휴지통으로 옮긴 뒤 다시 설치함. 설정은 남음

### Scoop으로 설치

윈도우에서 권장하는 방법임. [Scoop](https://scoop.sh/)이 없으면 PowerShell을 관리자 권한이 아닌 보통 창으로 열어 먼저 설치함. 첫 줄은 내 계정에서 설치 스크립트를 실행할 수 있게 하는 설정이며, 물으면 `Y`를 입력함

```powershell
Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser
Invoke-RestMethod -Uri https://get.scoop.sh | Invoke-Expression
```

이어서 앱 목록을 추가하고 앱을 설치함. 목록을 받을 때 Git이 필요하며, 이미 있으면 첫 줄은 건너뜀. 설치한 앱은 시작 메뉴의 「Scoop Apps」에서 엶

```powershell
scoop install git
scoop bucket add hossam https://github.com/leekh4232/scoop-bucket
scoop install hossam/hossam-text2epub
```

직접 받은 앱을 쓰고 있었다면 앱을 끝내고 Scoop으로 설치한 뒤 이전 파일을 지움. 설정은 그대로 이어짐

### 업데이트와 삭제

- 맥 업데이트: 앱 안의 자동 업데이트
- 맥 삭제: `brew uninstall --cask hossam-text2epub`
- 윈도우 업데이트: 앱을 완전히 끝낸 뒤 `scoop update`, `scoop update hossam-text2epub` 실행. 앱 안의 자동 업데이트도 가능. 앱 안에서 업데이트하면 `scoop list`에는 다음 `scoop update` 때까지 이전 버전으로 표시
- 윈도우 삭제: `scoop uninstall hossam-text2epub`

지우기 전에 앱을 끝냄. 설정은 지워지지 않음

### macOS에서 직접 받은 파일

1. 받은 `Hossam-Text2Epub-macos-arm64.zip` 을 더블클릭해 풉니다.
2. `Hossam Text2Epub.app` 을 「응용 프로그램」 폴더로 옮깁니다. 이 폴더에 두어야 자동 업데이트가 됩니다.
3. 앱을 엽니다. 열 수 없다는 경고가 뜨면 「완료」를 눌러 닫습니다.
4. 「시스템 설정 → 개인정보 보호 및 보안」을 열고 아래쪽의 「그래도 열기」를 누릅니다. 다음부터는 그냥 열립니다.

터미널이 편하면 3·4번 대신 아래 명령을 한 번 실행해도 됩니다.

```sh
xattr -dr com.apple.quarantine "/Applications/Hossam Text2Epub.app"
```

### Windows에서 직접 받은 파일

1. 받은 `Hossam-Text2Epub-windows-x64.exe` 를 원하는 폴더에 두고 이름을 `Hossam Text2Epub.exe` 로 바꿉니다. 바꾸지 않아도 첫 자동 업데이트 때 이 이름으로 바뀝니다.
2. 파일을 실행합니다. 「Windows의 PC 보호」 창이 뜨면 「추가 정보」를 누릅니다.
3. 「실행」을 누릅니다. 다음부터는 그냥 열립니다.

## 사용 방법

설치부터 화면을 하나씩 보며 따라 하려면 [사용법 매뉴얼](https://hossam.kr/apps/hossam-text2epub/manual.html)을 보세요. 실습용 예제 파일도 함께 있습니다. 0.2.1부터는 창 오른쪽 위의 「도움말」을 눌러도 열립니다.

### 화면에서 변환

1. 「파일」 탭에서 원고(md 또는 txt)를 고릅니다. 창으로 끌어다 놓아도 됩니다.
2. 표지 그림을 고릅니다. 원고와 같은 폴더에 `cover.png`·`cover.jpg` 가 있으면 자동으로 잡습니다. 다른 원고로 바꿨는데 그 폴더에 없으면 앞 책의 표지를 비웁니다.
3. 「메타데이터」 탭에서 제목·작가 등을 확인합니다. md 앞머리(YAML)에 적어 둔 값은 자동으로 채웁니다.
4. 「변환 시작」을 누릅니다. 원고 옆에 EPUB 이 만들어집니다. txt 를 고르면 `원고이름.epub`, 앞머리에 제목이 있는 md 를 고르면 `도서명ㅣ작가명.epub` 입니다. 「파일」 탭의 「저장할 EPUB」에서 바꿀 수 있습니다.

txt 를 고르면 변환할 때 제목 구조를 붙인 md 파일을 같은 폴더에 먼저 만듭니다. 목차를 고치고 싶으면 그 md 파일을 고쳐서 다시 변환하면 됩니다.

### 원고 제목 형식

txt 원고에서 아래와 같은 제목 줄을 찾아 권·장·회차 제목으로 바꿉니다.

| 형식 | 제목 줄의 예 |
| --- | --- |
| A | `1권`, `1장 첫 만남(1)`, `프롤로그(1)`, `에필로그 : 소제목 (1)` |
| B | `12. 첫 만남 (1)` |
| C | `도서명 1권 (1화)`, `1장 ― 첫 만남 (1)`, `서장 ― 제목` |
| D | `12화. 첫 만남 (1)`, `12화 – 첫 만남(1)` |
| E | `[012] 첫 만남 1.` |

만든 md 는 `# 도서명` → `## 권` → `### 장` → `#### 회차` 구조이고, 전자책 목차에는 권과 장이 들어갑니다. 첫 제목 줄 앞에 소개나 머리글이 있으면 `## 작품 소개` 에 넣습니다. 권 줄이 없거나 첫 권 줄보다 앞에 나오는 장은 소개가 있든 없든 `## 본편` 아래에 둡니다. 첫 권 줄 바로 앞의 프롤로그와 서장은 권과 같은 `##` 로 둡니다. 어떤 형식으로 읽히는지는 `txt2md --analyze` 로 변환 전에 확인할 수 있습니다.

### 글꼴과 스타일

- 기본 스타일은 본문 Noto Serif KR, 제목 Pretendard, 영문 Crimson 입니다. 세 글꼴을 EPUB 안에 담습니다.
- 「스타일·글꼴」 탭에서 스타일시트(CSS)를 다른 파일로 바꾸거나 담을 글꼴을 더하고 뺄 수 있습니다.
- 다른 글꼴을 책에 담을 때는 그 글꼴의 라이선스가 전자책에 담는 것을 허용하는지 확인해 주세요.

## 명령줄

스크립트나 AI 에이전트는 아래 명령으로 프로그램을 실행합니다. 실행 파일의 위치는 아래와 같습니다.

- macOS: `/Applications/Hossam Text2Epub.app/Contents/MacOS/Hossam Text2Epub`
- Windows: 내려받아 둔 `Hossam Text2Epub.exe`
- 소스: `python -m txt2epub`

### 변환기

```sh
txt2epub --input 책.md --cover cover.png --auto --close-on-done --result-json 결과.json
```

| 인자 | 하는 일 |
| --- | --- |
| `--input 파일` | 원고(md 또는 txt) |
| `--output 파일` | 저장할 EPUB. 폴더 없이 이름만 주면 원고 폴더에 저장합니다. 주지 않으면 원고 옆에 저장합니다. 이름은 txt 이면 `원고이름.epub`, 앞머리에 제목이 있는 md 이면 `도서명ㅣ작가명.epub`(작가가 없으면 `도서명.epub`)입니다 |
| `--cover 파일` | 표지 그림. 빈 문자열(`""`)을 주면 표지 없이 만듭니다 |
| `--meta KEY=VALUE` | 메타데이터. 여러 번 쓸 수 있습니다. KEY 는 `title` `author` `publisher` `date` `lang` `description` `rights` `identifier` |
| `--auto` | 창이 뜨면 기본값으로 바로 변환을 시작합니다 |
| `--close-on-done` | 변환에 성공하면 창을 닫습니다. 실패하면 이유를 볼 수 있게 창을 그대로 둡니다. 종료 코드는 마지막 변환이 성공했으면 0, 아니면 1 입니다 |
| `--result-json 파일` | 결과를 JSON 으로 저장합니다. 폴더가 없으면 만듭니다 |
| `--check` | pandoc 과 내장 리소스만 확인하고 끝냅니다. 정상이면 종료 코드 0 입니다 |
| `--selftest [결과파일]` | 화면 없이 창 만들기와 변환을 점검합니다 |

결과 JSON 은 아래와 같습니다. 성공하지 못하면 `status` 가 아래 표의 값이고 `message` 에 이유가 들어갑니다.

```json
{
  "status": "done",
  "output": "/책/비 그친 아침ㅣ호쌤.epub",
  "size_mb": 7.9,
  "toc_items": 4,
  "fonts": 4,
  "warnings": 0
}
```

| `status` | 뜻 |
| --- | --- |
| `done` | 변환 성공 |
| `fail` | 변환 실패 |
| `cancelled` | 변환하는 동안 사용자가 취소하거나 창을 닫음 |
| `aborted` | 변환 전 확인 창에서 사용자가 그만둠 |
| `closed` | 변환하지 않고 창을 닫음 |
| `busy` | 변환기 창이 이미 열려 있음 |

변환기 창은 한 번에 하나만 열립니다. 이미 열려 있을 때 다시 실행하면 변환하지 않고 열려 있던 창을 앞으로 띄운 뒤 종료 코드 1 로 끝납니다. 이때 결과 JSON 은 `{"status": "busy"}` 입니다.

`--input` 같은 변환 인자를 주어 실행하면 시작할 때의 업데이트 알림이 끼어들지 않습니다.

Windows 실행 파일은 창 프로그램이라 콘솔에 바로 출력하지 않습니다. 출력은 파일이나 파이프로 받습니다.

```bat
"Hossam Text2Epub.exe" --check > check.txt
```

### 원고 도구

첫 인자로 도구 이름을 주면 창을 띄우지 않고 그 도구를 실행합니다. 파이썬이 없는 컴퓨터에서도 실행 파일 하나로 쓸 수 있습니다.

```sh
# txt 원고를 목차 제목이 붙은 md 로 바꿉니다
txt2epub txt2md 원고.txt [출력.md] --title "도서명" --author "작가"
txt2epub txt2md 원고.txt --analyze

# 권마다 나뉜 txt 를 하나로 합칩니다 (UTF-8, CP949, UTF-16 을 알아서 읽습니다)
txt2epub merge_txt 폴더 -o 병합.txt --mark-volumes

# 완성한 EPUB 의 구조·메타데이터·목차·표지·글꼴을 점검합니다
txt2epub check_epub 책.epub --title "도서명" --author "작가" --toc 4 --cover
```

`txt2md` 와 `merge_txt` 는 출력 파일이 이미 있으면 덮어쓰지 않고 종료 코드 1 로 멈춥니다. 다시 만들 때는 `--overwrite` 를 더합니다. 원고 파일과 같은 이름으로는 `--overwrite` 를 주어도 저장하지 않습니다.

소스에서는 `python txt2epub/txt2md.py …` 처럼 파일을 직접 실행해도 됩니다.

### 소스로 실행

파이썬 3.11 이상이 필요합니다.

```sh
git clone https://github.com/leekh4232/hossam-text2epub.git
cd hossam-text2epub
python -m venv .venv
. .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
python -m txt2epub
```

## 자동 업데이트

- 프로그램을 시작할 때 이 저장소의 최신 릴리스를 확인합니다. 새 버전이 있으면 릴리스 노트와 함께 알림 창이 뜹니다.
- 「지금 업데이트」를 누르면 새 파일을 받아 크기와 해시(SHA-256)를 확인한 뒤, 프로그램을 닫고 바꿔서 다시 엽니다.
- 「나중에」를 누르면 다음에 다시 알리고, 「이 버전 건너뛰기」를 누르면 그 버전은 다시 알리지 않습니다.
- 「도구」 메뉴의 「업데이트 확인」으로 직접 확인할 수 있습니다. 같은 메뉴에서 「시작할 때 업데이트 확인」을 끌 수 있습니다.
- 인터넷이 안 되거나 확인에 실패해도 변환은 그대로 됩니다.
- 바꾸는 데 실패하면 원래 프로그램으로 되돌리고, 다음에 열 때 이유를 알려 줍니다.
- Windows 에서 0.2.6 까지의 업데이트가 프로그램 폴더에 남긴 옛 실행 파일(`….exe.old`)은 새 버전을 켜면 몇 초 뒤 저절로 지워집니다. 업데이트가 실패해 이유를 알릴 때는 지우지 않습니다.
- Windows 에서 0.2.7 까지의 업데이트를 거친 실행 파일은 같은 컴퓨터의 다른 계정이 실행하지 못했습니다. 업데이트한 계정으로 0.2.8 이상을 한 번 켜면 놓인 폴더의 권한을 물려받아 바로잡힙니다. 따로 정한 권한은 바꾸지 않습니다.
- macOS 에서는 앱이 「응용 프로그램」 폴더처럼 쓸 수 있는 위치에 있어야 바꿀 수 있습니다. 「다운로드」 폴더에서 바로 연 앱은 자동으로 바꾸지 못하고, 알림 창이 릴리스 페이지로 안내합니다.
- 소스로 실행할 때는 알림만 띄우고 자동으로 바꾸지 않습니다.

## 불편한 점 보내기

창 오른쪽 위의 「불편한 점 보내기」에서 제목과 내용을 적어 전송하면 이 저장소의 공개 이슈로 등록합니다.

제목과 내용, 보낸 GitHub 계정은 누구나 볼 수 있으니 비밀번호나 개인 정보는 적지 마세요. 원고와 기록은 붙이지 않습니다.

- 적은 글과 함께 보내는 정보: 앱 이름과 버전, 운영체제 이름과 버전뿐
- 로그인: 처음 보낼 때 브라우저에서 하는 GitHub 로그인
- 로그인 정보의 보관: macOS 키체인이나 Windows 자격 증명 관리자에만 저장, 쓸 수 없으면 앱이 켜져 있는 동안만 기억
- 보내지 못한 글: `~/.config/txt2epub/feedback-draft.json` 에 남겨 다음에 이어 쓰기, 등록하면 삭제

## 개발

### 테스트

```sh
python -m pytest
```

- 테스트는 사용자의 설정과 네트워크를 건드리지 않습니다. 설정은 환경 변수 `TXT2EPUB_SETTINGS` 에 적은 ini 파일에 저장합니다. 빌드한 앱을 따로 띄워 볼 때도 이 변수를 주면 평소 쓰는 설정과 섞이지 않습니다.
- pandoc 이 설치되어 있으면 실제 변환까지 확인하고, 없으면 그 테스트만 건너뜁니다.

### 빌드와 배포

```sh
pyinstaller --noconfirm txt2epub.spec
python tools/check_build.py
```

- macOS 에서는 `dist/Hossam Text2Epub.app`, Windows 에서는 `dist/Hossam Text2Epub.exe` 가 만들어집니다. 각 OS 의 실행 파일은 그 OS 에서만 만들 수 있습니다.
- Windows 에서는 빌드할 때 PyInstaller 부트로더도 소스에서 다시 만들므로 Visual Studio C++ 빌드 도구가 필요합니다. 백신이 임시 파일을 붙잡고 있을 때 「Failed to remove temporary directory」 경고 창이 떠서 프로그램이 끝나지 않는 문제를 막습니다(`tools/quiet_bootloader.py`).
- `tools/check_build.py` 는 빌드한 프로그램을 실제로 실행해 자체 점검, 명령줄 변환, 원고 도구를 확인합니다.
- 경로에 대괄호(`[`, `]`)가 들어 있는 폴더에서 빌드하면 실행할 때 `No module named '_pyi_rth_utils'` 오류가 납니다. 대괄호가 없는 경로로 복사해 빌드하세요.
- `v` 로 시작하는 태그를 push 하면 GitHub Actions 의 `build` 워크플로가 두 OS 에서 테스트·빌드·점검을 한 뒤 결과를 릴리스에 첨부합니다. Actions 화면에서 수동으로 실행하면 빌드만 확인합니다.
- 릴리스를 낼 때마다 자동 업데이트가 받는 두 파일의 `.sha256` 을 손으로 만들어 붙입니다. 워크플로는 아직 이 파일을 만들지 않습니다. 앱은 받은 파일을 이 해시로 확인하고, 없으면 `api.github.com` 이 알려 주는 해시를 씁니다. 그때 조회 한도(인터넷 주소마다 시간당 60번)에 막히면 스스로 바꾸지 못하고 릴리스 페이지로 안내합니다.

```sh
gh release download vX.Y.Z -p 'Hossam-Text2Epub-*'
for f in Hossam-Text2Epub-macos-arm64.zip Hossam-Text2Epub-windows-x64.exe; do shasum -a 256 "$f" > "$f.sha256"; done
gh release upload vX.Y.Z Hossam-Text2Epub-*.sha256
```

- 자동 업데이트는 릴리스의 태그(`vX.Y.Z`)를 `txt2epub/__init__.py` 의 `__version__` 과 비교하고, 첨부 파일을 `Hossam-Text2Epub-macos-arm64.zip`, `Hossam-Text2Epub-windows-x64.exe` 라는 이름으로 찾습니다. 받은 앱은 원래 있던 폴더에 `Hossam Text2Epub.app` · `Hossam Text2Epub.exe` 라는 이름으로 놓습니다. v0.1.3 까지의 판은 옛 이름 `txt2epub-macos-arm64.zip`, `txt2epub-windows-x64.exe` 만 찾으므로 워크플로가 같은 판을 옛 이름(맥은 `txt2epub.app` 으로 따로 빌드)으로도 첨부합니다. 릴리스를 낼 때는 `__version__` 과 `pyproject.toml` 의 버전을 태그와 같게 올리고, 첨부 파일 이름은 바꾸지 않습니다. 태그와 버전이 다르면 워크플로가 실패합니다.

```sh
git tag v0.1.0
git push origin v0.1.0
```

## 출처와 라이선스

### 글꼴

EPUB 에 담는 글꼴 세 가지를 프로그램에 넣었습니다. 모두 SIL Open Font License 1.1 을 따르며, 라이선스 전문은 `txt2epub/resources` 에 있습니다.

| 글꼴 | 쓰는 곳 | 출처 | 라이선스 전문 |
| --- | --- | --- | --- |
| Noto Serif KR Light | 본문 | [notofonts/noto-cjk](https://github.com/notofonts/noto-cjk) | `NotoSerifKR-LICENSE.txt` |
| Pretendard Medium · Bold | 제목 | [orioncactus/pretendard](https://github.com/orioncactus/pretendard) | `Pretendard-LICENSE.txt` |
| Crimson Roman | 영문 | [skosch/Crimson](https://github.com/skosch/Crimson) | `Crimson-LICENSE.txt` |

### 스타일시트

기본 스타일시트 `txt2epub/resources/style.css` 는 pandoc 의 기본 EPUB 스타일시트(`epub.css`)를 바탕으로 고친 것입니다. 이 파일은 GPL-2.0-or-later 를 따르며 전문은 `txt2epub/resources/style-LICENSE.txt` 에 있습니다.

### pandoc

EPUB 변환은 [pandoc](https://pandoc.org/)(GPL-2.0-or-later)이 합니다. Hossam Text2Epub 는 pandoc 을 함께 배포하지 않고, 컴퓨터에 설치된 pandoc 을 별도 프로그램으로 실행합니다. 「자동 설치」는 pandoc 공식 릴리스의 파일을 그대로 받습니다.

### Qt for Python

화면은 [Qt for Python(PySide6)](https://doc.qt.io/qtforpython-6/)으로 만들었습니다. PySide6 와 Qt 는 LGPL-3.0 을 따르며, 배포 파일에 그 라이브러리가 함께 들어 있습니다.

### 라이선스

Hossam Text2Epub 의 소스는 MIT 라이선스를 따릅니다. 자세한 내용은 [LICENSE](LICENSE)에 있습니다. 위에 적은 글꼴과 스타일시트는 각자의 라이선스를 따릅니다.
