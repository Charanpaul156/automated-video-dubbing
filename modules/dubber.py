import wave
import struct
from pathlib import Path
from typing import List, Dict, Any
from utils.logger import print_info, print_warning
from utils.ffmpeg_utils import (
    get_media_duration,
    adjust_audio_speed,
    mux_audio_video
)
from utils.cache import CacheManager
from modules.tts import BaseTTS

class AudioVideoDubber:
    """Handles audio segment speed alignment, hybrid timeline positioning, and video multiplexing."""

    def __init__(self, tts_backend: BaseTTS, sample_rate: int = 16000):
        self.tts_backend = tts_backend
        self.sample_rate = sample_rate

    def process_and_assemble(
        self,
        translated_segments: List[Dict[str, Any]],
        video_path: Path,
        cache_mgr: CacheManager,
        output_video_path: Path,
        voice: str = "en-US-ChristopherNeural",
        force: bool = False
    ) -> Path:
        """
        Synthesizes TTS per segment, adjusts audio speed naturally if required,
        assembles hybrid audio timeline anchored to original speech starts, and muxes with video stream.
        """
        total_duration = get_media_duration(str(video_path))
        print_info(f"Target video duration: {total_duration:.2f}s")

        aligned_clips = []
        num_segments = len(translated_segments)

        # 1. Synthesize TTS & apply gentle speed adjustments only when required to fit available window
        for i, seg in enumerate(translated_segments):
            seg_start = seg["start"]
            seg_end = seg["end"]

            # Compute available speech window before next speech segment start or video end
            if i < num_segments - 1:
                next_seg_start = translated_segments[i + 1]["start"]
                max_window = max(0.2, next_seg_start - seg_start)
            else:
                max_window = max(0.2, total_duration - seg_start)

            target_duration = max(0.2, seg_end - seg_start)
            text = seg["text"]

            raw_tts_wav = cache_mgr.get_tts_segment_path(i)

            if force or not raw_tts_wav.exists():
                self.tts_backend.generate_speech(text, raw_tts_wav, voice=voice)

            tts_duration = get_media_duration(str(raw_tts_wav))

            # Prefer natural 1.0x speech. Apply speed adjustment ONLY when clip exceeds max window
            clip_wav = raw_tts_wav
            if tts_duration > max_window:
                speed_factor = tts_duration / max_window
                clamped_speed = max(0.85, min(1.35, speed_factor))
                speed_adjusted_wav = raw_tts_wav.with_suffix(".speed.wav")
                adjust_audio_speed(str(raw_tts_wav), str(speed_adjusted_wav), clamped_speed, sample_rate=self.sample_rate)
                clip_wav = speed_adjusted_wav
            elif tts_duration < target_duration * 0.5 and tts_duration > 0.1:
                speed_factor = tts_duration / target_duration
                if speed_factor < 0.7:
                    clamped_speed = max(0.75, speed_factor)
                    speed_adjusted_wav = raw_tts_wav.with_suffix(".speed.wav")
                    adjust_audio_speed(str(raw_tts_wav), str(speed_adjusted_wav), clamped_speed, sample_rate=self.sample_rate)
                    clip_wav = speed_adjusted_wav

            aligned_clips.append({
                "start": seg_start,
                "end": seg_end,
                "clip_wav": clip_wav
            })

        # 2. Construct hybrid continuous PCM audio timeline
        print_info("Assembling hybrid continuous dubbed audio track...")
        num_samples = int((total_duration + 1.0) * self.sample_rate)
        pcm_buffer = bytearray(num_samples * 2)

        current_sample_cursor = 0

        for i, clip in enumerate(aligned_clips):
            target_start_sample = int(clip["start"] * self.sample_rate)

            # Hybrid Placement:
            # 1. Primary anchor: Start clip at target_start_sample (clip['start'])
            # 2. Safety constraint: If previous clip ran over, start immediately at current_sample_cursor (zero overlap)
            start_sample = max(target_start_sample, current_sample_cursor)

            clip_path = clip["clip_wav"]

            try:
                with wave.open(str(clip_path), "rb") as wf:
                    nframes = wf.getnframes()
                    clip_bytes = wf.readframes(nframes)

                start_byte_idx = start_sample * 2
                end_byte_idx = start_byte_idx + len(clip_bytes)

                if end_byte_idx > len(pcm_buffer):
                    pcm_buffer.extend(bytearray(end_byte_idx - len(pcm_buffer)))

                pcm_buffer[start_byte_idx:end_byte_idx] = clip_bytes
                current_sample_cursor = start_sample + nframes
            except Exception as e:
                print_warning(f"Could not read audio clip '{clip_path}': {e}")

        # Trim buffer to exact total_duration bytes
        target_byte_count = int(total_duration * self.sample_rate) * 2
        final_pcm_data = bytes(pcm_buffer[:target_byte_count])

        dubbed_audio_path = cache_mgr.dubbed_audio_path
        with wave.open(str(dubbed_audio_path), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(self.sample_rate)
            wf.writeframes(final_pcm_data)

        print_info(f"Generated unified dubbed audio track: {dubbed_audio_path}")

        # 3. Multiplex dubbed audio track with original video (stream copy mode)
        print_info("Multiplexing dubbed audio with video stream (stream copy mode)...")
        output_video_path.parent.mkdir(parents=True, exist_ok=True)
        mux_audio_video(str(video_path), str(dubbed_audio_path), str(output_video_path))

        return output_video_path
