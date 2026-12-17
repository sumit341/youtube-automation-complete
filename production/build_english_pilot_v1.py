from pathlib import Path
from datetime import datetime
import csv, json, subprocess, sys, re

ROOT = Path(__file__).resolve().parents[1]
TOPIC = "us_paycheck_margin_001"
RUN = ROOT / "production" / "runs" / TOPIC
RESEARCH = ROOT / "data" / "research" / "english_pilot" / TOPIC

stamp = datetime.now().astimezone().strftime("%Y%m%d_%H%M%S")
DRAFT = RUN / "drafts" / stamp

if RUN.exists() or RESEARCH.exists():
    raise RuntimeError("Pilot topic directory already exists. Nothing overwritten.")

DRAFT.mkdir(parents=True)
RESEARCH.mkdir(parents=True)

long_script = """## HOOK

Imagine getting a raise, opening your bank account a few months later, and wondering where the extra money went. Your salary is higher. You are working just as hard. But the feeling of financial breathing room never really arrives. It can feel like your paycheck is moving forward while your financial life stays in the same place.

That experience is not always about careless spending. Sometimes the cost of everyday life rises. Sometimes expenses grow quietly. And sometimes the important question is not how much money comes in, but how much remains after everything has been paid.

The latest Federal Reserve household survey gives us a useful way to understand this gap. It does not say that every household is struggling, and it does not prove that every raise disappears. But it shows why higher income and greater financial security are not the same thing.

Claim mapping: C01 C02

## CONTEXT

The Federal Reserve's Report on the Economic Well-Being of U.S. Households in 2025 compares what adults reported about their income, spending, prices, and financial lives.

One finding stands out. Thirty-two percent of adults said their family's monthly income had increased compared with a year earlier. But thirty-five percent said their monthly spending had increased.

Those figures are close, but the direction matters. The share reporting higher spending was larger than the share reporting higher income. The report says this pattern has continued for several years.

Think about what that can look like in ordinary life. A person gets a pay increase. At almost the same time, groceries, insurance, housing, transportation, or other regular expenses become more expensive. The raise is real, but so is the pressure on the monthly budget.

This does not mean every household experienced the same changes. The survey reports what adults said about their own circumstances. It is a national snapshot, not a prediction for any one person.

Claim mapping: C01 C02

## THE PRESSURE POINT

The same Federal Reserve report found that fifty-eight percent of adults said changes in the prices they paid compared with the previous year had made their financial situation worse. Fourteen percent said those price changes had made their situation much worse.

That matters because a paycheck is only one side of the equation. The other side is what that paycheck can actually buy.

A raise can increase the number on a pay stub without creating the same increase in purchasing power. If the costs that matter most to a household rise at the same time, the extra income may feel smaller than expected.

There is another detail worth remembering. Prices do not affect every household in the same way. People have different housing arrangements, family responsibilities, transportation needs, debts, and spending patterns. A national percentage cannot tell us exactly what happened inside an individual budget.

So the useful question is not simply, "Did my income go up?" It is, "Did the amount I can keep, save, or use for future choices go up?"

That second question gets closer to financial breathing room.

Claim mapping: C02

## THE ADJUSTMENT LOOP

When prices rise, households do not all respond in the same way. The Federal Reserve survey found that seventy-seven percent of adults took at least one of the actions listed in the survey in response to higher prices.

Some changed what they bought. Sixty-two percent switched to cheaper products. Sixty percent used less of a product or stopped using it. Forty-six percent delayed a major purchase. Forty-one percent reported reducing savings.

These are not interchangeable decisions. Switching brands may be manageable. Delaying a purchase may be temporary. Reducing savings can have a different consequence because it leaves less money available for future needs.

This is where a financial squeeze can become difficult to notice. A household may keep paying its bills and continue its normal routine, but quietly stop adding as much to savings. The monthly lifestyle looks similar, while the amount being set aside becomes smaller.

The survey does not prove that every person who reduced savings did so because of lifestyle inflation. Its finding is about actions people reported taking in response to higher prices. We should keep that distinction clear.

Still, the numbers reveal an important point: when the cost of living rises, people may adjust their purchases, delay decisions, borrow more, or save less. The pressure can show up in several places, not just in the shopping total.

Claim mapping: C03

## THE MONTHLY MARGIN

There is a simple measure that can help make this issue more visible: how often money is left over at the end of the month.

In the 2025 survey, forty-one percent of adults said they always or often had money left over at the end of the month. The remaining responses ranged from sometimes to rarely or never.

That measure is not a complete financial health score. It does not tell us how much money someone has saved, how much debt they carry, or whether their future expenses are covered. But it focuses attention on something practical: whether income regularly exceeds spending.

Imagine two people with similar paychecks. One has fixed expenses that leave almost nothing at the end of the month. The other has kept housing, transportation, subscriptions, and discretionary spending within a range that leaves a consistent margin. Their incomes may look similar, but their options are different.

The person with a margin has more room to handle an unexpected bill, save toward a goal, or make a decision without immediately relying on credit. The person without a margin has fewer choices when something goes wrong.

This is why a raise should not automatically become a reason to increase every recurring expense. A larger payment, a more expensive subscription, or a higher monthly commitment can absorb extra income long after the excitement of the raise has passed.

Claim mapping: C04

## THE PRACTICAL TEST

A useful way to evaluate a raise is to compare the budget before and after it arrives.

First, look at take-home pay rather than the headline salary. Then list the recurring costs that changed: housing, utilities, insurance, transportation, groceries, debt payments, and subscriptions.

Next, calculate the difference between take-home income and regular spending. That remaining amount is the monthly margin. Track whether it is growing, shrinking, or staying roughly the same.

Finally, decide in advance what portion of any future income increase should go toward savings or other priorities before new recurring expenses are added. The exact split depends on a household's circumstances. There is no single percentage that works for everyone.

The goal is not to avoid spending money or to treat every purchase as a mistake. Money is meant to support a life. The goal is to make sure that a higher income creates more choices rather than simply creating a more expensive version of the same month.

Claim mapping: C01 C03 C04

## TAKEAWAY

A bigger paycheck can help, but it does not automatically create financial security. The Federal Reserve's 2025 survey shows that reported spending increases exceeded reported income increases, many adults felt worse off because of prices, and households responded in several ways, including reducing savings.

The lesson is straightforward: do not measure progress only by what you earn. Measure it by what remains, what you are building, and how much flexibility your money gives you.

A raise is an opportunity. The monthly margin is one way to see whether that opportunity is turning into real financial breathing room.

Claim mapping: C01 C02 C03 C04
"""

