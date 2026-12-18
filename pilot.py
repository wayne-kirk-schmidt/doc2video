#!/usr/bin/env python3
"""The Doc2Video pilot: capture, prepare, narrate, animate, compose."""
from __future__ import annotations
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT/'foundation'))
from doc2video.core import compile_presentation, save_json, validate
from doc2video.render import render_html, render_video


def check(args, cwd=None):
    return subprocess.run([str(x) for x in args], cwd=cwd, check=True, capture_output=True, text=True).stdout


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def probe(path):
    return json.loads(check(['ffprobe','-v','error','-show_streams','-show_format','-of','json',path]))


def fresh(path):
    path.mkdir(parents=True, exist_ok=False, mode=0o700)
    return path


def capture(movie, transcript, folder, at):
    meta=probe(movie)
    streams={s['codec_type']:s for s in meta['streams']}
    if not {'audio','video'} <= streams.keys(): raise ValueError('Capture requires both camera and microphone streams')
    length=float(meta['format']['duration'])
    if not 0<=at<length: raise ValueError('Portrait timestamp outside recording')
    text=transcript.read_text(encoding='utf-8').strip()
    if not text: raise ValueError('Empty reference transcript')
    fresh(folder)
    raw=folder/('original'+movie.suffix.lower()); shutil.copy2(movie,raw)
    wav=folder/'audio.wav'; vid=folder/'video.mp4'; portrait=folder/'portrait.jpg'
    check(['ffmpeg','-v','error','-i',raw,'-map','0:a:0','-ac','1','-ar','24000','-c:a','pcm_s16le',wav])
    # Retain the original timestamps in manifest; presentation video is a derived proxy.
    check(['ffmpeg','-v','error','-i',raw,'-map','0:v:0','-map','0:a:0','-c:v','libx264','-preset','fast','-pix_fmt','yuv420p','-c:a','aac','-movflags','+faststart',vid])
    check(['ffmpeg','-v','error','-ss',str(at),'-i',raw,'-frames:v','1','-q:v','2',portrait])
    if not portrait.is_file(): raise ValueError('No portrait extracted; choose an earlier timestamp')
    (folder/'transcript.txt').write_text(text+'\n',encoding='utf-8')
    save_json(folder/'mapping.json',{'schema':'pilot-capture-0.1','status':'reference-assets-extracted; phonetic and facial alignment not yet run','duration_seconds':length,'source_audio_start':streams['audio'].get('start_time'),'source_video_start':streams['video'].get('start_time'),'source_video_rate':streams['video'].get('avg_frame_rate'),'portrait_seconds':at,'audio_duration_seconds':float(probe(wav)['format']['duration']),'files':{p.name:sha(p) for p in (raw,wav,vid,portrait,folder/'transcript.txt')},'note':'Original recording retained. Extracted WAV begins at the first decoded audio sample; proxy/video timebases may differ. Do not assume a phoneme-to-frame map without inspecting alignment.'})
    return folder/'mapping.json'


def prepare(source, out):
    pir=compile_presentation(source,max_words=38)
    validate(pir); fresh(out)
    headings=[b for b in pir['source']['blocks'] if b['heading']]
    sections=[]
    for b in headings:
        ids=[s['id'] for s in pir['segments'] if b['id'] in s['sources']]
        sections.append({'title':b['text'],'first_scene':ids[0],'source':b['locator']})
    if not sections:
        sections=[{'title':f"Part {i+1}: {' '.join(s['narration'].split()[:6])}",'first_scene':s['id'],'source':s['sources'][0]} for i,s in enumerate(pir['segments'])]
    save_json(out/'outline.json',{'title':pir['title'],'sections':sections,'method':'source headings; fallback extractive labels, not an LLM-generated outline'})
    (out/'table-of-contents.md').write_text('# '+pir['title']+'\n\n'+'\n'.join(f"{i+1}. {s['title']} — {s['first_scene']}" for i,s in enumerate(sections))+'\n',encoding='utf-8')
    save_json(out/'presentation.pir.json',pir); render_html(pir,out/'presentation.html')
    (out/'narration.txt').write_text('\n\n'.join(f"[{s['id']}]\n{s['narration']}" for s in pir['segments'])+'\n',encoding='utf-8')
    return pir


