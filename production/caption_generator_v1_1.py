from __future__ import annotations

import importlib.util
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "production" / "caption_generator_v1.py"

spec = importlib.util.spec_from_file_location("caption_generator_v1", SOURCE)
if spec is None or spec.loader is None:
    raise RuntimeError("Unable to load Caption Generator v1.")

base = importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)

base.VERSION = "1.1.0"
MIN_CUE_SECONDS = 1.2
MAX_LINE_CHARS = 48
MAX_LINES = 2


def reflow(text):
    words = " ".join(text.split()).split()
    lines = []
    current = ""

    for word in words:
        candidate = f"{current} {word}".strip()
        if current and len(candidate) > MAX_LINE_CHARS:
            lines.append(current)
            current = word
        else:
            current = candidate

    if current:
        lines.append(current)

    return lines


def cue_duration(cue, total_duration, total_words):
    return total_duration * max(1, cue["words"]) / max(1, total_words)


def improved_build_srt(narration, chunk_records, total_duration):
    if not chunk_records:
        raise RuntimeError("No voiceover chunks found.")

    counts = [int(item["characters"]) for item in chunk_records]
    if any(value <= 0 for value in counts):
        raise RuntimeError("Invalid chunk character count.")

    if sum(counts) != len(narration):
        raise RuntimeError("Chunk character count mismatch.")

    chunks = []
    cursor = 0
    for count in counts:
        chunks.append(narration[cursor:cursor + count])
        cursor += count

    if "".join(chunks) != narration:
        raise RuntimeError("Narration reconstruction failed.")

    duration_sum = sum(float(x["duration_seconds"]) for x in chunk_records)
    if abs(duration_sum - total_duration) > 1.25:
        raise RuntimeError("Chunk duration and final audio duration mismatch.")

    all_entries = []
    global_offset = 0.0
    cue_number = 1
    merge_count = 0
    unresolved_short = []

    for chunk_index, (chunk_text, record) in enumerate(
        zip(chunks, chunk_records), start=1
    ):
        duration = float(record["duration_seconds"])
        initial = base.make_caption_cues(chunk_text)

        cues = [
            {
                "text": " ".join(item["text"].split()),
                "words": item["words"],
            }
            for item in initial
        ]

        if not cues:
            raise RuntimeError(f"Chunk {chunk_index} has no caption cues.")

        # Merge adjacent short cues without crossing chunk boundaries.
        while True:
            total_words = sum(max(1, x["words"]) for x in cues)
            short_index = next(
                (
                    i for i, cue in enumerate(cues)
                    if not cue.get("unmergeable") and cue_duration(cue, duration, total_words)
                    < MIN_CUE_SECONDS
                ),
                None,
            )

            if short_index is None:
                break

            candidates = []
            for neighbor in (short_index + 1, short_index - 1):
                if neighbor < 0 or neighbor >= len(cues):
                    continue

                left = min(short_index, neighbor)
                right = max(short_index, neighbor)
                combined = (
                    cues[left]["text"].strip()
                    + " "
                    + cues[right]["text"].strip()
                ).strip()

                lines = reflow(combined)
                if len(lines) <= MAX_LINES:
                    candidate = {
                        "left": left,
                        "right": right,
                        "text": "\n".join(lines),
                        "words": base.word_count(combined),
                        "line_count": len(lines),
                        "characters": len(combined),
                    }
                    candidates.append(candidate)

            if not candidates:
                unresolved_short.append({
                    "chunk": chunk_index,
                    "text": cues[short_index]["text"],
                    "estimated_seconds": round(
                        cue_duration(cues[short_index], duration, total_words), 3
                    ),
                })
                # Avoid repeatedly selecting this unmergeable cue.
                cues[short_index]["unmergeable"] = True
                remaining = [
                    i for i, cue in enumerate(cues)
                    if not cue.get("unmergeable")
                    and cue_duration(cue, duration, total_words)
                    < MIN_CUE_SECONDS
                ]
                if not remaining:
                    break
                continue

            chosen = min(
                candidates,
                key=lambda x: (
                    x["line_count"],
                    x["characters"],
                    x["words"],
                ),
            )

            left, right = chosen["left"], chosen["right"]
            merged = {
                "text": chosen["text"],
                "words": chosen["words"],
            }
            cues[left:right + 1] = [merged]
            merge_count += 1

        # Recompute timing after all merges in this chunk.
        total_words = sum(max(1, x["words"]) for x in cues)
        elapsed = 0.0

        for cue in cues:
            cue_seconds = duration * max(1, cue["words"]) / total_words
            start = global_offset + elapsed
            elapsed += cue_seconds
            end = global_offset + elapsed

            all_entries.append({
                "index": cue_number,
                "start": start,
                "end": end,
                "text": cue["text"],
                "words": cue["words"],
                "chunk_index": chunk_index,
            })
            cue_number += 1

        global_offset += duration

    blocks = []
    for cue in all_entries:
        blocks.append(
            f"{cue['index']}\n"
            f"{base.srt_timestamp(cue['start'])} --> "
            f"{base.srt_timestamp(cue['end'])}\n"
            f"{cue['text']}"
        )

    srt_text = "\n\n".join(blocks) + "\n"

    durations = [x["end"] - x["start"] for x in all_entries]
    min_duration = min(durations) if durations else 0
    under_min = sum(x < MIN_CUE_SECONDS - 0.001 for x in durations)

    stats = {
        "caption_count": len(all_entries),
        "chunk_count": len(chunk_records),
        "chunk_duration_sum_seconds": round(duration_sum, 3),
        "caption_timeline_end_seconds": round(all_entries[-1]["end"], 3),
        "word_count_in_captions": sum(x["words"] for x in all_entries),
        "timing_method": "ESTIMATED_CHUNK_WEIGHTED",
        "word_level_alignment_verified": False,
        "captions_merged": merge_count,
        "minimum_caption_duration_seconds": MIN_CUE_SECONDS,
        "actual_minimum_caption_duration_seconds": round(min_duration, 3),
        "captions_under_minimum": under_min,
        "unresolved_short_cues": unresolved_short,
    }

    if abs(all_entries[0]["start"]) > 0.001:
        raise RuntimeError("Caption timeline does not start at zero.")

    if abs(all_entries[-1]["end"] - duration_sum) > 0.02:
        raise RuntimeError("Caption timeline does not cover the audio.")

    return srt_text, stats


