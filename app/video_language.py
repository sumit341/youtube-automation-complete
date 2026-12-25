from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
PROFILE_FILE = ROOT / "config" / "language_profiles.yaml"
CHANNEL_FILE = ROOT / "config" / "channel.yaml"


class LanguageProfileError(ValueError):
    """Raised when a requested language profile is missing or invalid."""


def load_yaml(path: Path) -> dict:
    if not path.is_file():
        raise LanguageProfileError(f"Configuration file missing: {path}")

    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8-sig"))
    except yaml.YAMLError as exc:
        raise LanguageProfileError(f"Invalid YAML in {path}: {exc}") from exc

    if not isinstance(data, dict):
        raise LanguageProfileError(f"Expected a YAML mapping in {path}")

    return data


def load_profiles(path: Path = PROFILE_FILE) -> dict:
    data = load_yaml(path)
    profiles = data.get("profiles")

    if not isinstance(profiles, dict) or not profiles:
        raise LanguageProfileError("Language profile registry is empty or invalid.")

    for profile_id, profile in profiles.items():
        if not isinstance(profile_id, str) or not isinstance(profile, dict):
            raise LanguageProfileError("Invalid language profile entry.")

        required = (
            "display_name",
            "language_code",
            "locale",
            "script",
            "research_language",
            "research_region",
            "voice_provider",
            "voice_language",
            "voice_id",
            "readiness",
            "production_ready",
        )
        missing = [key for key in required if key not in profile]
        if missing:
            raise LanguageProfileError(
                f"Profile '{profile_id}' is missing: {', '.join(missing)}"
            )

        if not isinstance(profile["production_ready"], bool):
            raise LanguageProfileError(
                f"Profile '{profile_id}': production_ready must be boolean."
            )

    default_profile = data.get("default_profile")
    if default_profile not in profiles:
        raise LanguageProfileError(
            "default_profile must reference an existing language profile."
        )

    return data


def infer_channel_default(channel_config: dict, registry: dict) -> str:
    content = channel_config.get("content", {})
    explicit = content.get("default_language_profile")

    if explicit:
        return str(explicit)

    script_language = str(content.get("script_language", "")).lower()
    language = str(content.get("language", "")).lower()

    if "hinglish" in script_language or "hinglish" in language:
        return "hinglish"
    if "hindi" in language:
        return "hi"
    if "english" in language:
        return "en"

    return registry["default_profile"]


def resolve_video_language(
    channel_config: dict,
    requested_profile: str | None = None,
    video_manifest: dict | None = None,
    profile_file: Path = PROFILE_FILE,
) -> dict[str, Any]:
    registry = load_profiles(profile_file)
    profiles = registry["profiles"]

    manifest = video_manifest or {}
    manifest_profile = manifest.get("language_profile_id")

    if requested_profile:
        selected_id = requested_profile
        selection_source = "command_line"
    elif manifest_profile:
        selected_id = str(manifest_profile)
        selection_source = "video_manifest"
    else:
        selected_id = infer_channel_default(channel_config, registry)
        selection_source = "channel_default"

    if selected_id not in profiles:
        raise LanguageProfileError(
            f"Unsupported language profile '{selected_id}'. "
            f"Available profiles: {', '.join(sorted(profiles))}"
        )

    profile = profiles[selected_id]

    return {
        "profile_id": selected_id,
        "display_name": profile["display_name"],
        "language_code": profile["language_code"],
        "locale": profile["locale"],
        "script": profile["script"],
        "narration_style": profile.get("narration_style", ""),
        "research_language": profile["research_language"],
        "research_region": profile["research_region"],
        "voice_provider": profile["voice_provider"],
        "voice_language": profile["voice_language"],
        "voice_id": profile["voice_id"],
        "readiness": profile["readiness"],
        "production_ready": profile["production_ready"],
        "production_status": (
            "READY" if profile["production_ready"] else "HOLD_PROFILE_VALIDATION_REQUIRED"
        ),
        "selection_source": selection_source,
    }



def resolve_manifest_language(
    channel_config: dict,
    video_manifest: dict,
    requested_profile: str | None = None,
    profile_file: Path = PROFILE_FILE,
) -> dict[str, Any]:
    registry = load_profiles(profile_file)
    profiles = registry["profiles"]
    manifest = video_manifest or {}

    manifest_profile = manifest.get("language_profile_id")

    if manifest_profile:
        selected_id = str(manifest_profile)

        if requested_profile and requested_profile != selected_id:
            raise LanguageProfileError(
                "Requested language profile does not match draft manifest: "
                f"requested={requested_profile}, manifest={selected_id}"
            )

        if not manifest.get("locale") or not manifest.get("script"):
            raise LanguageProfileError(
                "Profile-based draft manifest must declare both locale and script."
            )

        selection_source = "video_manifest_profile"

    else:
        manifest_locale = manifest.get("locale") or manifest.get("language")

        if not isinstance(manifest_locale, str) or not manifest_locale.strip():
            raise LanguageProfileError(
                "Draft manifest has no language_profile_id or explicit locale. HOLD."
            )

        matches = [
            profile_id
            for profile_id, profile in profiles.items()
            if profile.get("locale") == manifest_locale.strip()
        ]

        if len(matches) != 1:
            raise LanguageProfileError(
                f"Manifest locale '{manifest_locale}' has no unique exact profile match."
            )

        selected_id = matches[0]

        if requested_profile and requested_profile != selected_id:
            raise LanguageProfileError(
                "Requested language profile conflicts with legacy manifest locale: "
                f"requested={requested_profile}, resolved={selected_id}"
            )

        selection_source = "legacy_exact_locale"

    if selected_id not in profiles:
        raise LanguageProfileError(
            f"Unsupported manifest language profile: {selected_id}"
        )

    result = resolve_video_language(
        channel_config,
        requested_profile=selected_id,
        video_manifest=manifest,
        profile_file=profile_file,
    )

    for field in ("language_code", "locale", "script"):
        declared = manifest.get(field)
        if declared is not None and declared != result[field]:
            raise LanguageProfileError(
                f"Draft manifest {field} mismatch: "
                f"manifest={declared}, profile={result[field]}"
            )

    result["selection_source"] = selection_source
    return result


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Inspect and resolve per-video language profiles."
    )
    parser.add_argument(
        "--profile",
        help="Select a profile ID, for example hi, hinglish or en.",
    )
    parser.add_argument(
        "--list",
        action="store_true",
        help="List configured language profiles.",
    )
    args = parser.parse_args()

    registry = load_profiles()

    if args.list:
        print("CONFIGURED LANGUAGE PROFILES")
        for profile_id, profile in sorted(registry["profiles"].items()):
            print(
                f"{profile_id}: {profile['display_name']} | "
                f"{profile['script']} | {profile['readiness']}"
            )
        return 0

    channel_config = load_yaml(CHANNEL_FILE)
    result = resolve_video_language(
        channel_config,
        requested_profile=args.profile,
    )

    print("VIDEO LANGUAGE SELECTION")
    for key, value in result.items():
        print(f"{key}: {value}")

    if not result["production_ready"]:
        print("\nPRODUCTION HOLD: profile is configured but not production-validated.")
        return 2

    return 0


if __name__ == "__main__":
    raise SystemExit(main())