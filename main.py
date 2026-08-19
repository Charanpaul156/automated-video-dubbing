import argparse
import sys
import time
from pathlib import Path

from config import DEFAULT_OUTPUT_DIR, DEFAULT_CACHE_DIR, DEFAULT_WHISPER_MODEL, DEFAULT_TTS_VOICE, DEFAULT_TARGET_LANG, SUPPORTED_WHISPER_MODELS
from utils.logger import StageTimer, print_header, print_success, print_info, print_warning, print_error, console
from utils.ffmpeg_utils import get_ffmpeg_executable, get_media_duration
from utils.segment_merger import merge_adjacent_segments

from modules.downloader import YouTubeDownloader
from modules.transcriber import WhisperTranscriber
from modules.translator import DeepTranslatorBackend
from modules.tts import EdgeTTSBackend
from modules.dubber import AudioVideoDubber

POPULAR_VOICES = [
    "en-US-ChristopherNeural (Male - US)",
    "en-US-EricNeural (Male - US)",
    "en-US-AvaNeural (Female - US)",
    "en-US-EmmaNeural (Female - US)",
    "en-GB-SoniaNeural (Female - UK)",
    "en-GB-RyanNeural (Male - UK)",
    "en-IN-NeerjaNeural (Female - India)",
    "en-IN-PrabhatNeural (Male - India)"
]

def parse_args():
    parser = argparse.ArgumentParser(
        description="Automated Video Dubbing System - Transcribe, translate, and dub YouTube videos to English."
    )
    parser.add_argument("url", nargs="?", help="YouTube video URL (e.g. https://www.youtube.com/watch?v=...)")
    parser.add_argument("--model", "-m", default=DEFAULT_WHISPER_MODEL, choices=SUPPORTED_WHISPER_MODELS,
                        help=f"Whisper model size for transcription (default: {DEFAULT_WHISPER_MODEL})")
    parser.add_argument("--voice", "-v", default=DEFAULT_TTS_VOICE,
                        help=f"Edge-TTS voice (default: {DEFAULT_TTS_VOICE})")
    parser.add_argument("--target-lang", "-t", default=DEFAULT_TARGET_LANG,
                        help=f"Target language for dubbing (default: {DEFAULT_TARGET_LANG})")
    parser.add_argument("--output", "-o", default=str(DEFAULT_OUTPUT_DIR),
                        help="Output directory for final dubbed video")
    parser.add_argument("--force", "-f", action="store_true",
                        help="Bypass cached intermediate files and re-run all steps")
    parser.add_argument("--list-voices", action="store_true",
                        help="List popular available Edge-TTS voices and exit")

    return parser.parse_args()