_original_generate = base.generate_for_label


def improved_generate_for_label(label, voice, draft, output_dir):
    result = _original_generate(label, voice, draft, output_dir)

    srt_path = Path(result["srt_file"])
    content = srt_path.read_text(encoding="utf-8-sig").strip()
    blocks = re.split(r"\n\s*\n", content)

    durations = []
    for block in blocks:
        lines = block.splitlines()
        if len(lines) < 3 or "-->" not in lines[1]:
            continue
        start, end = [
            x.strip() for x in lines[1].split("-->")
        ]
        def to_seconds(value):
            h, m, rest = value.split(":")
            s, ms = rest.split(",")
            return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000
        durations.append(to_seconds(end) - to_seconds(start))

    minimum = min(durations) if durations else 0
    under_min = sum(x < MIN_CUE_SECONDS - 0.001 for x in durations)

    result["minimum_caption_duration_seconds"] = MIN_CUE_SECONDS
    result["actual_minimum_caption_duration_seconds"] = round(minimum, 3)
    result["captions_under_minimum"] = under_min
    result["status"] = (
        "CAPTION_FILE_TECHNICAL_PASS" if under_min == 0
        else "CAPTION_FILE_QUALITY_HOLD"
    )
    return result


base.build_srt = improved_build_srt
base.generate_for_label = improved_generate_for_label

if __name__ == "__main__":
    raise SystemExit(base.main())


