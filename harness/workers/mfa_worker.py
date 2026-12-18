"""Align known transcript to WAV; retain time-aligned TextGrid."""
import json
import shutil
import subprocess
from pathlib import Path
job=Path('/job'); spec=json.loads((job/'job.json').read_text())
corpus=job/'corpus'; corpus.mkdir()
for suffix in ('wav','txt'): shutil.copyfile(job/f'input.{suffix}',corpus/f'utterance.{suffix}')
# Model archives must be provisioned explicitly and mounted read-only.
lang=spec['language']; base=Path('/models/mfa')
dictionary=base/('english_us_mfa.dict' if lang=='en' else 'japanese_mfa.dict')
acoustic=base/('english_mfa.zip' if lang=='en' else 'japanese_mfa.zip')
for p in (dictionary,acoustic):
    if not p.is_file(): raise RuntimeError(f'Missing MFA artifact {p}')
subprocess.run(['mfa','align',str(corpus),str(dictionary),str(acoustic),str(job/'aligned'),'--clean'],check=True)
