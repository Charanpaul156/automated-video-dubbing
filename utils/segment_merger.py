"""
Utility for intelligent segment merging prior to translation and TTS synthesis.
"""
from typing import List, Dict, Any

def merge_adjacent_segments(
    segments: List[Dict[str, Any]],
    max_gap: float = 0.45,
    max_chars: int = 140,
    max_duration: float = 10.0
) -> List[Dict[str, Any]]:
    """
    Merges short adjacent speech fragments to create natural sentences/clauses.

    Args:
        segments: List of segment dicts [{'start': float, 'end': float, 'text': str}]
        max_gap: Maximum silence gap (seconds) between segments to consider them continuous
        max_chars: Maximum character length for a merged segment
        max_duration: Maximum duration (seconds) for a merged segment

    Returns:
        Merged list of segment dicts
    """
    if not segments:
        return []

    merged = []
    curr = dict(segments[0])

    for next_seg in segments[1:]:
        gap = next_seg["start"] - curr["end"]
        text_clean = curr["text"].rstrip()
        ends_with_punc = bool(text_clean and text_clean[-1] in ['.', '?', '!', '।'])
        combined_text = text_clean + " " + next_seg["text"].strip()
        combined_dur = next_seg["end"] - curr["start"]

        if (gap <= max_gap and 
            not ends_with_punc and 
            len(combined_text) <= max_chars and 
            combined_dur <= max_duration):
            curr["end"] = next_seg["end"]
            curr["text"] = combined_text
        else:
            merged.append(curr)
            curr = dict(next_seg)

    merged.append(curr)
    return merged
