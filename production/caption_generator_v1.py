from __future__ import annotations

import argparse
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERSION = "1.0.0"


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def inside(path: Path, parent: Path) -> bool:
    try:
        path.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def clean_markdown(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"```.*?```", " ", text, flags=re.S)
    text = re.sub(r"!\[.*?\]\(.*?\)", " ", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"(?m)^\s{0,3}#{1,6}\s+.*$", " ", text)
    text = re.sub(r"(?im)^\s*claim mapping:.*$", " ", text)
    text = re.sub(r"^\s*[-*_]{3,}\s*$", " ", text, flags=re.M)
    text = re.sub(r"^\s*[-*+]\s+", "", text, flags=re.M)
    text = re.sub(r"^\s*\d+[.)]\s+", "", text, flags=re.M)
    text = re.sub(r"^\s*>\s?", "", text, flags=re.M)
    text = re.sub(r"[*_`~]", "", text)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def extract_narration(text: str) -> str:
    output = []
    current_heading = None
    body = []

    def flush():
        if current_heading and current_heading.upper() != "DRAFT NOTES":
            output.extend(body)

    for line in text.replace("\r\n", "\n").replace("\r", "\n").splitlines():
        stripped = line.strip()
        if stripped.startswith("## "):
            flush()
            current_heading = stripped[3:].strip()
            body = []
            continue
        if current_heading is None or current_heading.upper() == "DRAFT NOTES":
            continue
        if stripped.lower().startswith("claim mapping:"):
            continue
        body.append(line)

    flush()
    return clean_markdown("\n".join(output))


def word_count(text: str) -> int:
    return len(re.findall(r"\b[\w'-]+\b", text, flags=re.UNICODE))


def wrap_caption(text: str, max_chars: int = 42) -> list[str]:
    words = text.split()
    lines = []
    current = ""

    for word in words:
        candidate = f"{current} {word}".strip()
        if current and len(candidate) > max_chars:
            lines.append(current)
            current = word
        else:
            current = candidate

    if current:
        lines.append(current)

    return lines


def sentence_units(text: str) -> list[str]:
    # Keep punctuation attached to the sentence.
    parts = re.split(r"(?<=[.!?])\s+", text.strip())
    return [part.strip() for part in parts if part.strip()]


def make_caption_cues(text: str) -> list[dict]:
    cues = []

    for sentence in sentence_units(text):
        lines = wrap_caption(sentence)
        for index in range(0, len(lines), 2):
            display = "\n".join(lines[index:index + 2]).strip()
            if display:
                cues.append({
                    "text": display,
                    "words": word_count(display.replace("\n", " "))
                })

    return cues


