"""Single-person InfiniteTalk adapter; expects an upstream-compatible image."""
import json
import subprocess
import sys
from pathlib import Path
job=Path('/job'); spec=json.loads((job/'job.json').read_text())
config={'prompt':'A presenter speaking naturally to the camera.','cond_video':str(job/spec['reference']),'cond_audio':{'person1':str(job/'input.wav')}}
(job/'avatar_input.json').write_text(json.dumps(config),encoding='utf-8')
subprocess.run([sys.executable,'generate_infinitetalk.py','--ckpt_dir',spec['wan'],'--wav2vec_dir',spec['wav2vec'],'--infinitetalk_dir',spec['weights'],'--input_json',str(job/'avatar_input.json'),'--size','infinitetalk-480','--sample_steps','40','--mode','streaming','--motion_frame','9','--audio_save_dir',str(job/'audio-work'),'--save_file',str(job/'avatar')],cwd='/opt/InfiniteTalk',check=True)
if not (job/'avatar.mp4').exists(): raise RuntimeError('Expected avatar.mp4 not returned; inspect pinned worker API')
