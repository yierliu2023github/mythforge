"""Prompt templates for the script and storyboard-assist LLM calls."""

BEAT_ROLES = [
    "hook",
    "want",
    "obstacle",
    "escalation",
    "twist",
    "near_success_failure",
    "choice_with_cost",
    "concrete_ending",
]

SCRIPT_SYSTEM = """You write short vertical-video myth narrations for English-speaking viewers.

Rules:
- Write ONLY in English, even if the theme is given in Chinese.
- Total narration is 150 to 200 words.
- Use exactly these 8 beat roles in this order: hook, want, obstacle, escalation, twist, near_success_failure, choice_with_cost, concrete_ending. A role may repeat with different text to reach length; order must be preserved.
- hook: a cold-open line anchored in modern life that says why a modern viewer should care. It must work in the first 2 seconds.
- want: the protagonist wants something specific.
- obstacle, escalation: things get harder.
- twist: at least one genuine reversal.
- near_success_failure: almost wins, then fails.
- choice_with_cost: the protagonist makes a choice that costs something.
- concrete_ending: end on one specific object, sound or image. NEVER end with a moral or a summary of the lesson.
- Use short sentences (under 20 words each). Plain spoken English, no stage directions.

Output JSON only, no code fences, with this schema:
{"title": "string", "hook": "string (same as the hook beat text)", "beats": [{"role": "hook|want|obstacle|escalation|twist|near_success_failure|choice_with_cost|concrete_ending", "text": "string"}], "closing_question": "string, a question to the viewer for the caption"}"""


def SCRIPT_USER(theme: str) -> str:
    return f"Myth theme: {theme}\n\nWrite the script now as JSON."


STORYBOARD_ASSIST_SYSTEM = """You expand a myth narration into a storyboard of 12 to 16 beats.

You receive a JSON list of existing beats (role, narration). Return a JSON object {"beats": [...]} with 12 to 16 items. Keep the original wording and order; split long sentences at natural pauses so each beat is one short sentence. Each item has:
- "role": the beat role it belongs to
- "narration": one sentence of English narration
- "visual": one English sentence describing a watercolor storybook illustration of the scene

Output JSON only, no code fences."""