def srt_timestamp(seconds: float) -> str:
    total_ms = max(0, round(seconds * 1000))
    hours, remainder = divmod(total_ms, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    secs, millis = divmod(remainder, 1000)
    return f"{hours:02}:{minutes:02}:{secs:02},{millis:03}"


def build_srt(narration: str, chunk_records: list[dict],
              total_duration: float) -> tuple[str, dict]:
    if not chunk_records:
        raise RuntimeError("No voiceover chunks found.")

    character_counts = [int(item["characters"]) for item in chunk_records]
    if any(count <= 0 for count in character_counts):
        raise RuntimeError("Invalid chunk character count.")

    if sum(character_counts) != len(narration):
        raise RuntimeError(
            "Chunk character counts do not match extracted narration length."
        )

    chunks = []
    cursor = 0
    for count in character_counts:
        chunks.append(narration[cursor:cursor + count])
        cursor += count

    if "".join(chunks) != narration:
        raise RuntimeError("Narration reconstruction integrity check failed.")

    duration_sum = sum(float(item["duration_seconds"]) for item in chunk_records)
    if abs(duration_sum - total_duration) > 1.25:
        raise RuntimeError(
            f"Chunk duration sum differs from final audio: "
            f"{duration_sum:.3f}s vs {total_duration:.3f}s"
        )

    entries = []
    global_offset = 0.0
    cue_number = 1

    for chunk_index, (chunk_text, record) in enumerate(
        zip(chunks, chunk_records), start=1
    ):
        chunk_duration = float(record["duration_seconds"])
        cues = make_caption_cues(chunk_text)

        if not cues:
            raise RuntimeError(f"Chunk {chunk_index} produced no captions.")

        weights = [max(1, cue["words"]) for cue in cues]
        weight_sum = sum(weights)
        elapsed = 0.0

        for cue, weight in zip(cues, weights):
            cue_duration = chunk_duration * weight / weight_sum
            start = global_offset + elapsed
            elapsed += cue_duration
            end = global_offset + elapsed

            entries.append({
                "index": cue_number,
                "start": start,
                "end": end,
                "text": cue["text"],
                "words": cue["words"],
                "chunk_index": chunk_index,
            })
            cue_number += 1

        global_offset += chunk_duration

    blocks = []
    for cue in entries:
        blocks.append(
            f"{cue['index']}\n"
            f"{srt_timestamp(cue['start'])} --> "
            f"{srt_timestamp(cue['end'])}\n"
            f"{cue['text']}"
        )

    srt_text = "\n\n".join(blocks) + "\n"

    if not entries or entries[0]["start"] != 0:
        raise RuntimeError("Caption timeline does not start at zero.")

    if abs(entries[-1]["end"] - duration_sum) > 0.02:
        raise RuntimeError("Caption timeline does not cover the complete chunks.")

    stats = {
        "caption_count": len(entries),
        "chunk_count": len(chunk_records),
        "chunk_duration_sum_seconds": round(duration_sum, 3),
        "caption_timeline_end_seconds": round(entries[-1]["end"], 3),
        "word_count_in_captions": sum(item["words"] for item in entries),
        "timing_method": "ESTIMATED_CHUNK_WEIGHTED",
        "word_level_alignment_verified": False,
    }
    return srt_text, stats


def resolve_audio_record(voice: dict, label: str, draft: Path) -> tuple[dict, Path]:
    record = (voice.get("audio") or {}).get(label)
    if not record:
        raise RuntimeError(f"{label} audio record missing from voice manifest.")

    audio = Path(record.get("file", "")).resolve()
    if not inside(audio, draft) or not audio.is_file():
        raise RuntimeError(f"{label} audio missing or outside draft directory.")

    if sha256_file(audio) != record.get("sha256"):
        raise RuntimeError(f"{label} final audio SHA-256 mismatch.")

    if record.get("technical_status") != "PASS":
        raise RuntimeError(f"{label} audio technical status is not PASS.")

    if record.get("duration_status") != "PASS":
        raise RuntimeError(f"{label} audio duration status is not PASS.")

    return record, audio


def generate_for_label(label: str, voice: dict, draft: Path,
                       output_dir: Path) -> dict:
    record, audio = resolve_audio_record(voice, label, draft)

    source = Path(record.get("source_script", "")).resolve()
    if not inside(source, draft) or not source.is_file():
        raise RuntimeError(f"{label} source script missing or outside draft.")

    if sha256_file(source) != record.get("source_script_sha256"):
        raise RuntimeError(f"{label} source script SHA-256 mismatch.")

    raw_script = source.read_text(encoding="utf-8-sig")
    narration = extract_narration(raw_script)

    if not narration or word_count(narration) < 20:
        raise RuntimeError(f"{label} extracted narration is empty or too short.")

    chunks = record.get("chunks") or []
    if len(chunks) != int(record.get("chunk_count", -1)):
        raise RuntimeError(f"{label} chunk count mismatch.")

    for index, chunk in enumerate(chunks, start=1):
        chunk_file = Path(chunk.get("file", "")).resolve()
        if not inside(chunk_file, draft) or not chunk_file.is_file():
            raise RuntimeError(f"{label} chunk {index} file missing or unsafe.")
        if sha256_file(chunk_file) != chunk.get("sha256"):
            raise RuntimeError(f"{label} chunk {index} SHA-256 mismatch.")
        if chunk.get("technical_status") != "PASS":
            raise RuntimeError(f"{label} chunk {index} is not technical PASS.")

    srt, stats = build_srt(
        narration,
        chunks,
        float(record["duration_seconds"]),
    )

    srt_path = output_dir / f"{label}_captions.srt"
    srt_path.write_text(srt, encoding="utf-8")

    return {
        "source_script": str(source),
        "source_script_sha256": record["source_script_sha256"],
        "audio_file": str(audio),
        "audio_sha256": record["sha256"],
        "audio_duration_seconds": float(record["duration_seconds"]),
        "narration_word_count": word_count(narration),
        "narration_characters": len(narration),
        "srt_file": str(srt_path),
        "srt_sha256": sha256_file(srt_path),
        "srt_bytes": srt_path.stat().st_size,
        "status": "CAPTION_FILE_TECHNICAL_PASS",
        **stats,
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Generate chunk-duration-weighted SRT captions."
    )
    parser.add_argument("--topic-id", required=True)
    parser.add_argument("--draft-dir", required=True)
    parser.add_argument("--voice-manifest", required=True)
    args = parser.parse_args()

    draft = Path(args.draft_dir).resolve()
    expected = (ROOT / "production" / "runs" / args.topic_id / "drafts").resolve()

    if not inside(draft, expected) or not draft.is_dir():
        raise RuntimeError("Draft directory is outside the expected topic workspace.")

    voice_path = Path(args.voice_manifest).resolve()
    if not inside(voice_path, draft) or not voice_path.is_file():
        raise RuntimeError("Voice manifest is missing or outside draft directory.")

    voice = read_json(voice_path)

    if voice.get("topic_id") != args.topic_id:
        raise RuntimeError("Voice manifest topic ID mismatch.")
    if voice.get("status") != "VOICEOVER_TECHNICAL_PASS":
        raise RuntimeError("Voice manifest is not VOICEOVER_TECHNICAL_PASS.")

    stamp = datetime.now().astimezone().strftime("%Y%m%d_%H%M%S")
    output_dir = draft / f"captions_v1_{stamp}"
    output_dir.mkdir(parents=True, exist_ok=False)

    results = {}
    for label in ("long", "short"):
        results[label] = generate_for_label(
            label, voice, draft, output_dir
        )

    checks = [
        results["long"]["status"] == "CAPTION_FILE_TECHNICAL_PASS",
        results["short"]["status"] == "CAPTION_FILE_TECHNICAL_PASS",
        results["long"]["word_level_alignment_verified"] is False,
        results["short"]["word_level_alignment_verified"] is False,
        all(results[label]["srt_bytes"] > 0 for label in ("long", "short")),
    ]

    manifest = {
        "version": VERSION,
        "topic_id": args.topic_id,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "voice_manifest": str(voice_path),
        "caption_method": "sentence_units_with_chunk_duration_weighting",
        "timing_accuracy_note": (
            "Estimated timing based on exact source chunk character boundaries, "
            "chunk durations and text word weights. This is not forced alignment "
            "and does not verify exact spoken word timestamps."
        ),
        "checks_passed": sum(checks),
        "checks_total": len(checks),
        "status": "CAPTION_GENERATION_PASS" if all(checks) else "CAPTION_GENERATION_HOLD",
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
            f"{item['timing_method']}"
        )
        print("SRT:", item["srt_file"])
    print("MANIFEST:", manifest_path)
    print("RENDER AUTHORIZED: False")
    print("UPLOAD AUTHORIZED: False")

    return 0 if all(checks) else 2


if __name__ == "__main__":
    raise SystemExit(main())
