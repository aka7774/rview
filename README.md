# RView

フォルダの画像を次々に見て、評価とお気に入り分けをするビューアです。Markdown の原稿と PDF も、黒地に大きな文字で読めます。

| したいこと | Windows での開き方 | 説明 |
| --- | --- | --- |
| 画像を見る・評価する | フォルダを右クリック →「RView で開く」 | [キー操作](#keyboard-shortcuts)・[評価で選ぶ](#rating-screen-評価で選ぶ) |
| 原稿（Markdown）を読む | フォルダを右クリック →「RView で Markdown を読む」 | [Markdown 読書](#markdown-読書) |
| PDF を読む | PDF を右クリック →「RView で PDF を読む」 | [PDF 読書](#pdf-読書) |

Windows 11 で項目が見当たらないときは「その他のオプションを確認」の中にあります。まだ入れていない PC では、先に [Windows EXE Build](#windows-exe-build) を行います。

画像を見るときによく使うキー：← → で前後、↑ で「良い」、↓ で「悪い」、Insert でお気に入りへ移動、F11 で全画面、Esc で一覧に戻る。お気に入りは画像を写さずに移します。Delete は、確認に「OK」と答えると画像そのものを消します。ごみ箱には入らず、元に戻せません。

RView has two launch modes:

- **Local desktop mode**: a PyWebView window backed by Python.
- **Browser mode**: a local Flask server that serves the same web UI.

It supports thumbnail browsing, fullscreen viewing, zoom and pan, auto-rotation for portrait/landscape mismatches, moving images to favorite folders, deleting images, opening adjacent folders, rating images and showing one rating at a time, and keyboard shortcuts.

Image lists contain metadata only. The viewer retains decoded images up to 100
positions on either side, prioritizing immediate neighbours and the next 30.
A ready image replaces the displayed node immediately; on a cache miss the old
image stays visible until decoding completes. The cache reserves encoded copies
and decoded pixels against 1/8 of the browser-reported device memory (fallback
256 MiB, maximum 1 GiB). Half is reserved for display/decode transitions. The
nearest images fit first and distant entries are evicted. An individual image
that exceeds the allowance uses a 320-pixel preview instead of its original.
A single prefetch worker discards responses that are no longer wanted after
a jump or folder change. An evicted display keeps its pixels until replacement
is ready, then releases its source. Failed images do not reserve cache space,
so neighbouring images can still load and navigation can continue.
This is a conservative image allocation budget, not a limit on the entire OS
process. Thumbnail previews are loaded only near the visible thumbnail area. Folder changes discard unfinished responses from
the previous folder. The window title includes the current folder name.

Favorite slot 1 uses a sibling directory whose name is the selected image directory
plus `f`; slot 2 uses the same rule with `g`. For example, images in `sample`
are moved to `samplef` and `sampleg`. If an identical same-name file already
exists there, it is kept and the source is removed. Different content with the
same name receives a numbered suffix (`_1`, `_2`, ...).

## Requirements

- Python 3.12 or newer
- `uv`
- Windows is recommended for the desktop build. Browser mode also works on Linux and WSL.

## Setup

Install runtime dependencies from the repository root:

```bash
uv sync --locked --python 3.12
```

For Windows executable builds, install the build extra:

```bash
uv sync --locked --python 3.12 --extra build
```

## 作り直す

Install Git, `uv` and Python 3.12 (the version used for the rebuild check).
On Debian/Ubuntu, Chromium also needs system libraries such as `libnspr4` and
`libnss3`. `scripts/rebuild_check.sh` supplies those two from distribution
packages in its temporary directory if they are absent. Other missing browser
libraries must be installed for the host OS. No GPU is needed.

From a checkout, run the whole fresh-origin-clone check with a temporary parent
directory. The script creates and removes its own subdirectory; it does not
delete the parent. Allow about 600 MiB for Chromium and dependencies during
the check. It uses synthetic images only and never opens a browser window.

```bash
mkdir -p ~/akari-data/tmp/20261020-rview-rebuild
./scripts/rebuild_check.sh ~/akari-data/tmp/20261020-rview-rebuild
rmdir ~/akari-data/tmp/20261020-rview-rebuild
```

To rebuild manually from origin on Linux/WSL:

```bash
git clone <repository-url> rview
cd rview
uv sync --locked --python 3.12 --group test
uv pip check --python .venv/bin/python
.venv/bin/python cli.py --help
.venv/bin/python remote/server.py --help
```

`uv.lock` fixes all Python dependency versions, including the `test` group.
Install the matching headless browser and run the tests with a disposable
scratch directory outside any real image collection:

```bash
export RVIEW_SCRATCH='<temporary-directory>'
mkdir -p "$RVIEW_SCRATCH"
export TMPDIR="$RVIEW_SCRATCH"
export PLAYWRIGHT_BROWSERS_PATH="$RVIEW_SCRATCH/browsers"
.venv/bin/python -m playwright install chromium --only-shell
.venv/bin/python -m pytest -q -p no:cacheprovider test --basetemp "$RVIEW_SCRATCH/pytest"
```

Set `PLAYWRIGHT_BROWSERS_PATH` before browser installation and testing. If
Chromium reports missing libraries, install the prerequisites for your OS before
rerunning. A skipped browser test is not a complete rebuild check.

Restore the image collection from its external data storage or backup. Keep
directory names and the sibling `f`/`g` favorite folders together, along with
each directory's `rview-ratings.jsonl`. Those names and files carry the existing
favorite and rating state. Keep collection data outside the source repository.
Optional duplicate-maintenance TSVs also belong in external data storage;
pass their restored location to `scripts/dedupe_favorites.py --ledger`, or
restore a local symlink if an existing invocation uses `maintenance/`.
No account, model, database or external generation service is required.

Start with an empty folder or disposable sample images, then open the displayed
loopback URL and check thumbnails, navigation and ratings:

```bash
.venv/bin/python remote/server.py <image-directory> --host 127.0.0.1 --port 5000 --no-browser
```

Use a different free port if 5000 is occupied. Stop this process with Ctrl+C
when done. Favorite and deletion checks should use disposable copies because
they change files. Use your restored collection only after the smoke check.

For native desktop mode, Windows is the recommended target: install the same
project into a Windows Python environment, then run `local/rview.py` with the
image directory. Linux desktop mode additionally needs a working display and
a pywebview GTK or Qt backend with its Python bindings; the base project install
alone does not supply those bindings. The local script treats its first argument
as a directory and does not implement `--help`.
For Windows packaging, install `.[build]` in the Windows environment and follow
the Windows EXE Build section and [WSL development notes](WSL_DEVELOPMENT.md).
Executable outputs are disposable builds, not collection backups.

### 1台の PC に寄せるとき

- Repo 外の必須データ: 画像コレクションと隣接する `f`/`g` フォルダ、各フォルダの `rview-ratings.jsonl`。実際の保存先は利用者が選ぶ。既存のコレクションが `C:\data\akari` にあればそこから移す。`~/akari-data` に固有の必須データはない。
- 任意のデータ: 重複整理の TSV と、それを指す `maintenance/` のリンク。使っている場合だけ移す。
- 秘密: API キーやトークンは不要。ほかの repo、モデル、外部サービスへの依存もない。
- 常駐・cron: この repo の必須のものはない。閲覧時に `remote/server.py` を起動するか、Windows EXE を開く。
- Linux/WSL で確認した範囲: 新規 clone、固定依存の導入、合成画像の試験。Windows の EXE 作成、デスクトップ画面、クリップボードとダイアログは Linux の試験では確認できない。Windows での確認には Windows Python 3.12、PowerShell、PyInstaller、画面環境が要る。
- 2026-10-20 の実測: 新規 clone から試験終了まで約 2 分 4 秒、一時領域は試験中に約 500 MiB。36 件成功、Windows 専用の 3 件は Linux のためスキップ。

Windows 上で `python -m unittest discover -s test -p test_windows_packaging.py -v` を実行する。

- スキップ: `test_dry_runs_leave_registry_and_installation_unchanged` — Windows のレジストリと PowerShell が必要。
- スキップ: `test_shell_arguments_round_trip` — Windows の PowerShell が必要。
- スキップ: `test_failed_build_preserves_existing_executable` — Windows Python と PyInstaller が必要。

## Markdown 読書

Windows では、原稿のフォルダを右クリックして「RView で Markdown を読む」を選びます。
Windows 11 で見当たらないときは「その他のオプションを確認」の中です。
従来の「RView で開く」は画像専用です。

同じフォルダをコマンドから開く場合も、読書には `--markdown` を付けます。

```bash
.venv/bin/python local/rview.py --markdown "path/to/book"
.venv/bin/python remote/server.py --markdown "path/to/book" --port 5000
```

- フォルダ直下の UTF-8（BOM 可）の .md を、第2章、第10章の順に並べます。別のフォルダを読むときや章を追加したときは開き直します。リンク先のファイルは一覧から除きます。
- ← と →（または `[` と `]`）で前後の章、↑ と ↓ や Page Up / Page Down で本文を移動します。「目次」（T）には全章と今の章の見出しが出ます。今の章名を押すと冒頭に戻ります。
- 「文字・色」で文字の大きさ（18〜64px）、行間、行の長さ、白地と黒地、明るさ、色味を変えられます。既定は黒地、30px、行高1.9倍、全角約32字です。本文で + と - を押しても拡大・縮小できます。「全画面」（F11）で切り替えます。
- 章と段落内の位置、表示設定をフォルダごとに自動保存します。原稿への書き込みはありません。編集で段落が変わると復帰位置がずれることがあります。
- Windows では `%LOCALAPPDATA%\RView\reader.sqlite`、ブラウザでは同じブラウザ・ホスト・ポートのローカルストレージを使います。両者の記録は別です。保存するのは識別用のハッシュ、位置、表示設定です。
- 読書用のサーバーはこの機械からだけ使えます。本文は一章ずつ開き、見出し、強調、箇条書き、引用などを表示し、改行を保ちます。HTML は文字のまま、リンクと画像は文言だけを表示して外部への通信を避けます。読み終えたらサーバーは Ctrl+C で終了します。

The reader bundles the browser UMD build from `markdown-it@15.1.0`
(`package/dist/browser/markdown-it.umd.min.js`, saved as `web/vendor/markdown-it.min.js`)
and its MIT license. To refresh the bundle, run `npm pack markdown-it@15.1.0`
in a scratch directory and extract that file and `package/LICENSE` to the two
matching files under `web/vendor/`. No npm installation is required to run RView.

## PDF 読書

Windows では PDF ファイルを右クリックして「RView で PDF を読む」を選びます。既定の PDF アプリは変わりません。
ブラウザで読むときも、PDF は一つずつ指定します。

```bash
.venv/bin/python local/rview.py --pdf "path/to/book.pdf"
.venv/bin/python remote/server.py --pdf "path/to/book.pdf"
```

- 初期表示は黒地に明るい文字です。埋め込まれた写真や挿絵は反転しません。「拡大・色」でページ幅（50〜300%）、文字の明るさと色味を変更できます。背景を「原色で表示」にすると元の配色です。
- ← → で前後のページ、目次で各ページと PDF 内のしおりに移れます。現在位置は ▶ と明暗で示します。最終ページ位置と表示設定はファイルごとに記録します。全画面は F11 です。
- PDFium がページを一枚ずつ描きます。文字の再配置はしません。スキャンで文字が画像に含まれている場合は文字も元の色です。線画や図形の色は変わる場合があります。パスワード付き PDF の入力画面はありません。

## Local Desktop Mode

```bash
./.venv/bin/python local/rview.py path/to/images
```

If no folder is provided, RView opens the current working directory.

Windows-only behavior:

- `Ctrl+C` copies the current image to the Windows clipboard.
- Folder drag and drop depends on the desktop webview backend.

## Browser Mode

```bash
./.venv/bin/python remote/server.py path/to/images --port 5000
```

By default, the server binds to `127.0.0.1`. To expose it to another machine on a trusted network, pass an explicit host:

```bash
./.venv/bin/python remote/server.py path/to/images --host 0.0.0.0 --port 5000 --no-browser
```

Browser mode has no authentication. Do not bind it to a public interface unless you add access control or place it behind a trusted gateway. File operations are intended for local use only.

## CLI Helpers

The CLI exercises backend file operations without the UI:

```bash
./.venv/bin/python cli.py count --dir path/to/images
./.venv/bin/python cli.py list --dir path/to/images
./.venv/bin/python cli.py favorite --image path/to/images/sample.png --slot 1
./.venv/bin/python cli.py step-dir --dir path/to/images --direction next
./.venv/bin/python cli.py copy-clipboard --image path/to/images/sample.png
```

`favorite` moves the image into the sibling folder suffixed with `f` (slot 1) or `g` (slot 2).
An identical same-name file is kept and the source is removed; different content is moved with a numbered suffix (`_1`, `_2`, ...). The viewer removes the moved image from its list and advances.

`copy-clipboard` only works on Windows.

### Cleaning up legacy favorite copies

For collections created before favorites became moves, compare date folders
with their sibling `f` and `g` folders:

```bash
python scripts/dedupe_favorites.py path/to/images --ledger maintenance/favorites.tsv
python scripts/dedupe_favorites.py path/to/images --ledger maintenance/favorites.tsv --apply
```

The first command records matches without deleting files. Comparison uses file
sizes, the first 1 MiB, then full SHA-256 hashes. The second command rechecks
each match and removes only the date-folder copy; both favorite folders remain
intact. Renamed identical images also match. Changed files and symlinks are kept.
The same TSV records deletion results with Japan-time timestamps. Maintenance
TSVs are ignored by Git because image filenames can be private.

## Windows EXE Build

From Windows:

```bat
cd local
build.bat
```

Each successful build installs the only executable at
`%LOCALAPPDATA%\Programs\RView\RView.exe` and registers folder and folder-background
context menus for the current Windows user. No administrator rights are needed.
The build fails without replacing the installed version if compilation fails;
close RView yourself before rebuilding if Windows reports that it is in use.
There is no viewer launch during building or registration.

From WSL (uses Windows Python/PyInstaller, including a WSL source checkout):

```bash
./local/build_from_wsl.sh
```

Preview the build/install/registration without compiling or changing files or
registry values: `./local/build_from_wsl.sh -DryRun`. To verify compilation
without updating an existing installation, run `./local/build_from_wsl.sh -BuildOnly`;
the resulting executable stays at `local/dist/RView.exe`. A normal build still
updates the established installation and removes the intermediate executable.
Registration and removal scripts also accept `-DryRun` (registration permits a
not-yet-built executable path in this mode).

Headless Windows script checks (no viewer is launched):

```powershell
python -m unittest discover -s test -p test_windows_packaging.py -v
```

Optional Windows build arguments: `-InstallDir 'D:\Apps\RView' -Python 'path\python.exe'`.
Use the same installation directory on every rebuild. The intermediate executable
is removed after installation. Build dependencies: `python -m pip install pyinstaller pywebview Pillow "pypdfium2>=5.15.2,<6"`.

Register an existing installation or remove only RView's image, Markdown and PDF menu entries:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File local\register-context-menu.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File local\unregister-context-menu.ps1
```

Registration accepts `-ExePath` for a custom location. Both scripts touch only
`HKCU\Software\Classes\Directory[\Background]\shell\RView{,Markdown}`
and `HKCU\Software\Classes\SystemFileAssociations\.pdf\shell\RViewPDF`. The folder command quotes
the executable and selected folder, including paths with spaces, Japanese,
apostrophes and brackets. A `\.` suffix protects roots and folders ending in a
backslash from Windows command-line quote escaping. Literal double quotes are
not valid Windows folder-name characters; enclosing command-line quotes are
handled by Windows before Python receives the argument.
Windows 11 shows these classic shell verbs under **Show more options**. A native
first-menu extension requires a separate packaged shell extension; this build
uses the simpler per-user registration.

If keeping Send To, use a shortcut pointing at the installed executable instead
of another executable copy. Remove old copies only after identifying their
embedded web assets against this repository's history. Do not delete unknown
executables merely because their filename matches.

## Keyboard Shortcuts

| Key | Action |
| --- | --- |
| A / Left / Numpad 4 | Previous image |
| D / Right / Numpad 6 | Next image |
| W / Up / Numpad 5 | Good (+2), then next image |
| S / Down / Numpad 2 | Bad (-2), then next image |
| Ctrl+Up / Ctrl+Numpad 5 | Slightly good (+1), then next image |
| Ctrl+Down / Ctrl+Numpad 2 | Slightly bad (-1), then next image |
| 0 (number row) | Ordinary (0): clear an earlier rating, then next image |
| Insert | Move to favorites |
| Shift+Insert | Move to favorites 2 |
| Ctrl+S | Save as |
| Ctrl+C | Copy image to clipboard |
| `[` | Open previous folder |
| `]` | Open next folder |
| Enter | Toggle menu |
| Delete | Delete image |
| Escape | Close menu / return to thumbnails / open the rating screen from thumbnails / leave the rating screen |
| F11 | Toggle fullscreen |

Ratings append to `rview-ratings.jsonl` in the image directory, with the filename,
rating and UTC time. Rating does not move or modify the image. The last record
for a filename is its current rating; earlier judgments remain available.
Saving must succeed before advancing, and the last image stays selected.
Ctrl+S retains Save As; Ctrl+W is reserved by browsers. Use Ctrl+arrows or
Ctrl+numpad for the weaker ratings. Numpad mappings use physical keys with
either Num Lock setting.

`0` records rating 0 ("ordinary"). An image whose last record is 0 is treated
exactly like an unrated image; the earlier lines stay in the file. Only the
number-row 0 is used: Numpad 0 with Num Lock off is the Insert key, which
keeps moving the image to favorites.

## Rating Screen (評価で選ぶ)

When a folder that already has `rview-ratings.jsonl` is opened (startup,
folder change, `[` / `]`), RView first shows the rating screen instead of the
viewer. It lists the number of images for +2, +1, ordinary (0 and unrated),
-1 and -2, and "all". Counts include only images that are in the folder now;
lines for moved or deleted files are ignored, as are broken or unknown lines.
Folders without the file open as before: all images, in the viewer.

- Choose a group with Up/Down (or W/S) and Enter, or click it. Groups with
  0 images cannot be chosen. The viewer opens at the first image of the group.
- Thumbnails, previous/next, the slider and the window title (`[+2 良い]`)
  stay inside the chosen group; the first and last image are the group's own.
- The group is fixed when chosen. Rating an image while viewing does not
  remove it, so a mistake can be corrected by going back and rating again.
  Favorites and deletion remove the image as usual. New files do not join
  a group. The screen recounts every time it opens, and **更新** recounts
  the current group.
- Return to the screen with Escape from the thumbnails (Escape twice from the
  viewer), the **評価で選ぶ** button in the thumbnail header, or the menu.
  Escape on the screen goes back to the list you were viewing.
- Switch to all images with **全件** on the screen or **全件表示** in the
  thumbnail header. The screen can be opened in any folder, with or without
  a ratings file.
- Passing the path of a `rview-ratings.jsonl` file instead of a folder (to the
  executable, `remote/server.py` or **フォルダ変更**) opens its folder.

Clicking outside an open menu closes it. A click immediately after regaining
window focus is ignored for menu opening; native focus behavior can vary by
desktop webview backend.

## Supported Image Formats

- PNG
- JPG / JPEG
- WebP
- BMP
- GIF
