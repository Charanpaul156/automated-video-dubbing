# Automated Video Dubbing System

An end-to-end Python application that takes a YouTube video URL in any language, transcribes the speech, translates it to English, synthesizes natural neural English speech, aligns the timeline, and outputs a synchronized dubbed video.

---

## Architecture Overview

```
YouTube URL
   │
   ▼
[1. Download Stage]        ──► yt-dlp extracts video (.mp4) and mono 16kHz audio (.wav)
   │
   ▼
[2. Transcription Stage]   ──► faster-whisper extracts text, timestamps, & language
   │
   ▼
[3. Translation Stage]     ──► BaseTranslator (DeepTranslatorBackend) translates to English
   │
   ▼
[4. Speech Synthesis Stage] ──► BaseTTS (EdgeTTSBackend) renders neural English voices
   │
   ▼
[5. Dubbing & Muxing Stage] ──► FFmpeg atempo speed adjustment + sample-accurate timeline alignment
   │
   ▼
Final Dubbed MP4 Video
```

---

## Windows Prerequisites & Environment Setup

To run the dubbing pipeline without warnings or fallback errors, ensure both **FFmpeg** and a **JavaScript Runtime (Deno)** are installed on your Windows system PATH:

### 1. Install FFmpeg & Deno via Windows Package Manager (`winget`)

Open PowerShell or Command Prompt and run:

```powershell
# 1. Install FFmpeg
winget install Gyan.FFmpeg --accept-source-agreements --accept-package-agreements

# 2. Install Deno (Supported JS Runtime for yt-dlp)
winget install DenoLand.Deno --accept-source-agreements --accept-package-agreements
```

*Note: Restart your terminal after installation to refresh system PATH environment variables.*

### 2. Verify Installation

```powershell
ffmpeg -version
deno --version
```

### 3. Install Python Dependencies

```bash
pip install -r requirements.txt
```

---

## How to Run the System

### Basic Usage
Pass any YouTube video URL as a command-line argument:

```bash
python main.py "https://www.youtube.com/watch?v=YOUR_VIDEO_ID"
```

### Advanced Command Line Options

| Option | Flag | Description | Default |
| :--- | :--- | :--- | :--- |
| **Model Size** | `--model`, `-m` | Whisper model size (`tiny`, `base`, `small`, `medium`, `large-v3`) | `base` |
| **Voice** | `--voice`, `-v` | Edge-TTS voice choice | `en-US-ChristopherNeural` |
| **Target Lang** | `--target-lang`, `-t` | Target language code | `en` |
| **Output Path** | `--output`, `-o` | Output directory for final video | `output/` |
| **Bypass Cache** | `--force`, `-f` | Re-run full pipeline ignoring cached intermediate steps | `False` |
| **List Voices** | `--list-voices` | Print popular Edge-TTS voices and exit | - |

#### Example Commands:

Run with `base` model (recommended for Indic languages):
```bash
python main.py "https://www.youtube.com/watch?v=YOUR_VIDEO_ID" --model base
```

Run with a female British voice:
```bash
python main.py "https://www.youtube.com/watch?v=YOUR_VIDEO_ID" --voice en-GB-SoniaNeural
```

Force fresh run ignoring cache:
```bash
python main.py "https://www.youtube.com/watch?v=YOUR_VIDEO_ID" --force
```

---

## Benchmarking & Performance Evaluation

The application automatically benchmarks and reports processing time per stage and the total Real-Time Factor (RTF):

$$\text{Real-Time Factor (RTF)} = \frac{\text{Total Pipeline Processing Time (seconds)}}{\text{Input Video Duration (seconds)}}$$

* An RTF $< 1.0x$ means dubbing completes **faster than real-time**.
* An RTF of $0.4x - 0.9x$ is typical for CPU-only execution with `faster-whisper`.

---

## Models & Open Source Tools Used

- **Video Extraction**: [`yt-dlp`](https://github.com/yt-dlp/yt-dlp) + [`deno`](https://deno.com) JS runtime
- **Speech Recognition**: [`faster-whisper`](https://github.com/SYSTRAN/faster-whisper) (OpenAI Whisper on CTranslate2)
- **Translation Engine**: [`deep-translator`](https://github.com/nidhaloff/deep-translator) (`GoogleTranslator`)
- **Speech Synthesis**: [`edge-tts`](https://github.com/rany2/edge-tts) (Microsoft Edge Neural TTS API)
- **Audio & Video Muxing**: `FFmpeg` (`atempo` speed filter & `-c:v copy` multiplexing)