def baseline_audio(text, out):
    out=out.resolve(); txt=out.with_suffix('.txt'); txt.write_text(text,encoding='utf-8')
    if 'flite' in check(['ffmpeg','-hide_banner','-filters']):
        check(['ffmpeg','-v','error','-f','lavfi','-i',f'flite=textfile={txt.name}:voice=slt','-ar','24000','-ac','1',out.name],cwd=out.parent)
    elif sys.platform=='darwin' and shutil.which('say'):
        aiff=out.with_suffix('.aiff'); check(['say','-f',txt,'-o',aiff]); check(['ffmpeg','-v','error','-i',aiff,'-ar','24000','-ac','1',out]); aiff.unlink()
    else: raise ValueError('No baseline TTS: use FFmpeg with Flite or macOS say')
    txt.unlink()


def harness(data, models, engine, *args):
    # Local subprocess only, no upload; worker manifests specify exact job inputs.
    subprocess.run([sys.executable,str(ROOT/'harness/harness.py'),'--data',str(data),'--models',str(models),'--engine',engine,*args],check=True)


def make_voice(presentation, data, models, engine, profile, model, job_prefix, avatar, wan, wav2vec, weights, gpu):
    pir=json.loads((presentation/'presentation.pir.json').read_text()); validate(pir)
    audio=fresh(presentation/'voice'); clips=fresh(presentation/'avatars') if avatar else None
    manifests=fresh(presentation/'job-manifests')
    personal=profile is not None
    if not personal and avatar: raise ValueError('Avatar generation requires a registered profile')
    for s in pir['segments']:
        sid=s['id']; wav=audio/f'{sid}.wav'
        if not personal: baseline_audio(s['narration'],wav); continue
        jid=f'{job_prefix}-{sid}-voice'
        spec={'id':jid,'operation':'speak','profile':profile,'model':model,'language':'English','text':s['narration'],'gpu':gpu}
        path=manifests/f'{jid}.json'; save_json(path,spec); harness(data,models,engine,'run',str(path))
        original=data/'jobs'/jid/'output.wav'; shutil.copy2(original,wav)
        if clips:
            aid=f'{job_prefix}-{sid}-avatar'
            spec={'id':aid,'operation':'avatar','profile':profile,'audio':str(original.relative_to(data)),'wan':wan,'wav2vec':wav2vec,'weights':weights,'gpu':True}
            path=manifests/f'{aid}.json'; save_json(path,spec); harness(data,models,engine,'run',str(path))
            shutil.copy2(data/'jobs'/aid/'avatar.mp4',clips/f'{sid}.mp4')
    save_json(presentation/'voice-manifest.json',{'profile':profile,'mode':'personal-reference' if personal else 'generic-baseline','avatar_requested':avatar,'audio':{p.name:sha(p) for p in audio.glob('*.wav')},'avatars':{p.name:sha(p) for p in clips.glob('*.mp4')} if clips else {}})


def compose(presentation, avatar=False):
    pir=json.loads((presentation/'presentation.pir.json').read_text()); validate(pir)
    info=json.loads((presentation/'voice-manifest.json').read_text())
    for s in pir['segments']:
        p=presentation/'voice'/f"{s['id']}.wav"
        if not p.is_file() or sha(p)!=info['audio'].get(p.name): raise ValueError('Missing or changed scene narration')
    if avatar and not info['avatar_requested']: raise ValueError('No personal avatar requested; refuse substitute')
    if avatar:
        for s in pir['segments']:
            clip=presentation/'avatars'/f"{s['id']}.mp4"
            if not clip.is_file() or sha(clip)!=info.get('avatars',{}).get(clip.name): raise ValueError('Missing or changed avatar clip')
    output=presentation/('personal-presentation.mp4' if avatar else 'narrated-presentation.mp4')
    if output.exists(): raise ValueError('Output exists; use a fresh project')
    render_video(pir,output,presentation/'voice',avatar_dir=presentation/'avatars' if avatar else None)
    return output


