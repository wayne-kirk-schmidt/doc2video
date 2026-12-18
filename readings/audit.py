"""Validate reading packs and optionally transcribe prompts with eSpeak NG."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import unicodedata

ROOT = Path(__file__).resolve().parent


def audit(phonemizer=None):
    catalog = json.loads((ROOT / "catalog.json").read_text(encoding="utf-8"))
    streams = catalog["languages"]
    required = {"en", "ja", "de", "ru", "es", "fr", "zh", "da", "ko"}
    if streams.keys() != required:
        raise ValueError(f"Unexpected language set: {list(streams)}")
    entries = {}
    for code, pack in streams.items():
        rows = pack["lines"]
        ids = [row["id"] for row in rows]
        if ids != [f"{code}-{number:02}" for number in range(1, len(rows) + 1)]:
            raise ValueError(f"Invalid or duplicated IDs: {code}")
        for role in ("reference", "holdout"):
            selected = [row for row in rows if row["role"] == role]
            expected = "\n".join(row["text"] for row in selected) + "\n"
            if not selected or (ROOT / code / f"{role}.txt").read_text(encoding="utf-8") != expected:
                raise ValueError(f"Invalid {role} transcript: {code}")
        if len({row["text"] for row in rows}) != len(rows):
            raise ValueError(f"Duplicated utterance: {code}")
        evidence = []
        for row in rows:
            normalized = unicodedata.normalize("NFC", row["text"]).casefold()
            missing = [token for token in row["anchors"]
                       if unicodedata.normalize("NFC", token).casefold() not in normalized]
            if missing or not row["anchors"] or not row["target"]:
                raise ValueError(f"Invalid anchors for {row['id']}: {missing}")
            entry = {"id": row["id"], "role": row["role"], "target": row["target"],
                     "text_anchors_present": row["anchors"]}
            if phonemizer:
                result = subprocess.run(
                    [phonemizer, "-q", "-b", "1", "--ipa", "-v", pack["espeak_voice"], "--stdin"],
                    input=row["text"], text=True, encoding="utf-8", capture_output=True, check=True,
                )
                entry["machine_ipa"] = result.stdout.strip()
                if not entry["machine_ipa"]:
                    raise ValueError(f"Empty machine IPA for {row['id']}")
            evidence.append(entry)
        entries[code] = evidence
    return {"schema": "doc2video.reading-audit/1",
            "phonemizer": subprocess.check_output([phonemizer, "--version"], text=True).strip()
            if phonemizer else None,
            "scope": "Text anchors and optional G2P estimates. No recorded-speech or exhaustive inventory validation.",
            "languages": entries}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--espeak", action="store_true", help="include local eSpeak NG estimates")
    parser.add_argument("-o", "--output", type=Path)
    args = parser.parse_args()
    exe = shutil.which("espeak-ng") if args.espeak else None
    if args.espeak and exe is None:
        parser.error("Install eSpeak NG first, then check support using espeak-ng --voices")
    try:
        report = audit(exe)
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                                   encoding="utf-8")
        for code, rows in report["languages"].items():
            print(f"{code}: {len(rows)} prompts verified")
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"ERROR: {error}\n")
