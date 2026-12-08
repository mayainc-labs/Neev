"""Check the Hindi narration: Whisper writes down each sentence, and the script compares it with the text.
Run with a Python that has openai-whisper, for example Drumroll's: ~/Developer/drumroll/.venv/bin/python -I check-hi.py
A score under 0.75 means that the voice probably dropped, changed or repeated words: make that line again with SEED=n."""
import difflib
import json
import re
import sys
import warnings
from pathlib import Path

import whisper

warnings.filterwarnings("ignore")
here = Path(__file__).resolve().parent
parts = here / "work" / "voice-hi" / "parts"
jobs = json.loads((parts / "jobs.json").read_text())


def norm(s: str) -> str:
    s = re.sub(r"[़]", "", s)  # nukta: Whisper writes it or not
    s = re.sub(r"[^\w\s]", " ", s)
    return " ".join(s.split())


model = whisper.load_model("large-v3-turbo")
bad = 0
for job in jobs:
    key = job["key"]
    f = parts / f"{key}.wav"
    if not f.exists():
        continue
    heard = model.transcribe(str(f), language="hi", fp16=False)["text"]
    score = difflib.SequenceMatcher(None, norm(job["text"]), norm(heard)).ratio()
    mark = "  " if score >= 0.75 else "!!"
    bad += score < 0.75
    print(f"{mark} {score:.2f} {key}: {heard.strip()}")
print(f"{bad} sentence(s) under 0.75")
sys.exit(1 if bad else 0)
