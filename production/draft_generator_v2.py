
from pathlib import Path
from datetime import datetime
import csv
import json
import re
import argparse

ROOT = Path(__file__).resolve().parent.parent
RUN_DIR = ROOT / "production/runs/E1irX9cDX8U"
WORKSPACE = ROOT / "data/research/youtube_universe_v33/research_workspace_v33/E1irX9cDX8U"
LANGUAGE = "American English"
TOPIC_TITLE = "Why Do We Overthink at Night?"

LONG_SECTIONS = [
    ('HOOK', """It is 11:30 at night. You have put your phone away, turned off the lights, and decided it is time to sleep. But your mind is still running. A conversation from earlier keeps replaying. Tomorrow's work is still unfinished. A decision you made weeks ago suddenly feels uncertain. You tell yourself you will think about it for five more minutes, but the same thought keeps returning. Many people casually call this overthinking. Psychology and sleep research look at the issue more carefully. The useful question is not simply why thoughts show up at night. It is what research actually tells us about repetitive worry and sleep problems, and where the evidence stops.""", ['C01', 'C02']),

    ('CONTEXT', """Thinking is not automatically a problem. Planning tomorrow's meeting, working through a decision, or identifying a practical next step can be useful. Repetitive negative thinking is a different pattern: the same concern returns again and again without necessarily producing new information or a solution. Worry often focuses on possible future problems. Rumination often involves repeatedly revisiting a past event, feeling, or experience. These ideas are related, but they are not interchangeable. Research may measure worry, rumination, or broader repetitive thinking in different ways. Treating all of them as one identical behavior can distort what a study found. In this video, we will keep those distinctions visible and avoid turning a specific research result into a universal explanation.""", ['C01', 'C02', 'C06']),

    ('STUDY ONE', """One primary study examined repetitive thinking and sleep impairment among people experiencing sleep problems. The research included two studies: the first had 139 participants, and the second had 64 participants. The researchers reported a consistent association between nighttime sleep-related worry and sleep impairment. There was an important qualification, though. In Study 1, trait rumination and trait worry were not associated with sleep impairment. That detail matters because the result does not show that everyone overthinks more at night than during the day. The participants were studied in a specific sleep-problem context, and the finding describes an association. It does not establish a universal rule or identify one fixed explanation for every person's sleep difficulty.""", ['C01']),

    ('STUDY TWO', """A separate study included 507 undergraduate students. Researchers examined bedtime repetitive negative thinking, perceived stress, and insomnia severity. They reported that bedtime repetitive negative thinking moderated the association between perceived stress and insomnia severity. The pattern differed depending on whether participants were above or below the study's insomnia threshold. The sample is important: these were undergraduate students, not a representative sample of every age group or background. The study describes a relationship among stress, bedtime repetitive thinking, and insomnia severity. An association alone cannot establish a cause-and-effect relationship between the factors. Stress, sleep difficulty, and repetitive thinking may be related, but this result does not establish a simple one-way causal explanation.""", ['C02']),

    ('ILLUSTRATIVE EXAMPLE', """Consider a hypothetical example. A manager sends Riya a short message at work: “Let's talk tomorrow.” She does not know what it means. That night, she starts running through possibilities. Did she make a mistake? Was her presentation weak? Is there an urgent problem? Riya is an illustrative character, not a participant in either study and not a documented case. The example simply shows how one uncertain event can become a repeating mental loop. A useful reflection question might be: “Is there a practical step I can take now, or am I repeating the same possibilities?” If an action is available, she could write it down and address it at an appropriate time. If no action is possible tonight, replaying the same scenario may not produce an answer. This is a reflection prompt, not a treatment or a guaranteed technique.""", ['C01', 'C02']),

    ('SLEEP AND EMOTION', """A separate systematic review and meta-analysis examined 154 studies, 1,338 effect sizes, and 5,717 participants on sleep and emotion. The researchers reported that experimental sleep loss was associated with reduced positive affect and increased anxiety symptoms. Findings for negative affect were mixed. These results need to stay within their proper boundaries. This research examined emotional effects of sleep loss; it did not examine whether sleep loss leads to nighttime overthinking. The topics may be related, but evidence answering one question should not be presented as a direct answer to another. Responsible research communication means describing what a study actually tested, retaining its limitations, and avoiding conclusions that go beyond its design.""", ['C04']),

    ('TREATMENT EVIDENCE', """For adults with chronic insomnia disorder, professional guidance can be important. The American Academy of Sleep Medicine gives a strong recommendation for multicomponent cognitive behavioral therapy for insomnia, commonly called CBT-I. Its guideline also makes a conditional recommendation against using sleep hygiene as a standalone treatment. That does not mean basic sleep habits are useless. It means chronic insomnia treatment should not be reduced to generic sleep tips alone. CBT-I is a structured treatment approach, and a qualified clinician can help determine whether it is appropriate for an individual. This video does not diagnose anyone or prescribe personal treatment. If sleep difficulty persists, affects daily functioning, or causes significant distress, discussing it with a healthcare professional is a sensible next step.""", ['C05']),

    ('WHAT CBT-I EVIDENCE SAYS', """A systematic review and meta-analysis of CBT-I examined 15 randomized controlled trials. The review reported moderate-to-large effects for worry, with Hedges' g estimates of approximately minus 0.41 to minus 0.71. The effect for rumination was smaller, approximately minus 0.13, and was not considered reliable. That difference should not be ignored. It would be inaccurate to see the worry result and conclude that CBT-I eliminates every form of repetitive thinking. The findings for worry and rumination were not equally strong. A careful summary is that CBT-I is a recommended treatment for chronic insomnia, and the review suggests benefits for worry; the evidence for reducing rumination was much less certain.""", ['C05', 'C06']),

    ('TAKEAWAY', """When thoughts keep returning at night, the first step does not have to be judging yourself. It can be noticing the pattern. Are you identifying a specific problem and a next action, or repeating the same negative possibilities without new information? If there is a practical step, you might write it down and return to it at a suitable time. If sleep problems continue, regularly disrupt your rest, or affect your daytime life, consider speaking with a qualified professional. Not every late-night thought is a disorder, and persistent sleep difficulty should not be dismissed as a lack of willpower. The research gives us a nuanced picture: sleep-related worry can be associated with impairment in some groups experiencing sleep problems, but the reason is not necessarily the same for everyone.""", ['C01', 'C02', 'C05'])
]

