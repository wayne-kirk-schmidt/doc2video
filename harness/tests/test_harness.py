import contextlib
import io
import json
import shutil
import tempfile
import unittest
import wave
from pathlib import Path
from types import SimpleNamespace
import harness

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.root=Path(self.tmp.name); self.data=self.root/'data'; self.data.mkdir(); self.models=self.root/'models'; self.models.mkdir()
        (self.models/'qwen').mkdir()
        with wave.open(str(self.data/'ref.wav'),'wb') as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000); w.writeframes(b'\0\0'*16000)
        (self.data/'ref.txt').write_text('Reference text.')
    def tearDown(self): self.tmp.cleanup()
    def register(self,authorized=True):
        return harness.register(self.data,SimpleNamespace(profile='test',authorized=authorized,reference='ref.wav',transcript='ref.txt',image=None,scope=['voice']))
    def job(self,spec,dry=True):
        p=self.root/'job.json'; p.write_text(json.dumps(spec)); a=SimpleNamespace(manifest=p,engine='podman',dry_run=dry)
        with contextlib.redirect_stdout(io.StringIO()) as out: harness.execute_job(self.data,self.models,a)
        return out.getvalue()
    def test_authorization_required(self):
        with self.assertRaises(ValueError): self.register(False)
    def test_reference_change_rejected(self):
        p=self.register(); (self.data/'ref.txt').write_text('Changed')
        with self.assertRaises(ValueError): harness.profile_asset(self.data,harness.read(p),'transcript')
    def test_path_escape_rejected(self):
        with self.assertRaises(ValueError): harness.within(self.data,'../escape',False)
    def test_dry_run_voice(self):
        self.register(); output=json.loads(self.job({'id':'test','operation':'speak','profile':'test','text':'Hi','language':'English','model':'qwen','gpu':True}))
        self.assertIn('--network=none',output['command']); self.assertIn('nvidia.com/gpu=all',output['command']); self.assertFalse((self.data/'jobs').exists())
    def test_avatar_scope_rejected(self):
        self.register()
        with self.assertRaises(ValueError): self.job({'id':'test','operation':'avatar','profile':'test'})
    def test_heldout_training_rejected(self):
        self.register(); (self.data/'train.json').write_text(json.dumps([{'split':'test','audio':'ref.wav','text':'Holdout'}]))
        with self.assertRaises(ValueError): self.job({'id':'test','operation':'train','profile':'test','model':'qwen','dataset':'train.json'})
    @unittest.skipUnless(shutil.which('ffmpeg'),'FFmpeg not installed')
    def test_actual_baseline(self):
        self.job({'id':'baseline','operation':'baseline','text':'Hello world.'},False)
        r=harness.read(self.data/'jobs/baseline/result.json'); self.assertEqual(r['status'],'completed'); self.assertGreater(r['output']['duration_seconds'],0)
        with self.assertRaises(ValueError): self.job({'id':'baseline','operation':'baseline','text':'Hello world.'},False)
if __name__=='__main__': unittest.main()
