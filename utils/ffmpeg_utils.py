import shutil
import subprocess
import os
import wave
import struct
from pathlib import Path
from utils.logger import print_info, print_warning, print_error

def get_ffmpeg_executable() -> str:
    """
    Locates FFmpeg executable.
    Checks system PATH first, then imageio_ffmpeg fallback.
    Raises RuntimeError if FFmpeg cannot be found.
    """
    ffmpeg_path = shutil.which("ffmpeg")
    if ffmpeg_path:
        return ffmpeg_path
    
    try:
        import imageio_ffmpeg
        ffmpeg_path = imageio_ffmpeg.get_ffmpeg_exe()
        if ffmpeg_path and os.path.exists(ffmpeg_path):
            return ffmpeg_path
    except ImportError:
        pass
    
    raise RuntimeError(
        "FFmpeg executable not found! Please install FFmpeg on system PATH "
        "or ensure `imageio-ffmpeg` package is installed (`pip install imageio-ffmpeg`)."
    )

def run_ffmpeg_command(cmd: list[str]) -> subprocess.CompletedProcess:
    """Executes FFmpeg command and raises detailed error if process returns non-zero code."""
    ffmpeg_bin = get_ffmpeg_executable()
    full_cmd = [ffmpeg_bin] + cmd
    
    try:
        res = subprocess.run(full_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=True)
        return res
    except subprocess.CalledProcessError as e:
        error_msg = e.stderr.strip() if e.stderr else str(e)
        raise RuntimeError(f"FFmpeg command failed: {' '.join(full_cmd)}\nError details: {error_msg}") from e

def extract_audio_from_video(video_path: str, output_audio_path: str, sample_rate: int = 16000) -> str:
    """Extracts mono 16kHz WAV audio from video file with EBU R128 loudness normalization."""
    cmd = [
        "-y",
        "-i", video_path,
        "-vn",
        "-af", "loudnorm=I=-16:TP=-1.5:LRA=11",
        "-acodec", "pcm_s16le",
        "-ac", "1",
        "-ar", str(sample_rate),
        output_audio_path
    ]
    run_ffmpeg_command(cmd)
    return output_audio_path

def get_media_duration(file_path: str) -> float:
    """Extracts media duration in seconds using ffprobe/ffmpeg info."""
    ffmpeg_bin = get_ffmpeg_executable()
    # Try ffprobe if available
    ffprobe_bin = shutil.which("ffprobe")
    if ffprobe_bin:
        cmd = [
            ffprobe_bin, "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            file_path
        ]
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        if res.returncode == 0 and res.stdout.strip():
            try:
                return float(res.stdout.strip())
            except ValueError:
                pass

    # Fallback to wave if WAV file
    if file_path.lower().endswith(".wav"):
        try:
            with wave.open(file_path, "rb") as wf:
                frames = wf.getnframes()
                rate = wf.getframerate()
                return frames / float(rate)
        except Exception:
            pass

    # Fallback parsing ffmpeg stderr
    cmd = [ffmpeg_bin, "-i", file_path]
    res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    for line in res.stderr.splitlines():
        if "Duration:" in line:
            # Extract Duration: 00:01:23.45
            parts = line.split("Duration:")[1].split(",")[0].strip().split(":")
            if len(parts) == 3:
                h, m, s = float(parts[0]), float(parts[1]), float(parts[2])
                return h * 3600 + m * 60 + s
    raise RuntimeError(f"Could not determine media duration for file: {file_path}")

def adjust_audio_speed(input_wav: str, output_wav: str, speed_factor: float, sample_rate: int = 16000) -> str:
    """
    Adjusts audio playback speed using FFmpeg's atempo filter.
    speed_factor > 1.0 speeds up audio (makes it shorter).
    speed_factor < 1.0 slows down audio (makes it longer).
    """
    # Clamp speed factor to safe atempo bounds [0.5, 2.0]
    speed_factor = max(0.5, min(2.0, speed_factor))
    
    if abs(speed_factor - 1.0) < 0.02:
        # No significant speed adjustment needed, convert/copy directly
        cmd = ["-y", "-i", input_wav, "-acodec", "pcm_s16le", "-ac", "1", "-ar", str(sample_rate), output_wav]
    else:
        cmd = [
            "-y",
            "-i", input_wav,
            "-filter:a", f"atempo={speed_factor:.4f}",
            "-acodec", "pcm_s16le",
            "-ac", "1",
            "-ar", str(sample_rate),
            output_wav
        ]
    run_ffmpeg_command(cmd)
    return output_wav

def convert_audio_to_wav(input_file: str, output_wav: str, sample_rate: int = 16000) -> str:
    """Converts any audio format (e.g. MP3 from EdgeTTS) to standard PCM 16-bit 16kHz Mono WAV."""
    cmd = [
        "-y",
        "-i", input_file,
        "-acodec", "pcm_s16le",
        "-ac", "1",
        "-ar", str(sample_rate),
        output_wav
    ]
    run_ffmpeg_command(cmd)
    return output_wav

def mux_audio_video(video_path: str, audio_path: str, output_video_path: str) -> str:
    """
    Combines video stream and new dubbed audio track into final MP4.
    Uses -c:v copy to avoid re-encoding video stream whenever possible.
    """
    cmd = [
        "-y",
        "-i", video_path,
        "-i", audio_path,
        "-c:v", "copy",
        "-c:a", "aac",
        "-b:a", "192k",
        "-map", "0:v:0",
        "-map", "1:a:0",
        "-shortest",
        output_video_path
    ]
    run_ffmpeg_command(cmd)
    return output_video_path