SHORT_SECTIONS = [
    ('HOOK', """Do your thoughts get louder the moment you get into bed? An old conversation, tomorrow's deadline, or one uncertain decision suddenly starts playing on repeat."""),
    ('EVIDENCE', """In two studies of people with sleep problems, nighttime sleep-related worry was consistently associated with sleep impairment. A separate study of 507 undergraduates linked bedtime repetitive negative thinking with the stress–insomnia relationship."""),
    ('QUALIFICATION', """These findings don't show that everyone overthinks more at night or that nighttime thinking produces insomnia. They describe associations in specific samples."""),
    ('TAKEAWAY', """Notice whether you are finding a next step or replaying the same concern. If sleep problems persist or affect daily life, consider speaking with a healthcare professional.""")
]

def read_csv(path):
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))

def word_count(text):
    return len(re.findall(r"\b[\w'-]+\b", text))

def completeness_gate_result(long_words, short_words):
    long_pass = 900 <= long_words <= 1200
    short_pass = 85 <= short_words <= 110
    return {
        "status": "PASS" if long_pass and short_pass else "NEEDS_REGENERATION",
        "long_status": "PASS" if long_pass else "NEEDS_REGENERATION",
        "short_status": "PASS" if short_pass else "NEEDS_REGENERATION",
        "word_count": long_words,
        "minimum_words": 900,
        "maximum_words": 1200,
        "short_word_count": short_words,
        "short_minimum_words": 85,
        "short_maximum_words": 110,
    }


