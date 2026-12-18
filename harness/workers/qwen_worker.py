"""Qwen local inference and upstream single-speaker fine-tuning adapter."""
import json
import subprocess
import sys
from pathlib import Path

job=Path('/job'); spec=json.loads((job/'job.json').read_text())
if sys.argv[1]=='speak':
    import torch
    import soundfile as sf
    from qwen_tts import Qwen3TTSModel
    device='cuda:0' if spec.get('gpu',True) else 'cpu'
    if device.startswith('cuda') and not torch.cuda.is_available():
        raise RuntimeError('CUDA requested but unavailable')
    model=Qwen3TTSModel.from_pretrained(spec['model'],device_map=device,dtype=torch.bfloat16 if device.startswith('cuda') and torch.cuda.is_bf16_supported() else (torch.float16 if device.startswith('cuda') else torch.float32),attn_implementation='eager')
    if spec.get('mode','clone')=='checkpoint':
        wavs,sr=model.generate_custom_voice(text=spec['text'],language=spec['language'],speaker=spec['speaker'])
    else:
        wavs,sr=model.generate_voice_clone(text=spec['text'],language=spec['language'],ref_audio=str(job/'ref.wav'),ref_text=(job/'ref.txt').read_text(encoding='utf-8'))
    sf.write(job/'output.wav',wavs[0],sr,subtype='PCM_16')
else:
    import torch
    if not torch.cuda.is_available() or not torch.cuda.is_bf16_supported(): raise RuntimeError('CUDA with BF16 support required by upstream fine-tuning')
    import flash_attn  # upstream training currently requires FlashAttention 2
    raw=job/'train_raw.jsonl'; raw.write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in spec['rows']),encoding='utf-8')
    script=Path('/opt/Qwen3-TTS/finetuning')
    subprocess.run([sys.executable,str(script/'prepare_data.py'),'--device','cuda:0','--tokenizer_model_path',spec['tokenizer'],'--input_jsonl',str(raw),'--output_jsonl',str(job/'train_codes.jsonl')],check=True)
    subprocess.run([sys.executable,str(script/'sft_12hz.py'),'--init_model_path',spec['model'],'--output_model_path',str(job/'checkpoints'),'--train_jsonl',str(job/'train_codes.jsonl'),'--batch_size',str(spec.get('batch_size',1)),'--lr',str(spec.get('learning_rate',2e-5)),'--num_epochs',str(spec.get('epochs',3)),'--speaker_name',spec['speaker']],check=True)
