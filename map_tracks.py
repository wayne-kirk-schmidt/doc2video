#!/usr/bin/env python3
"""Join MFA phone intervals to a measured face track on a reviewed shared timeline."""
import argparse
import json
import re
from pathlib import Path
from bisect import bisect_left


def phone_intervals(path):
    """Read Praat long-format IntervalTier output produced by default by MFA."""
    text=path.read_text(encoding='utf-8-sig')
    for tier in re.split(r'(?m)^\s*item \[\d+\]:\s*$',text)[1:]:
        name=re.search(r'(?m)^\s*name\s*=\s*"([^"]*)"',tier)
        if not name or not re.search(r'\bphones?\b',name.group(1),re.I): continue
        if not re.search(r'class\s*=\s*"IntervalTier"',tier): continue
        pattern=r'(?m)^\s*intervals \[\d+\]:\s*\n\s*xmin\s*=\s*([0-9.eE+\-]+)\s*\n\s*xmax\s*=\s*([0-9.eE+\-]+)\s*\n\s*text\s*=\s*"([^"\n]*)"'
        result=[{'start':float(a),'end':float(b),'phone':c} for a,b,c in re.findall(pattern,tier) if c.strip()]
        if result: return result
    raise ValueError('No populated phone IntervalTier found; export MFA long-format TextGrid')


def join(phones, frames, offset):
    times=[f['proxy_time_ms']/1000 for f in frames]
    if times!=sorted(set(times)): raise ValueError('Motion timestamps must increase')
    out=[]
    for phone in phones:
        lo,hi=phone['start']+offset,phone['end']+offset
        a,b=bisect_left(times,lo),bisect_left(times,hi)
        usable=[i for i in range(a,b) if frames[i]['face_detected']]
        out.append(dict(phone,video_start_seconds=lo,video_end_seconds=hi,frame_indexes=usable,face_detected_frames=len(usable)))
    return out


def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--textgrid',type=Path,required=True); p.add_argument('--motion',type=Path,required=True); p.add_argument('--offset',type=float,required=True,help='Reviewed offset in seconds: video time = audio time + offset'); p.add_argument('-o','--output',type=Path,required=True); a=p.parse_args()
    if a.output.exists(): raise SystemExit('Output exists; use a new path')
    phones=phone_intervals(a.textgrid); frames=[json.loads(l) for l in a.motion.read_text().splitlines() if l.strip()]; result=join(phones,frames,a.offset)
    a.output.write_text(json.dumps({'schema':'phone-motion-map-0.1','offset_seconds':a.offset,'textgrid':str(a.textgrid),'motion':str(a.motion),'intervals':result,'total_phones':len(result),'phones_with_observed_frames':sum(bool(r['frame_indexes']) for r in result),'limitations':'Time-linked observations, not identity-neutral visemes or a trained model. Offset supplied by operator; verify sync against recording.'},indent=2)+'\n')
    print(a.output)
if __name__=='__main__': main()
