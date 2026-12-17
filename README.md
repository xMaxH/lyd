# Lyd

Read along with **Norwegian and English voices**. Open a PDF, EPUB or TXT file, or paste text. Lyd highlights the current passage, scrolls with you and remembers where you left off.

## Download

| System | Latest version | First launch |
| --- | --- | --- |
| Windows 11 · x64 | **[Download Lyd for Windows (.exe)](https://github.com/xMaxH/lyd/releases/latest/download/Lyd-Windows-x64.exe)** | Save the app somewhere permanent and double-click it. Edge or Chrome is required. |
| Linux · x64 | **[Download Lyd for Linux (.tar.gz)](https://github.com/xMaxH/lyd/releases/latest/download/Lyd-Linux-x64.tar.gz)** | Extract the archive and run **Lyd**. Install Chromium, Chrome, Brave or Edge if needed. |

**The first launch needs internet.** Leave the setup window open while Lyd installs its own Python environment and downloads the voices. Allow several minutes and about 2 GB of free space. No manual Python setup, sign-in or API key is required. After setup, run the same file to read offline.

The launchers are unsigned. [Release notes and SHA-256 checksums](https://github.com/xMaxH/lyd/releases/latest) are available on GitHub. For Linux desktops that do not run a file on double-click, open the extracted folder in a terminal and run `./Lyd`. Use a recent glibc-based distribution.

![Lyd reading an English passage with the current sentence in green and the spoken word in gold](docs/reading.png)

## Start reading

1. Open **Voices** to compare readers. Try Vox for Norwegian Bokmål or Heart for US English. Click a voice name to select it.
2. Drop a file into the window, choose **Open file**, or press **Ctrl+V** to read copied text.
3. Press **Space** to play or pause. Click any word to start there.

| Control | Action |
| --- | --- |
| ↑ / ↓ | Adjust speed by 0.1× between 0.5× and 4× |
| ← / → | Skip back or forward a passage |
| Ctrl+O | Choose a file |
| A− / A+ | Change text size |
| Click the speed | Reset to 1× |

Use the page or chapter selector to jump through a book. The player shows time left and total reading time for the entire document at the selected speed. Times marked **≈** are estimates that improve as Lyd measures the voice and recognizes scanned pages. The slider and percentage track your position within the current page or section. Reopen a file to resume. The initial language guess can be changed from the bottom-left voice menu.

### Reading PDFs

Lyd shows the original PDF pages, including pictures and typography. Click a printed word to start reading there. Green shading marks the current passage. Leave **Follow** on to scroll with the voice or turn it off to browse independently.

Choose **Continuous**, **Single page** or **Two pages** in the toolbar. Click the zoom field between **−** and **+**, type a percentage from 10 to 800 (for example, **112.5%**) and press **Enter**. Press **Esc** to cancel. The arrow opens the presets, including **Fit width** and **Fit page**. Lyd remembers your settings.

On scanned pages, Lyd uses local **Tesseract OCR** if installed and available on PATH. Use **OCR** to retry recognition on the current page.

## Documents and privacy

Speech and document processing run on your computer. A local server on the loopback interface connects the reader to a separate Chromium browser profile. Lyd stores preferences and reading positions locally. It downloads tools and models during setup and does not send your documents to a speech service.

Complex columns, equations and scanned pages can produce mistakes in reading order or highlighting. Use DRM-free EPUBs and unencrypted PDFs. PDF and EPUB files are limited to 160 MiB, TXT to 12 MB. PDFs are limited to 5,000 pages. Extraction also limits chapter sizes and total text.

## Acceleration

The standard download works on CPU. The processor button near the text size controls opens **Speech settings**. Auto prefers an available NVIDIA CUDA backend. CPU only skips acceleration. The settings panel explains any CPU fallback.

Optional GPU setup requires a compatible NVIDIA driver and CUDA 13 libraries. Run the downloaded program with `--gpu` once, for example `./Lyd --gpu` or `.\Lyd-Windows-x64.exe --gpu` in PowerShell. This downloads additional libraries and the full-precision English model. GPU support was developed on Linux. Windows CUDA is experimental.

## Build from source

Use Go 1.27.5 or a patched newer version. Run `go build -o Lyd launcher.go` on Linux or `go build -o Lyd.exe launcher.go` on Windows. Run the result with `--self-test` to install the local runtime and synthesize speech in both languages without opening the UI. The script `packaging/build.sh` builds both release targets on Linux.

The launcher keeps app files under `~/.local/share/lyd-reader/app` on Linux or `%LOCALAPPDATA%\Lyd\app` on Windows. The sibling browser directory holds reading preferences and progress. To uninstall, close Lyd, delete the launcher and remove its app directory. Keep the browser directory if you want to retain reading progress.

## Credits

Lyd uses [Piper](https://github.com/OHF-Voice/piper1-gpl), [ONNX Runtime](https://github.com/microsoft/onnxruntime), [PDFium via pypdfium2](https://github.com/pypdfium2-team/pypdfium2) and [uv](https://github.com/astral-sh/uv). Norwegian voices come from [Vox](https://huggingface.co/rasmusjs/nb_NO-vox-medium) and [Piper Norwegian](https://huggingface.co/rhasspy/piper-voices/tree/main/no/no_NO). English voices use [Kokoro](https://huggingface.co/onnx-community/Kokoro-82M-v1.0-ONNX-timestamped). OCR data comes from [tessdata_fast](https://github.com/tesseract-ocr/tessdata_fast). See the upstream projects for their respective licenses and the [asset manifest](packaging/assets.json) for the files and checksums.