def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--data',type=Path,default=ROOT/'private'); p.add_argument('--models',type=Path,default=ROOT/'models'); p.add_argument('--engine',choices=['podman','docker'],default='podman')
    sub=p.add_subparsers(dest='verb',required=True)
    sub.add_parser('doctor')
    c=sub.add_parser('capture'); c.add_argument('movie',type=Path); c.add_argument('transcript',type=Path); c.add_argument('--id',default='wayne-reference-v1'); c.add_argument('--portrait-at',type=float,default=2); c.add_argument('--register-self',action='store_true')
    m=sub.add_parser('align'); m.add_argument('capture_id'); m.add_argument('--id',required=True); m.add_argument('--language',choices=['en','ja'],default='en')
    s=sub.add_parser('prepare'); s.add_argument('document',type=Path); s.add_argument('-o','--output',type=Path,required=True)
    n=sub.add_parser('narrate'); n.add_argument('project',type=Path); n.add_argument('--profile'); n.add_argument('--model',default='qwen-base-06b'); n.add_argument('--prefix',default='pilot'); n.add_argument('--avatar',action='store_true'); n.add_argument('--wan',default='wan-base'); n.add_argument('--wav2vec',default='wav2vec-base'); n.add_argument('--weights',default='infinitetalk/single/infinitetalk.safetensors'); n.add_argument('--cpu',action='store_true')
    r=sub.add_parser('compose'); r.add_argument('project',type=Path); r.add_argument('--avatar',action='store_true')
    d=sub.add_parser('demo'); d.add_argument('-o','--output',type=Path,required=True)
    a=p.parse_args(); data=a.data.resolve(); models=a.models.resolve(); os.umask(0o077)
    import re
    try:
        if a.verb=='doctor': harness(data,models,a.engine,'doctor'); print('Mac say baseline available:',bool(shutil.which('say')))
        elif a.verb=='capture':
            if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,79}',a.id): raise ValueError('Invalid capture ID')
            folder=data/'captures'/a.id; print(capture(a.movie,a.transcript,folder,a.portrait_at))
            if a.register_self:
                rel=folder.relative_to(data); harness(data,models,a.engine,'register',a.id,'--reference',str(rel/'audio.wav'),'--transcript',str(rel/'transcript.txt'),'--image',str(rel/'portrait.jpg'),'--authorized','--scope','voice','avatar')
        elif a.verb=='align':
            if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,79}',a.capture_id) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,79}',a.id): raise ValueError('Invalid capture/job ID')
            spec={'id':a.id,'operation':'align','language':a.language,'audio':f'captures/{a.capture_id}/audio.wav','transcript':f'captures/{a.capture_id}/transcript.txt'}
            from tempfile import TemporaryDirectory
            with TemporaryDirectory() as tmp:
                path=Path(tmp)/'align.json'; save_json(path,spec); harness(data,models,a.engine,'run',str(path))
            print('Alignment output:',data/'jobs'/a.id/'aligned')
        elif a.verb=='prepare': prepare(a.document,a.output.resolve()); print(a.output)
        elif a.verb=='narrate':
            if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,49}',a.prefix): raise ValueError('Invalid job prefix')
            make_voice(a.project.resolve(),data,models,a.engine,a.profile,a.model,a.prefix,a.avatar,a.wan,a.wav2vec,a.weights,not a.cpu)
        elif a.verb=='compose': print(compose(a.project.resolve(),a.avatar))
        else:
            out=a.output.resolve(); prepare(ROOT/'samples/document.md',out); make_voice(out,data,models,a.engine,None,None,'demo',False,'','','',False); print(compose(out))
        return 0
    except (OSError,ValueError,KeyError,subprocess.CalledProcessError) as e:
        print('ERROR:',e,file=sys.stderr)
        if isinstance(e,subprocess.CalledProcessError) and e.stderr: print(e.stderr[-2000:],file=sys.stderr)
        return 1
if __name__=='__main__': raise SystemExit(main())
