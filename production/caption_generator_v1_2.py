from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import math
import re
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "production" / "caption_generator_v1.py"

spec = importlib.util.spec_from_file_location("caption_generator_v1", SOURCE)
if spec is None or spec.loader is None:
    raise RuntimeError("Unable to load Caption Generator v1.")

base = importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)

VERSION = "1.2.0"
MIN_CUE_SECONDS = 1.2
MAX_LINE_CHARS = 48
MAX_LINES = 2


def sha256_file(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def wrap_words(words):
    lines = []
    current = ""

    for word in words:
        candidate = f"{current} {word}".strip()

        if len(candidate) > MAX_LINE_CHARS:
            if not current:
                return None
            lines.append(current)
            current = word
        else:
            current = candidate

        if len(lines) >= MAX_LINES and current:
            return None

    if current:
        lines.append(current)

    if not lines or len(lines) > MAX_LINES:
        return None

    return lines


def fits(words):
    return wrap_words(words) is not None


def sentence_end(word):
    return bool(re.search(r"[.!?]['\"\)\]]?$", word))


def make_groups(text, chunk_duration):
    words = text.split()

    if not words:
        raise RuntimeError("Empty narration chunk.")

    total_words = len(words)
    minimum_words = max(
        1,
        math.ceil((MIN_CUE_SECONDS * total_words / chunk_duration) - 1e-9)
    )

    if not fits(words[:minimum_words]):
        raise RuntimeError(
            "Minimum-duration caption cannot fit within two readable lines."
        )

    boundaries = {
        index + 1
        for index, word in enumerate(words)
        if sentence_end(word)
    }

    groups = []
    cursor = 0
    count = len(words)

    while cursor < count:
        remaining = count - cursor

        if remaining < minimum_words:
            if not groups:
                raise RuntimeError(
                    "Final caption fragment is shorter than minimum duration."
                )

            previous = groups[-1]
            combined = previous + words[cursor:]

            if not fits(combined):
                raise RuntimeError(
                    "Final short fragment cannot be balanced without "
                    "breaking the two-line limit."
                )

            groups[-1] = combined
            cursor = count
            break

        max_end = cursor
        for end in range(cursor + 1, count + 1):
            if not fits(words[cursor:end]):
                break
            max_end = end

        if max_end - cursor < minimum_words:
            raise RuntimeError("No valid caption group fits the constraints.")

        if max_end == count:
            groups.append(words[cursor:count])
            cursor = count
            break

        sentence_candidates = [
            boundary
            for boundary in boundaries
            if cursor + minimum_words <= boundary <= max_end
        ]

        end = (
            max(sentence_candidates)
            if sentence_candidates
            else max_end
        )

        tail_words = count - end

        # Avoid creating a final fragment below the minimum duration.
        if 0 < tail_words < minimum_words:
            selected_start = None

            lower = cursor + minimum_words
            upper = end - minimum_words

            for new_start in range(upper, lower - 1, -1):
                prefix = words[cursor:new_start]
                suffix = words[new_start:end]

                if (
                    len(prefix) >= minimum_words
                    and len(suffix) >= minimum_words
                    and fits(prefix)
                    and fits(suffix)
                ):
                    selected_start = new_start
                    break

            if selected_start is None:
                raise RuntimeError(
                    "Cannot balance final captions while preserving "
                    "minimum duration and line limits."
                )

            groups.append(words[cursor:selected_start])
            cursor = selected_start
            continue

        group = words[cursor:end]

        if len(group) < minimum_words:
            raise RuntimeError("Caption group is below minimum word threshold.")

        groups.append(group)
        cursor = end

    for group in groups:
        if len(group) < minimum_words:
            raise RuntimeError("Unresolved short caption detected.")
        if not fits(group):
            raise RuntimeError("Caption exceeds two-line readability limit.")

    return groups


def build_srt(narration, chunk_records, total_duration):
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

    duration_sum = sum(
        float(item["duration_seconds"]) for item in chunk_records
    )

    if abs(duration_sum - total_duration) > 1.25:
        raise RuntimeError("Chunk and final audio duration mismatch.")

    entries = []
    global_offset = 0.0
    cue_number = 1
    total_merges_or_rebalances = 0

    for chunk_index, (chunk_text, record) in enumerate(
        zip(chunks, chunk_records), start=1
    ):
        duration = float(record["duration_seconds"])

        if duration <= 0:
            raise RuntimeError("Invalid chunk duration.")

        groups = make_groups(chunk_text, duration)
        total_words = sum(len(group) for group in groups)

        if total_words != len(chunk_text.split()):
            raise RuntimeError("Chunk word count was not preserved.")

        elapsed = 0.0

        for group in groups:
            display_lines = wrap_words(group)
            display = "\n".join(display_lines)
            cue_words = len(group)

            cue_seconds = duration * cue_words / total_words
            start = global_offset + elapsed
            elapsed += cue_seconds
            end = global_offset + elapsed

            if end - start < MIN_CUE_SECONDS - 0.001:
                raise RuntimeError("Caption duration below minimum.")

            entries.append({
                "index": cue_number,
                "start": start,
                "end": end,
                "text": display,
                "words": cue_words,
                "chunk_index": chunk_index,
                "line_count": len(display_lines),
                "max_line_characters": max(map(len, display_lines)),
            })
            cue_number += 1

        global_offset += duration

    if not entries:
        raise RuntimeError("No caption entries generated.")

    source_tokens = narration.split()
    caption_tokens = []

    for entry in entries:
        caption_tokens.extend(entry["text"].split())

    if source_tokens != caption_tokens:
        raise RuntimeError("Caption text differs from source narration.")

    blocks = []

    for entry in entries:
        blocks.append(
            f"{entry['index']}\n"
            f"{base.srt_timestamp(entry['start'])} --> "
            f"{base.srt_timestamp(entry['end'])}\n"
            f"{entry['text']}"
        )

    srt_text = "\n\n".join(blocks) + "\n"

    durations = [item["end"] - item["start"] for item in entries]

    stats = {
        "caption_count": len(entries),
        "chunk_count": len(chunk_records),
        "chunk_duration_sum_seconds": round(duration_sum, 3),
        "caption_timeline_end_seconds": round(entries[-1]["end"], 3),
        "word_count_in_captions": len(caption_tokens),
        "source_word_count": len(source_tokens),
        "source_text_preserved": True,
        "timing_method": "ESTIMATED_CHUNK_WEIGHTED",
        "word_level_alignment_verified": False,
        "minimum_caption_duration_seconds": MIN_CUE_SECONDS,
        "actual_minimum_caption_duration_seconds": round(min(durations), 3),
        "captions_under_minimum": sum(
            value < MIN_CUE_SECONDS - 0.001 for value in durations
        ),
        "maximum_lines": max(item["line_count"] for item in entries),
        "maximum_line_characters": max(
            item["max_line_characters"] for item in entries
        ),
        "captions_over_two_lines": sum(
            item["line_count"] > MAX_LINES for item in entries
        ),
        "captions_over_line_character_limit": sum(
            item["max_line_characters"] > MAX_LINE_CHARS
            for item in entries
        ),
        "captions_merged_or_rebalanced": total_merges_or_rebalances,
    }

    if abs(entries[0]["start"]) > 0.001:
        raise RuntimeError("Caption timeline does not start at zero.")

    if abs(entries[-1]["end"] - duration_sum) > 0.02:
        raise RuntimeError("Caption timeline does not cover the audio.")

    return srt_text, stats


base.build_srt = build_srt

def generate_for_label(label, voice, draft, output_dir):
    result = base.generate_for_label(label, voice, draft, output_dir)

    srt_path = Path(result["srt_file"])
    content = srt_path.read_text(encoding="utf-8-sig").strip()
    blocks = re.split(r"\n\s*\n", content)

    durations = []
    max_lines = 0
    max_chars = 0
    under_minimum = 0
    over_lines = 0
    over_chars = 0

    def to_seconds(value):
        hours, minutes, rest = value.split(":")
        seconds, millis = rest.split(",")
        return (
            int(hours) * 3600
            + int(minutes) * 60
            + int(seconds)
            + int(millis) / 1000
        )

    for block in blocks:
        lines = block.splitlines()

        if len(lines) < 3 or "-->" not in lines[1]:
            raise RuntimeError("Invalid SRT block.")

        start, end = [value.strip() for value in lines[1].split("-->")]
        cue_duration = to_seconds(end) - to_seconds(start)
        caption_lines = lines[2:]

        durations.append(cue_duration)
        max_lines = max(max_lines, len(caption_lines))
        max_chars = max(max_chars, max(map(len, caption_lines)))

        if cue_duration < MIN_CUE_SECONDS - 0.001:
            under_minimum += 1
        if len(caption_lines) > MAX_LINES:
            over_lines += 1
        if any(len(line) > MAX_LINE_CHARS for line in caption_lines):
            over_chars += 1

    result.update({
        "version": VERSION,
        "minimum_caption_duration_seconds": MIN_CUE_SECONDS,
        "actual_minimum_caption_duration_seconds": round(
            min(durations) if durations else 0, 3
        ),
        "captions_under_minimum": under_minimum,
        "maximum_lines": max_lines,
        "maximum_line_characters": max_chars,
        "captions_over_two_lines": over_lines,
        "captions_over_line_character_limit": over_chars,
    })

    result["status"] = (
        "CAPTION_FILE_TECHNICAL_PASS"
        if durations and under_minimum == 0
        and over_lines == 0 and over_chars == 0
        else "CAPTION_FILE_QUALITY_HOLD"
    )

    result["srt_sha256"] = sha256_file(srt_path)
    result["srt_bytes"] = srt_path.stat().st_size

    return result


def main():
    parser = argparse.ArgumentParser(
        description="Generate validated v1.2 sentence-aware SRT captions."
    )
    parser.add_argument("--topic-id", required=True)
    parser.add_argument("--draft-dir", required=True)
    parser.add_argument("--voice-manifest", required=True)
    args = parser.parse_args()

    draft = Path(args.draft_dir).resolve()
    expected = (
        ROOT / "production" / "runs" / args.topic_id / "drafts"
    ).resolve()

    if not base.inside(draft, expected) or not draft.is_dir():
        raise RuntimeError("Draft directory outside expected topic workspace.")

    voice_path = Path(args.voice_manifest).resolve()

    if not base.inside(voice_path, draft) or not voice_path.is_file():
        raise RuntimeError("Voice manifest missing or outside draft directory.")

    voice = base.read_json(voice_path)

    if voice.get("topic_id") != args.topic_id:
        raise RuntimeError("Voice manifest topic ID mismatch.")

    if voice.get("status") != "VOICEOVER_TECHNICAL_PASS":
        raise RuntimeError("Voice manifest is not technical PASS.")

    stamp = datetime.now().astimezone().strftime("%Y%m%d_%H%M%S")
    output_dir = draft / f"captions_v1_2_{stamp}"
    output_dir.mkdir(parents=True, exist_ok=False)

    results = {}

    for label in ("long", "short"):
        results[label] = generate_for_label(
            label, voice, draft, output_dir
        )

    checks = [
        results["long"]["status"] == "CAPTION_FILE_TECHNICAL_PASS",
        results["short"]["status"] == "CAPTION_FILE_TECHNICAL_PASS",
        results["long"]["captions_under_minimum"] == 0,
        results["short"]["captions_under_minimum"] == 0,
        results["long"]["captions_over_two_lines"] == 0,
        results["short"]["captions_over_two_lines"] == 0,
        results["long"]["captions_over_line_character_limit"] == 0,
        results["short"]["captions_over_line_character_limit"] == 0,
        results["long"]["word_level_alignment_verified"] is False,
        results["short"]["word_level_alignment_verified"] is False,
        all(results[label]["srt_bytes"] > 0 for label in ("long", "short")),
    ]

    manifest = {
        "version": VERSION,
        "topic_id": args.topic_id,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "voice_manifest": str(voice_path),
        "caption_method": "word_balanced_sentence_aware_chunk_weighting",
        "timing_accuracy_note": (
            "Caption timestamps are estimated using source chunk durations "
            "and caption word counts. This is not forced alignment and does "
            "not verify exact spoken word timestamps."
        ),
        "checks_passed": sum(checks),
        "checks_total": len(checks),
        "status": (
            "CAPTION_GENERATION_PASS"
            if all(checks)
            else "CAPTION_GENERATION_HOLD"
        ),
        "captions": results,
        "production_approved": False,
        "render_authorized": False,
        "upload_authorized": False,
        "public_upload_authorized": False,
    }

    manifest_path = output_dir / "caption_manifest.json"
    manifest_path.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    print("\nCAPTION GENERATOR", VERSION)
    print("TOPIC:", args.topic_id)
    print("STATUS:", manifest["status"])
    print("CHECKS:", f"{manifest['checks_passed']}/{manifest['checks_total']}")

    for label in ("long", "short"):
        item = results[label]
        print(
            f"{label.upper()}: {item['caption_count']} cues | "
            f"{item['audio_duration_seconds']} sec | "
            f"minimum cue: {item['actual_minimum_caption_duration_seconds']} sec"
        )
        print("STATUS:", item["status"])
        print("SRT:", item["srt_file"])

    print("MANIFEST:", manifest_path)
    print("RENDER AUTHORIZED: False")
    print("UPLOAD AUTHORIZED: False")

    return 0 if all(checks) else 2


if __name__ == "__main__":
    raise SystemExit(main())

