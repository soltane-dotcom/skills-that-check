"""python3 -m unittest discover -s tests    (needs ffmpeg; makes its own small videos)"""
import argparse, os, subprocess, sys, tempfile, unittest
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
import video_check as vc

PICTURE = "testsrc2=s=720x1280:r=30:d=8"
TONE = "sine=f=300:r=48000:d=8,volume=2.05,aformat=channel_layouts=stereo"      # about -14 LUFS
# name: (picture, sound, extra output options, the list it must appear in, words it must contain)
CASES = {
    "clean": (PICTURE, TONE, [], None, ""),
    "black_start": (PICTURE + ",drawbox=t=fill:c=black:enable='lt(t,0.4)'", TONE, [], "fix", "Starts on black"),
    "black_gap": (PICTURE + ",drawbox=t=fill:c=black:enable='between(t,3,3.09)'", TONE, [], "fix", "Black picture at 0:03"),
    "flash": (PICTURE + ",drawbox=t=fill:c=white:enable='between(t,5,5.02)'", TONE, [], "fix", "Flash at 0:05"),
    "frozen": (PICTURE + ",loop=loop=75:size=1:start=90,trim=duration=8", TONE, [], "look", "Picture frozen from 0:03"),
    "dead": ("color=gray:s=720x1280:r=30:d=8,noise=alls=20:allf=t", TONE, [], "look", "Little new on screen"),
    "quiet": (PICTURE, TONE + ",volume=0.15", [], "fix", "Too quiet"),
    "one_ear": (PICTURE, TONE + ",pan=stereo|c0=c0|c1=0*c1", [], "fix", "left ear"),
    "clipping": (PICTURE, TONE + ",volume=8", [], "fix", "clips"),
    "gap": (PICTURE, TONE + ",volume=0:enable='between(t,4,6)'", [], "look", "Silence from 0:04"),
    "no_sound": (PICTURE, None, [], "fix", "no sound track"),
    "silent": (PICTURE, "anullsrc=r=48000:cl=stereo:d=8", [], "fix", "sound track is silent"),
    "wrong_colour": (PICTURE, TONE, ["-pix_fmt", "yuv444p"], "look", "yuv444p"),
}


class Faults(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        args = argparse.Namespace(out=None, lufs=-14, dead=3)

        def one(item):
            name, (picture, sound, extra, _, _) = item
            path = os.path.join(cls.tmp.name, name + ".mp4")
            cmd = ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", picture]
            cmd += ["-f", "lavfi", "-i", sound] if sound else []
            cmd += ["-t", "8", "-c:v", "libx264", "-preset", "ultrafast", *(extra or ["-pix_fmt", "yuv420p"])]
            subprocess.run(cmd + (["-c:a", "aac", "-b:a", "192k"] if sound else []) + [path], check=True)
            return name, vc.check(path, args)[1:3]

        with ThreadPoolExecutor(4) as pool:
            cls.got = dict(pool.map(one, CASES.items()))

    def test_each_planted_fault_is_found(self):
        for name, (_, _, _, where, words) in CASES.items():
            if where:
                with self.subTest(name):
                    rows = self.got[name][0 if where == "fix" else 1]
                    self.assertTrue(any(words in r for r in rows), self.got[name])

    def test_a_clean_video_has_no_findings(self):
        self.assertEqual(self.got["clean"], ([], []))

    def test_nothing_extra_must_be_fixed(self):
        """A fault in one place must not set off the FIX alarms for the others (loudness moves with two of them)."""
        for name, (_, _, _, where, _) in CASES.items():
            with self.subTest(name):
                self.assertLessEqual(len(self.got[name][0]), 2 if name in ("clipping", "one_ear") else 1 if where == "fix" else 0, self.got[name])

    def test_not_a_video(self):
        path = os.path.join(self.tmp.name, "notes.mp4")
        with open(path, "w") as f:
            f.write("hello")
        with self.assertRaises(ValueError):
            vc.probe(path)


if __name__ == "__main__":
    unittest.main()
