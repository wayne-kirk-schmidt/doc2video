#!/usr/bin/env python3
"""Local, file-contract model harness. No remote inference or implicit training."""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def digest(path):
    with path.open('rb') as file:
        return hashlib.file_digest(file, 'sha256').hexdigest()


def safe_id(value):
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,79}', value):
        raise ValueError('IDs must be alphanumeric with optional hyphen/underscore')
    return value


def within(root, name, exists=True):
    if Path(name).is_absolute():
        raise ValueError('Use a path relative to its workspace')
    path = (root / name).resolve()
    if not path.is_relative_to(root.resolve()):
        raise ValueError('Path escapes workspace')
    if exists and not path.exists():
        raise ValueError(f'Missing asset: {name}')
    return path


def write(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False)+'\n', encoding='utf-8')


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def invoke(cmd, *, cwd=None):
    subprocess.run(cmd, cwd=cwd, check=True)


def wav_info(path):
    with wave.open(str(path), 'rb') as w:
        if not w.getnframes() or not w.getframerate():
            raise ValueError('Empty WAV')
        return {'duration_seconds': w.getnframes()/w.getframerate(), 'sample_rate': w.getframerate(), 'channels': w.getnchannels()}


def register(data, a):
    pid = safe_id(a.profile)
    if not a.authorized:
        raise ValueError('Explicit authorization is required for registration')
    ref = within(data, a.reference)
    text = within(data, a.transcript)
    wav_info(ref)
    if not text.read_text(encoding='utf-8').strip():
        raise ValueError('Empty reference transcript')
    profile = {'schema': 1, 'id': pid, 'consent': {'authorized': True, 'scope': a.scope}, 'reference': {'path': str(ref.relative_to(data)), 'sha256': digest(ref)}, 'transcript': {'path': str(text.relative_to(data)), 'sha256': digest(text)}}
    if a.image:
        img = within(data, a.image)
        if img.suffix.lower() not in {'.png','.jpg','.jpeg'}:
            raise ValueError('Avatar reference must be PNG or JPEG')
        profile['image'] = {'path': str(img.relative_to(data)), 'sha256': digest(img)}
    target = data/'profiles'/f'{pid}.json'
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        raise ValueError('Profile exists; use a new versioned profile ID')
    write(target, profile)
    return target


def profile_asset(data, profile, key):
    if not profile['consent']['authorized']:
        raise ValueError('Profile authorization revoked')
    item = profile[key]
    src = within(data, item['path'])
    if digest(src) != item['sha256']:
        raise ValueError('Reference hash changed; register a new profile')
    return src


def plan(engine, image, job, models, args, gpu=False, network=False):
    cmd = [engine, 'run', '--rm', '--cap-drop=all', '--security-opt=no-new-privileges', '--network='+('bridge' if network else 'none'), '-v', f'{job}:/job:Z', '-v', f'{models}:/models:ro,z', '-w', '/job']
    if engine == 'podman':
        cmd += ['--userns=keep-id']
        if gpu:
            cmd += ['--device', 'nvidia.com/gpu=all']
    else:
        cmd += ['--user', f'{os.getuid()}:{os.getgid()}']
        if gpu:
            cmd += ['--gpus', 'all']
    cmd += [image, *args]
    return cmd