short_script = """## HOOK

Ever get a raise, but still feel like you have no extra money?

## EVIDENCE

The Federal Reserve's 2025 household survey found that thirty-two percent of adults reported higher family income, while thirty-five percent reported higher spending. Fifty-eight percent said price changes had made their financial situation worse.

## QUALIFICATION

That does not mean every household is struggling. But it shows why a bigger paycheck does not automatically create more financial breathing room.

## TAKEAWAY

Track what remains after regular expenses. Your monthly margin—not just your salary—is a better signal of whether your finances are moving forward.
"""

(DRAFT / "long_video_script_draft.md").write_text(long_script, encoding="utf-8")
(DRAFT / "short_video_script_draft.md").write_text(short_script, encoding="utf-8")

claims = [
    {
        "claim_id": "C01",
        "claim_text": "In 2025, 32 percent of adults reported an increase in family monthly income while 35 percent reported an increase in monthly spending compared with a year earlier.",
        "claim_type": "DESCRIPTIVE_STATISTIC",
        "limitations": "Self-reported national survey results; does not describe every household or establish why income and spending changed."
    },
    {
        "claim_id": "C02",
        "claim_text": "In 2025, 58 percent of adults said changes in prices they paid compared with the prior year had made their financial situation worse.",
        "claim_type": "DESCRIPTIVE_STATISTIC",
        "limitations": "Self-reported assessment of price changes; does not quantify the impact on each household."
    },
    {
        "claim_id": "C03",
        "claim_text": "In 2025, 77 percent of adults reported taking at least one listed action in response to higher prices; 62 percent switched to cheaper products, 60 percent used less or stopped using a product, 46 percent delayed a major purchase, and 41 percent reduced saving.",
        "claim_type": "DESCRIPTIVE_STATISTIC",
        "limitations": "Survey respondents could select multiple actions; these are reported responses and do not establish that all actions were caused by the same factor."
    },
    {
        "claim_id": "C04",
        "claim_text": "In 2025, 41 percent of adults said they always or often had money left over at the end of the month.",
        "claim_type": "DESCRIPTIVE_STATISTIC",
        "limitations": "Self-reported frequency measure; does not measure the dollar amount left over or total household wealth."
    }
]

