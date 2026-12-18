#!/usr/bin/env python3
"""Optional local facial tracking. Produces observed landmarks and coefficients, not a trained avatar."""
import argparse
import hashlib
import json
import subprocess
from pathlib import Path


def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('capture',type=Path); p.add_argument('--model',type=Path,required=True); p.add_argument('--fps',type=int,default=25,choices=[10,15,25,30]); a=p.parse_args()
    import mediapipe as mp
    import numpy as np
    from mediapipe.tasks import python
    from mediapipe.tasks.python import vision
    video=a.capture/'video.mp4'; mapping=json.loads((a.capture/'mapping.json').read_text()); output=a.capture/'motion.jsonl'
    if output.exists(): raise SystemExit('Motion output exists; use a new capture')
    if not a.model.is_file(): raise SystemExit('A local, reviewed Face Landmarker .task model is required')
    options=vision.FaceLandmarkerOptions(base_options=python.BaseOptions(model_asset_path=str(a.model.resolve())),running_mode=vision.RunningMode.VIDEO,num_faces=1,output_face_blendshapes=True,output_facial_transformation_matrixes=True)
    w,h=640,360
    # Derived constant-rate tracking grid, not original variable frame PTS.
    cmd=['ffmpeg','-v','error','-i',str(video),'-vf',f'setpts=PTS-STARTPTS,fps={a.fps},scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2','-an','-f','rawvideo','-pix_fmt','rgb24','-']
    proc=subprocess.Popen(cmd,stdout=subprocess.PIPE); size=w*h*3; i=0; found=0
    tmp=output.with_suffix('.partial')
    try:
        with vision.FaceLandmarker.create_from_options(options) as tracker,tmp.open('x',encoding='utf-8') as f:
            while True:
                raw=proc.stdout.read(size)
                if not raw: break
                if len(raw)!=size: raise RuntimeError('Incomplete decoded frame')
                timestamp=round(i*1000/a.fps); image=mp.Image(image_format=mp.ImageFormat.SRGB,data=np.frombuffer(raw,dtype=np.uint8).reshape(h,w,3).copy())
                r=tracker.detect_for_video(image,timestamp); record={'proxy_time_ms':timestamp,'face_detected':bool(r.face_landmarks)}
                if r.face_landmarks:
                    found+=1; record['landmarks']=[[q.x,q.y,q.z] for q in r.face_landmarks[0]]; record['blendshapes']={q.category_name:q.score for q in r.face_blendshapes[0]} if r.face_blendshapes else {}; record['transform']=r.facial_transformation_matrixes[0].tolist() if r.facial_transformation_matrixes else None
                f.write(json.dumps(record)+'\n'); i+=1
        if proc.wait()!=0 or not i: raise RuntimeError('Frame decode failed')
        if not found: raise RuntimeError('No face detected; inspect video and model')
        tmp.rename(output)
    finally:
        if proc.poll() is None: proc.terminate(); proc.wait()
    (a.capture/'motion.metadata.json').write_text(json.dumps({'source_video':video.name,'source_hash':mapping['files'][video.name],'model_sha256':hashlib.sha256(a.model.read_bytes()).hexdigest(),'fps':a.fps,'frames':i,'face_detected_frames':found,'timebase':'derived proxy video relative time, not original frame PTS or audio timestamps','status':'observed landmark track, not identity-neutral expression retargeting'},indent=2)+'\n')
    print(output)
if __name__=='__main__': main()
