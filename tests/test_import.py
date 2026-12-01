import contextlib, copy, io, json, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import import_shots as imp, plan as p

HERE = Path(__file__).parent
EXAMPLE = json.loads((HERE / 'engine-shots-example.json').read_text(encoding='utf-8'))


def codes(report, level=None): return {c['code'] for c in report['checks'] if level is None or c['level'] == level}


class ImportTests(unittest.TestCase):
    def data(self): return copy.deepcopy(EXAMPLE)
    def test_example_converts_and_lints_ready(self):
        plan = imp.convert(self.data(), HERE); r = p.lint(plan)
        self.assertEqual(r['verdict'], 'READY_FOR_REVIEW', r['checks']); self.assertEqual(plan['duration'], 6.0); self.assertEqual(len(plan['shots']), 5)
        self.assertIn('BEAT', codes(r, 'PASS')); self.assertEqual(plan['audio']['start'], 12.0); self.assertEqual(plan['audio']['beats'][:3], [0.0, 0.5, 1.0])
    def test_beats_map_to_timeline_and_speed_fills_slot(self):
        s = imp.convert(self.data(), HERE)['shots']
        self.assertEqual((s[2]['start'], s[2]['end'], s[2]['speed'], s[2]['out']), (2.0, 3.25, 1.5, 41.875)); self.assertEqual(s[0]['source'], 'sources/ep01.mp4')
        self.assertNotIn('sync', s[0]); self.assertEqual(s[1]['sync'], 'beat'); self.assertNotIn('sync', s[3])
    def test_words_become_timed_text(self):
        t = imp.convert(self.data(), HERE)['shots'][3]['text']; self.assertEqual((t['value'], t['start'], t['end']), ('FIRST HIT', 3.5, 5.0)); self.assertEqual(t['box'], [0.3, 0.4, 0.4, 0.15])
    def test_fractional_beats_interpolate(self):
        self.assertEqual(imp.beat_time([0.0, 0.5, 1.5], 1.5), 1.0); self.assertEqual(imp.beat_time([0.0, 0.5], 3), 1.5)
    def test_engine_lint_finds_jobless_and_fast_text(self):
        d = self.data(); d['shots'][1]['job'] = ''; d['shots'][3]['words'] = [{'text': 'A whole sentence nobody can read in half a beat', 'beat': 13.5}]
        r = p.lint(imp.convert(d, HERE)); self.assertTrue({'JOB', 'TEXT_SPEED'} <= codes(r, 'WARN'), r['checks'])
    def test_engine_lint_finds_opening_card(self):
        d = self.data(); d['shots'][0]['kind'] = 'title'; self.assertIn('HOOK', codes(p.lint(imp.convert(d, HERE)), 'WARN'))
    def test_offset_start_is_rebased(self):
        d = self.data(); d['song_in'] = 10.0; plan = imp.convert(d, HERE)
        self.assertEqual(plan['shots'][0]['start'], 0.0); self.assertEqual(plan['audio']['start'], 12.0); self.assertEqual(p.lint(plan)['verdict'], 'READY_FOR_REVIEW')
    def test_frames_snap_from_absolute_beats(self):
        d = self.data(); d['beats'] = [10 + i * 60 / 127 for i in range(80)]; plan = imp.convert(d, HERE)
        self.assertNotIn('GRID', codes(p.lint(plan))); self.assertNotIn('TIMELINE', codes(p.lint(plan)))
    def test_bad_input(self):
        d = self.data(); d['shots'][0]['b'] = 3
        with self.assertRaises(ValueError): imp.convert(d, HERE)
        d = self.data(); d['beats'] = [1.0, 0.5]
        with self.assertRaises(ValueError): imp.convert(d, HERE)
        with contextlib.redirect_stdout(io.StringIO()): self.assertEqual(imp.main([str(HERE / 'no-such.json')]), 2)
    def test_cli_writes_plan(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / 'plan.json'
            with contextlib.redirect_stdout(io.StringIO()): self.assertEqual(imp.main([str(HERE / 'engine-shots-example.json'), '--out', str(out)]), 0)
            with contextlib.redirect_stdout(io.StringIO()): self.assertEqual(p.main(['lint', str(out)]), 0)


if __name__ == '__main__': unittest.main()