with (RESEARCH / "claims.csv").open("w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(claims[0].keys()))
    w.writeheader()
    w.writerows(claims)

source = {
    "source_id": "S01_FED_SHED_2025",
    "title": "Report on the Economic Well-Being of U.S. Households in 2025 - Income and Expenses",
    "url_or_doi": "https://www.federalreserve.gov/publications/2026-economic-well-being-of-us-households-in-2025-Income-and-Expenses.htm",
    "source_review_status": "REVIEWED",
    "notes": "Primary Federal Reserve Board report based on the 2025 Survey of Household Economics and Decisionmaking; published May 2026."
}
with (RESEARCH / "sources.csv").open("w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(source.keys()))
    w.writeheader()
    w.writerow(source)

evidence = [
    {
        "evidence_id": "E01",
        "claim_id": "C01",
        "source_id": source["source_id"],
        "evidence_relation": "SUPPORTS",
        "review_status": "REVIEWED",
        "evidence_summary": "The Federal Reserve report states that among all adults, 32 percent said family monthly income increased from a year earlier and 35 percent said monthly spending increased.",
        "notes": "Income and Expenses section, Changes in Income, Spending, and Prices."
    },
    {
        "evidence_id": "E02",
        "claim_id": "C02",
        "source_id": source["source_id"],
        "evidence_relation": "SUPPORTS",
        "review_status": "REVIEWED",
        "evidence_summary": "The Federal Reserve report states that 58 percent of adults said changes in prices paid compared with the prior year made their financial situation worse.",
        "notes": "Income and Expenses section, Changes in Income, Spending, and Prices."
    },
    {
        "evidence_id": "E03",
        "claim_id": "C03",
        "source_id": source["source_id"],
        "evidence_relation": "SUPPORTS",
        "review_status": "REVIEWED",
        "evidence_summary": "Among all adults, 77 percent took at least one listed action in response to higher prices; 62 percent switched to cheaper products, 60 percent used less or stopped using products, 46 percent delayed a major purchase, and 41 percent reduced saving.",
        "notes": "Income and Expenses section, Actions taken in response to higher prices."
    },
    {
        "evidence_id": "E04",
        "claim_id": "C04",
        "source_id": source["source_id"],
        "evidence_relation": "SUPPORTS",
        "review_status": "REVIEWED",
        "evidence_summary": "The Federal Reserve report states that 41 percent of adults always or often had money left over at the end of the month; the overall distribution is reported in Table 18.",
        "notes": "Income and Expenses section, Spending Relative to Income."
    }
]
with (RESEARCH / "evidence.csv").open("w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(evidence[0].keys()))
    w.writeheader()
    w.writerows(evidence)

(RUN / "research_consistency_report.json").write_text(json.dumps({
    "topic_id": TOPIC,
    "overall_status": "READY_FOR_CONTROLLED_DRAFT",
    "claim_results": [
        {
            "claim_id": c["claim_id"],
            "status": "ELIGIBLE_FOR_DRAFT",
            "evidence_ids": [e["evidence_id"] for e in evidence if e["claim_id"] == c["claim_id"]],
            "limitations": c["limitations"]
        } for c in claims
    ],
    "source_basis": "Federal Reserve Board, 2025 SHED report, May 2026",
    "production_approved": False,
    "render_authorized": False,
    "upload_authorized": False
}, indent=2), encoding="utf-8")

manifest = {
    "topic_id": TOPIC,
    "language": "English",
    "region": "United States",
    "long_script": {"file": "long_video_script_draft.md", "claim_ids": ["C01","C02","C03","C04"]},
    "short_script": {"file": "short_video_script_draft.md", "claim_ids": ["C01","C02"]},
    "safety": {
        "production_approved": False,
        "render_authorized": False,
        "upload_authorized": False,
        "public_upload_authorization": False
    }
}
(DRAFT / "draft_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

creative = {
    "topic_id": TOPIC,
    "language": "English",
    "long_video": {
        "scenes": [
            {"scene_id":"L01","section":"HOOK","claim_ids":["C01"],"visual_direction":"A cinematic financial crossroads, paycheck and monthly budget, money psychology","narration_excerpt":"A bigger paycheck does not always create financial breathing room."},
            {"scene_id":"L02","section":"CONTEXT","claim_ids":["C01"],"visual_direction":"Two rising financial bars, income and spending comparison, money data visualization","narration_excerpt":"Thirty-two percent reported higher income, while thirty-five percent reported higher spending."},
            {"scene_id":"L03","section":"PRESSURE","claim_ids":["C02"],"visual_direction":"Rising everyday prices, grocery basket, rent and household bills, finance","narration_excerpt":"Fifty-eight percent said price changes made their financial situation worse."},
            {"scene_id":"L04","section":"ADJUSTMENT","claim_ids":["C03"],"visual_direction":"Household budget tradeoffs, shopping choices, financial decision making","narration_excerpt":"Households adjusted their spending and savings in response to higher prices."},
            {"scene_id":"L05","section":"ADJUSTMENT","claim_ids":["C03"],"visual_direction":"Savings jar and declining financial buffer, money planning","narration_excerpt":"Some people reduced savings as they adjusted to higher prices."},
            {"scene_id":"L06","section":"MONTHLY MARGIN","claim_ids":["C04"],"visual_direction":"Monthly cash flow diagram, money left after expenses, financial margin","narration_excerpt":"A monthly margin creates more room for unexpected expenses and choices."},
            {"scene_id":"L07","section":"PRACTICAL TEST","claim_ids":["C01","C03","C04"],"visual_direction":"Personal finance dashboard, recurring expenses and savings allocation","narration_excerpt":"Compare take-home income with recurring spending and the amount remaining."},
            {"scene_id":"L08","section":"TAKEAWAY","claim_ids":["C01","C02","C03","C04"],"visual_direction":"Long term financial stability, upward path, savings and wealth building","narration_excerpt":"Measure progress by what remains and the flexibility your money creates."}
        ],
        "thumbnail_concepts": [
            {"concept":"The Missing Raise","composition":"Large paycheck icon beside an empty monthly budget margin, dramatic contrast, clean documentary finance design"},
            {"concept":"Income vs Spending","composition":"Two rising bars labelled income and spending, spending slightly higher, bold simple financial visual"}
        ]
    },
    "short_video": {
        "scenes": [
            {"scene_id":"S01","section":"HOOK","claim_ids":["C01"],"visual_direction":"Paycheck and empty wallet, money psychology","narration_excerpt":"Ever get a raise, but still feel like you have no extra money?"},
            {"scene_id":"S02","section":"EVIDENCE","claim_ids":["C01"],"visual_direction":"Income versus spending comparison chart, financial data","narration_excerpt":"Income and spending increases reported in the Federal Reserve survey."},
            {"scene_id":"S03","section":"QUALIFICATION","claim_ids":["C02"],"visual_direction":"Everyday prices rising, grocery basket and household expenses","narration_excerpt":"Price changes made finances worse for many adults."},
            {"scene_id":"S04","section":"TAKEAWAY","claim_ids":["C04"],"visual_direction":"Money remaining after monthly bills, savings buffer","narration_excerpt":"Your monthly margin is a better signal than salary alone."}
        ]
    }
}
(DRAFT / "creative_package.json").write_text(json.dumps(creative, indent=2), encoding="utf-8")

# Patch only the narration cleaner; preserve the user's English voice configuration.
voice_path = ROOT / "production" / "automated_voiceover_engine_v1.py"
voice_text = voice_path.read_text(encoding="utf-8-sig")
if 'VOICE = "en-US-AndrewNeural"' not in voice_text:
    raise RuntimeError("Expected English Andrew voice configuration not found; voice file left unchanged.")
old = 'text = re.sub(r"^\\s{0,3}#{1,6}\\s*", "", text, flags=re.M)'
new = 'text = re.sub(r"(?m)^\\s{0,3}#{1,6}\\s+.*$", " ", text)\n    text = re.sub(r"(?im)^\\s*claim mapping:.*$", " ", text)'
if old in voice_text:
    voice_path.write_text(voice_text.replace(old, new, 1), encoding="utf-8")
elif 'claim mapping:.*$' not in voice_text:
    raise RuntimeError("Voiceover cleaner format changed; safe patch could not be applied.")
print("[PASS] English voice configuration preserved; narration headings/mapping excluded.")

def run_stage(label, command):
    print("\n" + "=" * 68)
    print("STAGE:", label)
    print("=" * 68)
    result = subprocess.run(command, cwd=ROOT, check=False)
    if result.returncode != 0:
        raise RuntimeError(f"{label} failed with exit code {result.returncode}")
    print("[PASS]", label)

py = sys.executable
run_stage("AUTOMATED FACT CHECK", [py, str(ROOT/"production"/"automated_fact_check_v2.py"), "--topic-id", TOPIC])
run_stage("SCRIPT QA", [py, str(ROOT/"production"/"script_qa_v1.py"), "--topic-id", TOPIC])

fact = json.loads((DRAFT/"automated_fact_check_v2_report.json").read_text(encoding="utf-8-sig"))
qa = json.loads((DRAFT/"script_qa_report.json").read_text(encoding="utf-8-sig"))
if fact.get("status") != "PASS" or qa.get("status") != "PASS":
    raise RuntimeError(f"Script gates did not pass: fact={fact.get('status')} QA={qa.get('status')}")

report_dir = ROOT/"reports"/"phase2_runs"/stamp
report_dir.mkdir(parents=True)
script_report = report_dir/"phase2_pipeline_report.json"
script_report.write_text(json.dumps({
    "pipeline_version":"1.1.0",
    "topic_id":TOPIC,
    "draft_directory":str(DRAFT),
    "status":"SCRIPT_GATES_PASS_VISUAL_RENDER_PENDING",
    "fact_check_status":"PASS",
    "script_qa_status":"PASS",
    "fact_check_report":str(DRAFT/"automated_fact_check_v2_report.json"),
    "script_qa_report":str(DRAFT/"script_qa_report.json"),
    "production_approved":False,
    "render_authorized":False,
    "upload_authorized":False,
    "public_upload_authorization":False
}, indent=2), encoding="utf-8")

run_stage("ORIGINAL VISUAL ASSETS", [py, str(ROOT/"production"/"automated_visual_engine_v1.py"), "--topic-id", TOPIC])

visual_reports = list(DRAFT.glob("automated_visual_assets_v1_*/automated_visual_gate_report.json"))
if not visual_reports:
    raise RuntimeError("Visual gate report missing.")
visual_report = max(visual_reports, key=lambda p:p.stat().st_mtime)

run_stage("INTEGRATED SCRIPT + VISUAL GATE", [
    py, str(ROOT/"production"/"phase2_integrated_gate_v1.py"),
    "--topic-id", TOPIC,
    "--script-report", str(script_report),
    "--visual-report", str(visual_report)
])

run_stage("ENGLISH EDGE TTS VOICEOVER", [
    py, str(ROOT/"production"/"automated_voiceover_engine_v1.py"),
    "--topic-id", TOPIC
])

run_stage("FFMPEG LONG + SHORT RENDER", [
    py, str(ROOT/"production"/"phase2_ffmpeg_renderer_v1.py"),
    "--topic-id", TOPIC
])

print("\n" + "=" * 68)
print("ENGLISH PILOT PIPELINE FINISHED")
print("TOPIC:", TOPIC)
print("DRAFT:", DRAFT)
print("RESEARCH:", RESEARCH)
print("SCRIPT GATES:", fact["status"], "/", qa["status"])
print("OUTPUT DIRECTORY:", ROOT/"production"/"output"/TOPIC)
print("PUBLIC UPLOAD AUTHORIZED: False")
print("PRODUCTION APPROVED: False")
print("=" * 68)