def execute_job(data, models, a):
    spec = read(Path(a.manifest))
    op = spec['operation']
    jobid = safe_id(spec['id'])
    if op not in {'baseline', 'speak', 'align', 'avatar', 'train'}:
        raise ValueError('Unknown operation')
    job = data/'jobs'/jobid
    if job.exists():
        raise ValueError('Job ID already exists; use a new ID')
    # Validate/prepare everything before creating a job directory.
    files = {}
    args = []
    image = None
    gpu = bool(spec.get('gpu', True))
    options = dict(spec)
    if op == 'baseline':
        if not isinstance(spec.get('text'), str) or not spec['text'].strip():
            raise ValueError('Baseline requires text')
        cmd = ['ffmpeg','-v','error','-f','lavfi','-i','flite=textfile=text.txt:voice=slt','-ar','24000','-ac','1','output.wav']
    elif op in {'speak','train','avatar'}:
        p = read(data/'profiles'/f"{safe_id(spec['profile'])}.json")
        if op in {'speak','train'}:
            if 'voice' not in p['consent']['scope']:
                raise ValueError('Profile scope does not authorize voice use')
            files['ref.wav'] = profile_asset(data,p,'reference')
            files['ref.txt'] = profile_asset(data,p,'transcript')
            image='localhost/doc2video-qwen:0.1'
            options['model'] = '/models/'+str(within(models,spec['model']).relative_to(models))
            if op=='speak':
                if not isinstance(spec.get('text'), str) or not spec['text'].strip():
                    raise ValueError('Missing synthesis text')
                if spec.get('language') not in {'English','Japanese'}:
                    raise ValueError('Initial adapter supports English/Japanese job labels only')
                if spec.get('mode','clone') not in {'clone','checkpoint'}:
                    raise ValueError('Unknown Qwen synthesis mode')
                options['speaker']=safe_id(spec['profile'])
                args=['python','/opt/workers/qwen_worker.py','speak']
            else:
                image='localhost/doc2video-qwen-train:0.1'
                if not gpu:
                    raise ValueError('Training requires GPU')
                dataset = read(within(data,spec['dataset']))
                if not isinstance(dataset,list) or not dataset:
                    raise ValueError('Training dataset must be a nonempty JSON array')
                rows=[]
                for i, row in enumerate(dataset):
                    if row.get('split') != 'train' or not row.get('text','').strip():
                        raise ValueError('Training rows require split=train and exact text; exclude held-out records')
                    src=within(data,row['audio']); wav_info(src)
                    name=f'train-{i:04d}.wav'; files[name]=src
                    rows.append({'audio':'/job/'+name,'text':row['text'],'ref_audio':'/job/ref.wav'})
                options['rows']=rows
                options['tokenizer']='/models/'+str(within(models,spec['tokenizer']).relative_to(models))
                options['speaker']=safe_id(spec['profile'])
                args=['python','/opt/workers/qwen_worker.py','train']
        else:
            if 'avatar' not in p['consent']['scope']:
                raise ValueError('Profile scope does not authorize avatar use')
            if not gpu:
                raise ValueError('Avatar GPU worker requires GPU')
            files['reference'+profile_asset(data,p,'image').suffix.lower()]=profile_asset(data,p,'image')
            source=within(data,spec['audio']); wav_info(source); files['input.wav']=source
            options['reference']=next(k for k in files if k.startswith('reference'))
            for key in ('wan','wav2vec','weights'):
                options[key]='/models/'+str(within(models,spec[key]).relative_to(models))
            image='localhost/doc2video-avatar:0.1'; args=['python','/opt/workers/avatar_worker.py']
    else:
        source=within(data,spec['audio']); wav_info(source)
        files={'input.wav':source,'input.txt':within(data,spec['transcript'])}
        if not files['input.txt'].read_text(encoding='utf-8').strip():
            raise ValueError('Empty alignment transcript')
        if spec.get('language') not in {'en','ja'}:
            raise ValueError('Unsupported alignment language')
        gpu=False; image='localhost/doc2video-mfa:0.1'; args=['python','/opt/workers/mfa_worker.py']
    if op != 'baseline':
        cmd=plan(a.engine,image,job,models,args,gpu=gpu)
    if a.dry_run:
        print(json.dumps({'operation':op,'command':cmd,'staged_inputs':list(files),'output_directory':str(job)},indent=2)); return
    job.mkdir(parents=True, exist_ok=False, mode=0o700)
    result={'id':jobid,'operation':op,'status':'running','started_utc_epoch':time.time(),'inputs':{},'image':image}
    write(job/'result.json', result)
    try:
        for name, src in files.items():
            shutil.copy2(src,job/name); result['inputs'][name]=digest(job/name)
        write(job/'job.json', options)
        if op=='baseline':
            (job/'text.txt').write_text(spec['text'],encoding='utf-8')
        if op!='baseline':
            # Capture immutable local image ID and model location, without exposing identity assets to network.
            result['image_id']=subprocess.check_output([a.engine,'image','inspect','--format','{{.Id}}',image],text=True).strip()
        invoke(cmd,cwd=job)
        if op in {'baseline','speak'}:
            result['output']=wav_info(job/'output.wav'); result['output']['sha256']=digest(job/'output.wav')
        elif op=='align':
            artifacts=list((job/'aligned').rglob('*.TextGrid'))
            if not artifacts: raise ValueError('Alignment returned no TextGrid')
            result['artifacts']=[{'file':str(x.relative_to(job)),'sha256':digest(x)} for x in artifacts]
        elif op=='avatar':
            output=job/'avatar.mp4'
            if not output.is_file() or not output.stat().st_size: raise ValueError('No avatar MP4 produced')
            media=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_entries','format=duration:stream=codec_type','-of','json',str(output)],text=True))
            if not {'video','audio'} <= {x['codec_type'] for x in media['streams']}: raise ValueError('Avatar output must contain audio and video')
            result['output']={'sha256':digest(output),'bytes':output.stat().st_size,'duration_seconds':float(media['format']['duration'])}
        elif op=='train':
            checkpoints=list((job/'checkpoints').glob('checkpoint-*'))
            if not checkpoints: raise ValueError('No checkpoints generated')
            result['checkpoints']=[str(x.relative_to(job)) for x in checkpoints]
        result['status']='completed'
    except (Exception, KeyboardInterrupt) as exc:
        result['status']='failed'; result['error']=str(exc); raise
    finally:
        result['elapsed_seconds']=round(time.time()-result['started_utc_epoch'],3)
        write(job/'result.json',result)
    print(job/'result.json')


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data',type=Path,default=ROOT/'private')
    parser.add_argument('--models',type=Path,default=ROOT/'models')
    parser.add_argument('--engine',choices=['podman','docker'],default='podman')
    sub=parser.add_subparsers(dest='verb',required=True)
    sub.add_parser('doctor')
    r=sub.add_parser('register'); r.add_argument('profile'); r.add_argument('--reference',required=True); r.add_argument('--transcript',required=True); r.add_argument('--image'); r.add_argument('--authorized',action='store_true'); r.add_argument('--scope',nargs='+',choices=['voice','avatar'],default=['voice'])
    j=sub.add_parser('run'); j.add_argument('manifest'); j.add_argument('--dry-run',action='store_true')
    os.umask(0o077)
    a=parser.parse_args(argv); data=a.data.resolve(); models=a.models.resolve()
    try:
        if a.verb=='doctor':
            print(json.dumps({'python':sys.version.split()[0],'container_engine':shutil.which(a.engine),'ffmpeg':shutil.which('ffmpeg'),'ffprobe':shutil.which('ffprobe'),'nvidia_smi':shutil.which('nvidia-smi'),'data':str(data),'models':str(models)},indent=2))
        elif a.verb=='register': print(register(data,a))
        else: execute_job(data,models,a)
        return 0
    except (OSError,ValueError,KeyError,TypeError,subprocess.CalledProcessError,wave.Error) as exc:
        print('ERROR:',exc,file=sys.stderr); return 1

if __name__=='__main__': raise SystemExit(main())
