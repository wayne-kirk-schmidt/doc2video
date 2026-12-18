import json
import shutil
import tempfile
import unittest
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import pilot
from map_tracks import phone_intervals, join

class PilotTest(unittest.TestCase):
    def setUp(self): self.tmp=tempfile.TemporaryDirectory(); self.root=Path(self.tmp.name)
    def tearDown(self): self.tmp.cleanup()
    def test_outline(self):
        p=self.root/'src.md'; p.write_text('# Topic\n## Evidence\nA statement.\n'); out=self.root/'project'; pir=pilot.prepare(p,out)
        self.assertEqual(len(pir['segments']),3); self.assertIn('Evidence',(out/'table-of-contents.md').read_text())
        self.assertTrue((out/'presentation.html').is_file())
    def test_phone_motion_join(self):
        grid=self.root/'test.TextGrid'; grid.write_text('item [1]:\n    class = "IntervalTier"\n    name = "phones"\n    intervals [1]:\n        xmin = 0.10\n        xmax = 0.30\n        text = "AH"\n')
        phones=phone_intervals(grid); frames=[{'proxy_time_ms':100,'face_detected':True},{'proxy_time_ms':200,'face_detected':False},{'proxy_time_ms':300,'face_detected':True}]
        result=join(phones,frames,0); self.assertEqual(result[0]['frame_indexes'],[0]); self.assertEqual(result[0]['phone'],'AH')
    @unittest.skipUnless(shutil.which('ffmpeg'),'needs ffmpeg')
    def test_capture_and_compose(self):
        # Synthetic test media, no identity or voice clone.
        mov=self.root/'fixture.mov'; text=self.root/'ref.txt'; text.write_text('This is a fixture, not spoken reference.')
        pilot.check(['ffmpeg','-v','error','-f','lavfi','-i','color=c=blue:s=320x240:r=25:d=2','-f','lavfi','-i','sine=frequency=440:duration=2','-c:v','libx264','-c:a','aac','-shortest',mov])
        c=self.root/'capture'; m=pilot.capture(mov,text,c,0.5); data=json.loads(m.read_text()); self.assertTrue((c/'portrait.jpg').is_file()); self.assertIn('not yet run',data['status'])
        p=self.root/'source.md'; p.write_text('A brief test.'); out=self.root/'out'; pilot.prepare(p,out)
        pilot.make_voice(out,self.root/'private',self.root/'models','podman',None,None,'test',False,'','','',False)
        video=pilot.compose(out); streams={x['codec_type'] for x in pilot.probe(video)['streams']}; self.assertEqual(streams,{'video','audio'})
        # Exercise composition boundary with clearly synthetic test video, not a person.
        clips=out/'avatars'; clips.mkdir(); wav=out/'voice/s0001.wav'; duration=float(pilot.probe(wav)['format']['duration'])
        pilot.check(['ffmpeg','-v','error','-f','lavfi','-i',f'color=c=green:s=320x240:r=25:d={duration}','-i',wav,'-c:v','libx264','-c:a','aac','-shortest',clips/'s0001.mp4'])
        info=json.loads((out/'voice-manifest.json').read_text()); info['avatar_requested']=True; info['avatars']={'s0001.mp4':pilot.sha(clips/'s0001.mp4')}; (out/'voice-manifest.json').write_text(json.dumps(info))
        av=pilot.compose(out,True); self.assertEqual({x['codec_type'] for x in pilot.probe(av)['streams']},{'video','audio'})
if __name__=='__main__': unittest.main()