def main(topic_id="E1irX9cDX8U"):
    if topic_id != "E1irX9cDX8U":
        raise ValueError(
            "This offline editorial template is pilot-specific and only supports E1irX9cDX8U. "
            "Use an explicitly authorized generation provider or create a reviewed topic template for other IDs."
        )
    from research_approval_guard_v1 import require_research_approval
    require_research_approval(topic_id)

    audit_path = RUN_DIR / "research_consistency_report.json"
    audit = json.loads(audit_path.read_text(encoding="utf-8"))

    if audit.get("overall_status") != "READY_FOR_CONTROLLED_DRAFT":
        raise RuntimeError("Research gate is not ready.")

    eligible = {
        x["claim_id"] for x in audit["claim_results"]
        if x["status"] == "ELIGIBLE_FOR_DRAFT"
    }
    held = {
        x["claim_id"] for x in audit["claim_results"]
        if x["status"] == "HOLD"
    }

    if "C03" not in held:
        raise RuntimeError("C03 hold status changed. Recheck research before drafting.")

    claims = {x["claim_id"]: x for x in read_csv(WORKSPACE / "claims.csv")}
    sources = {x["source_id"]: x for x in read_csv(WORKSPACE / "sources.csv")}
    evidence = read_csv(WORKSPACE / "evidence.csv")

    used = set()
    long_lines = [
        "# Long-form documentary script — controlled draft v2",
        "",
        f"Topic: {TOPIC_TITLE}",
        f"Language: {LANGUAGE}",
        "Status: DRAFT ONLY — NOT PRODUCTION APPROVED",
        "",
    ]

    for heading, narration, claim_ids in LONG_SECTIONS:
        if not set(claim_ids).issubset(eligible):
            raise RuntimeError(f"Ineligible claim used in section: {heading}")
        used.update(claim_ids)
        long_lines += [
            f"## {heading}", "", narration, "",
            f"Claim mapping: {', '.join(claim_ids)}", "",
        ]

    long_lines += [
        "## Draft notes", "",
        "- The Riya scenario is hypothetical, not a reported study case.",
        "- Study findings retain their stated populations and limitations.",
        "- Association is not described as causation.",
        "- C03 is excluded from factual narration.",
        "- This draft is not a substitute for independent fact review.",
        "",
    ]

    short_used = {"C01", "C02"}
    short_lines = [
        "# Short-form script — controlled draft v2", "",
        f"Topic: {TOPIC_TITLE}",
        "Status: DRAFT ONLY — NOT PRODUCTION APPROVED", "",
    ]

    for heading, narration in SHORT_SECTIONS:
        short_lines += [f"## {heading}", "", narration, ""]

    short_lines += [
        "Claim mapping: C01, C02", "",
        "## Draft notes", "",
        "- Short narration uses the same research limitations.",
        "- Not production approved.", "",
    ]

    timestamp = datetime.now().astimezone().strftime("%Y%m%d_%H%M%S_%f")
    out = RUN_DIR / "drafts" / timestamp
    out.mkdir(parents=True, exist_ok=False)

    long_text = "\n".join(long_lines)
    short_text = "\n".join(short_lines)

    (out / "long_video_script_draft.md").write_text(long_text, encoding="utf-8")
    (out / "short_video_script_draft.md").write_text(short_text, encoding="utf-8")

    used_all = sorted(used | short_used)
    refs = []

    for claim_id in used_all:
        for ev in evidence:
            if ev["claim_id"] != claim_id:
                continue
            src = sources.get(ev["source_id"])
            if src:
                refs.append({
                    "claim_id": claim_id,
                    "evidence_id": ev["evidence_id"],
                    "source_id": ev["source_id"],
                    "title": src["title"],
                    "url": src["url_or_doi"],
                    "source_review_note": src["notes"],
                    "evidence_note": ev["notes"],
                })

    long_directions = [
        "Cinematic dark bedroom at night with a glowing digital clock; visual metaphor for a restless mind, no identifiable person.",
        "Minimal editorial infographic distinguishing useful planning, future-oriented worry and past-focused rumination.",
        "Research-led data scene showing two study cohorts of 139 and 64 participants, with a clear association-not-causation label.",
        "Clean academic infographic for 507 undergraduate participants and a stress, bedtime thinking and insomnia relationship diagram.",
        "Illustrative split-screen of an unread work message and a person writing one actionable note; label as a hypothetical example.",
        "Evidence chart showing 154 studies, 1,338 effect sizes and 5,717 participants; distinguish positive affect, anxiety and mixed negative-affect results.",
        "Professional clinical information graphic about the AASM recommendation for multicomponent CBT-I in chronic insomnia.",
        "Careful comparison chart showing CBT-I worry effect estimates and the smaller, non-reliable rumination estimate.",
        "Calm sunrise bedroom scene with a short reflection prompt and a non-diagnostic professional-help reminder.",
    ]
    long_scenes = []
    for index, (heading, narration, claim_ids) in enumerate(LONG_SECTIONS, 1):
        long_scenes.append({
            "scene_id": f"L{index:02d}",
            "section": heading,
            "claim_ids": list(claim_ids),
            "visual_direction": long_directions[index - 1],
            "narration_excerpt": narration[:420],
        })

    short_directions = [
        "Vertical close-up of a digital bedside clock after midnight in a quiet bedroom.",
        "Vertical research infographic with study sample sizes 139, 64 and 507; keep association wording explicit.",
        "Vertical caution card: association is not proof of causation or a universal rule.",
        "Vertical calm end card with a professional-help reminder for persistent sleep problems.",
    ]
    short_scenes = []
    for index, (heading, narration) in enumerate(SHORT_SECTIONS, 1):
        claim_ids = (
            ["C01", "C02"] if heading in ("EVIDENCE", "QUALIFICATION")
            else []
        )
        short_scenes.append({
            "scene_id": f"S{index:02d}",
            "section": heading,
            "claim_ids": claim_ids,
            "visual_direction": short_directions[index - 1],
            "narration_excerpt": narration,
        })

    creative_package = {
        "topic_id": topic_id,
        "language": "en-US",
        "generator": "controlled_editorial_template_v2_offline",
        "long_video": {
            "title": f"{TOPIC_TITLE} | What Sleep Research Actually Says",
            "scenes": long_scenes,
            "thumbnail_concepts": [
                {
                    "concept": "3 AM Mind Loop",
                    "composition": "A dark bedroom with a bright 3:14 AM clock and a subtle thought-loop graphic; documentary infographic style.",
                },
                {
                    "concept": "Overthinking vs Evidence",
                    "composition": "Split composition: restless night scene on one side, clean research data card on the other.",
                },
            ],
        },
        "short_video": {
            "title": TOPIC_TITLE,
            "scenes": short_scenes,
        },
        "limitations": [
            "This is a pilot-specific, hand-authored offline editorial template, not a general-purpose AI script generator.",
            "Visual directions are converted into local procedural still graphics; no photorealistic AI image generation is performed.",
        ],
    }
    creative_path = out / "creative_package.json"
    creative_path.write_text(
        json.dumps(creative_package, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    long_words = word_count("\\n".join(x[1] for x in LONG_SECTIONS))
    short_words = word_count("\\n".join(x[1] for x in SHORT_SECTIONS))

    manifest = {
        "topic_id": topic_id,
        "language": "en-US",
        "created_at": datetime.now().astimezone().isoformat(),
        "generator": "controlled_editorial_template_v2_offline",
        "research_audit_status": audit["overall_status"],
        "creative_package": "creative_package.json",
        "eligible_claim_ids": sorted(eligible),
        "held_claim_ids": sorted(held),
        "long_script": {
            "file": "long_video_script_draft.md",
            "narration_words": long_words,
            "claim_ids": sorted(used),
            "completeness_gate": completeness_gate_result(long_words, short_words),
        },
        "short_script": {
            "file": "short_video_script_draft.md",
            "narration_words": word_count("\n".join(x[1] for x in SHORT_SECTIONS)),
            "claim_ids": sorted(short_used),
        },
        "references": refs,
        "safety": {
            "production_approved": False,
            "render_authorized": False,
            "upload_authorized": False,
            "public_upload_authorized": False,
        },
    }

    (out / "draft_manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    print("CONTROLLED SCRIPT DRAFTS V2 CREATED")
    print("=" * 55)
    print("Output:", out)
    print("Language: American English")
    print("Long narration words:", manifest["long_script"]["narration_words"])
    print("Long estimated minutes:", round(manifest["long_script"]["narration_words"] / 130, 2))
    print("Short narration words:", manifest["short_script"]["narration_words"])
    print("Short estimated seconds:", round(manifest["short_script"]["narration_words"] / 130 * 60))
    print("Long claims:", ", ".join(manifest["long_script"]["claim_ids"]))
    print("Short claims:", ", ".join(manifest["short_script"]["claim_ids"]))
    print("Held claims excluded:", ", ".join(sorted(held)))
    print("Creative package:", creative_path)
    print("Generation mode: OFFLINE PILOT TEMPLATE — NO API REQUEST")
    print("Production approval: NOT GRANTED")
    print("Upload authorization: NOT GRANTED")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Create the controlled offline script/creative draft for the approved pilot only."
    )
    parser.add_argument("--topic-id", default="E1irX9cDX8U")
    args = parser.parse_args()
    main(args.topic_id)