def main():
    args = parse_args()

    if args.list_voices:
        print_header("Popular Edge-TTS Voices")
        for v in POPULAR_VOICES:
            console.print(f"  • {v}")
        sys.exit(0)

    if not args.url:
        print_header("Automated Video Dubbing System")
        print_error("No YouTube URL provided.")
        console.print("Usage: python main.py \"YOUTUBE_URL\" [--model base] [--voice en-US-ChristopherNeural]\n")
        args.url = console.input("[bold yellow]Enter YouTube URL:[/bold yellow] ").strip()
        if not args.url:
            print_error("URL cannot be empty. Exiting.")
            sys.exit(1)

    print_header("Automated Video Dubbing System")

    # 1. Environment & Pre-check
    try:
        ffmpeg_bin = get_ffmpeg_executable()
        print_info(f"FFmpeg binary verified: [dim]{ffmpeg_bin}[/dim]")
    except Exception as e:
        print_error(f"Environment Error: {e}")
        sys.exit(1)

    output_dir = Path(args.output)
    output_dir.mkdir(parents=True, exist_ok=True)
    cache_mgr = CacheManager(DEFAULT_CACHE_DIR, args.url)
    if args.force:
        cache_mgr.clear()

    total_start_time = time.time()
    stage_benchmarks = {}

    try:
        # STAGE 1: Download Video & Audio
        with StageTimer("1. Video & Audio Extraction") as timer:
            if not args.force and cache_mgr.has_media():
                print_info("Found cached video & audio. Skipping download.")
                video_file, audio_file = cache_mgr.video_path, cache_mgr.audio_path
            else:
                video_file, audio_file = YouTubeDownloader.download(
                    args.url, cache_mgr.video_path, cache_mgr.audio_path
                )
        stage_benchmarks["1. Extraction"] = timer.elapsed

        video_duration = get_media_duration(str(video_file))

        # STAGE 2: Speech Transcription
        with StageTimer("2. Speech Transcription (Whisper)") as timer:
            cached_transcript = cache_mgr.load_json(cache_mgr.transcript_path)
            if not args.force and cached_transcript:
                print_info("Found cached transcription data. Skipping Whisper run.")
                raw_segments = cached_transcript["segments"]
                source_lang = cached_transcript["language"]
            else:
                transcriber = WhisperTranscriber(model_size=args.model, device="cpu", compute_type="int8")
                raw_segments, source_lang = transcriber.transcribe(audio_file)
                cache_mgr.save_json(cache_mgr.transcript_path, {
                    "language": source_lang,
                    "segments": raw_segments
                })
            segments = merge_adjacent_segments(raw_segments)
        stage_benchmarks["2. Transcription"] = timer.elapsed
        print_info(f"Detected source language: [bold cyan]{source_lang.upper()}[/bold cyan] ({len(raw_segments)} raw segments -> [bold green]{len(segments)} merged segments[/bold green])")

        # STAGE 3: Translation
        with StageTimer("3. Language Translation") as timer:
            cached_translation = cache_mgr.load_json(cache_mgr.translated_path)
            if not args.force and cached_translation:
                print_info("Found cached translation data. Skipping translation step.")
                translated_segments = cached_translation["segments"]
            else:
                translator = DeepTranslatorBackend()
                translated_segments = translator.translate_segments(segments, source_lang=source_lang, target_lang=args.target_lang)
                cache_mgr.save_json(cache_mgr.translated_path, {
                    "target_language": args.target_lang,
                    "segments": translated_segments
                })
        stage_benchmarks["3. Translation"] = timer.elapsed

        # STAGE 4 & 5: TTS Synthesis & Timeline Dubbing
        final_video_name = f"dubbed_{video_file.stem}_{args.target_lang}.mp4"
        final_output_path = output_dir / final_video_name

        with StageTimer("4 & 5. TTS Generation & Audio Timeline Synchronization") as timer:
            tts_backend = EdgeTTSBackend()
            dubber = AudioVideoDubber(tts_backend=tts_backend)
            result_video_path = dubber.process_and_assemble(
                translated_segments=translated_segments,
                video_path=video_file,
                cache_mgr=cache_mgr,
                output_video_path=final_output_path,
                voice=args.voice,
                force=args.force
            )
        stage_benchmarks["4. TTS & Sync & Mux"] = timer.elapsed

        total_elapsed = time.time() - total_start_time
        rtf = total_elapsed / video_duration if video_duration > 0 else 0

        # BENCHMARK REPORT
        print_header("Processing & Performance Benchmark")
        console.print(f"[bold white]Input Video Duration:[/bold white] {video_duration:.2f} seconds")
        for stage, duration in stage_benchmarks.items():
            console.print(f"  • [cyan]{stage}:[/cyan] {duration:.2f}s")
        console.print(f"  • [cyan]Failed TTS Segments:[/cyan] {tts_backend.failed_segments_count}")
        console.print(f"[bold green]Total Execution Time:[/bold green] {total_elapsed:.2f}s")
        console.print(f"[bold yellow]Real-Time Factor (RTF):[/bold yellow] {rtf:.2f}x ([dim]Total Time / Video Duration[/dim])\n")

        print_success(f"Successfully generated dubbed video: [bold underline]{result_video_path.resolve()}[/bold underline]")

        import shutil
        if video_duration > 3000:
            sub_dest = Path("submission/2_hour_dubbed.mp4")
            sub_dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(result_video_path, sub_dest)
            print_info(f"Safety copy saved to submission: [bold cyan]{sub_dest.resolve()}[/bold cyan]")
        elif video_duration > 1000 and not Path("submission/30_minute_dubbed.mp4").exists():
            sub_dest = Path("submission/30_minute_dubbed.mp4")
            sub_dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(result_video_path, sub_dest)
            print_info(f"Safety copy saved to submission: [bold cyan]{sub_dest.resolve()}[/bold cyan]")

    except Exception as e:
        print_error(f"Dubbing pipeline failed: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()
