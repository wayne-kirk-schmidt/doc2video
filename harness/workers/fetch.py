"""Explicit online provisioning on the host; resolve immutable HF revision."""
import argparse
import json
from pathlib import Path
from huggingface_hub import HfApi,snapshot_download
p=argparse.ArgumentParser(); p.add_argument('repo'); p.add_argument('destination',type=Path); p.add_argument('--revision',default='main'); a=p.parse_args()
if a.destination.exists(): raise SystemExit('Destination already exists; use new versioned directory')
sha=HfApi().model_info(a.repo,revision=a.revision).sha
snapshot_download(repo_id=a.repo,revision=sha,local_dir=a.destination)
(a.destination/'provenance.json').write_text(json.dumps({'repository':a.repo,'revision':sha},indent=2)+'\n')
print(sha)
