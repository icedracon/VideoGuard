import contextlib, io, json, shutil, struct, subprocess, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import assemble, verify as v

FFMPEG = shutil.which('ffmpeg') and shutil.which('ffprobe')
SIZE = {'width': 180, 'height': 320}


def codes(report, level=None): return {c['code'] for c in report['checks'] if level is None or c['level'] == level}


def frame(w, h, rows): return bytes(value for y in range(h) for value in [rows(y)] * w)


class PureTests(unittest.TestCase):
    def test_ratio(self):
        self.assertAlmostEqual(v.ratio('30000/1001'), 29.97, 2); self.assertEqual(v.ratio('1:1'), 1.0); self.assertIsNone(v.ratio('0/0')); self.assertIsNone(v.ratio(None))
    def test_num_rejects_infinity(self): self.assertIsNone(v.num('-inf')); self.assertEqual(v.num('1.5'), 1.5)
    def test_spans_close_open_span_at_end(self):
        log = 'silence_start: 1.5\nsilence_end: 2.5 | silence_duration: 1\nsilence_start: 3.0'; self.assertEqual(v.spans(log, 'silence_start', 'silence_end', 4.0), [[1.5, 2.5], [3.0, 4.0]])
    def test_spans_blackdetect_format(self): self.assertEqual(v.spans('black_start:0 black_end:1 black_duration:1', 'black_start', 'black_end', 4), [[0.0, 1.0]])
    def test_atoms_order(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / 'x.mp4'; f.write_bytes(struct.pack('>I4s', 16, b'ftyp') + b'\0' * 8 + struct.pack('>I4s', 8, b'moov') + struct.pack('>I4s', 8, b'mdat')); self.assertEqual(v.atoms(f), ['ftyp', 'moov', 'mdat'])
    def test_letterbox_frames_are_bars(self):
        w, h = 36, 64; shade = [40, 200]; frames = [frame(w, h, lambda y, k=k: 0 if y < 20 or y >= 44 else shade[(y + k) % 2]) for k in range(8)]; pic = v.picture(w, h, frames)
        self.assertEqual(pic['bars']['fraction'], 1.0); self.assertEqual(pic['bars']['size'], [20, 20]); self.assertGreaterEqual(pic['bars']['consistency'], 0.9); self.assertEqual(pic['static']['rows'], [20, 20])
    def test_full_frame_motion_has_no_bars(self):
        w, h = 36, 64; frames = [frame(w, h, lambda y, k=k: 60 + (y * 3 + k * 40) % 180) for k in range(8)]; pic = v.picture(w, h, frames)
        self.assertEqual(pic['bars']['fraction'], 0.0); self.assertEqual(pic['static']['fill'], 1.0)
    def test_still_video_reports_no_motion(self):
        w, h = 36, 64; self.assertIsNone(v.picture(w, h, [frame(w, h, lambda y: 90)] * 6)['static'])
    def test_soft_bands(self):
        w, h = 48, 64; sharp = bytes((x % 2) * 200 for x in range(w)); flat = bytes([120] * w); fr = b''.join(flat if y < 16 or y >= 48 else sharp for y in range(h))
        self.assertEqual(v.soft_bands(w, h, [fr])['rows'], [16, 16]); self.assertIsNone(v.soft_bands(w, h, [sharp * h]))
    def cuts(self, marks, planned, n=90):
        scores = [0.02] * n
        for frame, score in marks.items(): scores[frame] = score
        return v.match_cuts(scores, planned, 30.0)
    def test_cut_on_its_frame_is_confirmed(self):
        m = self.cuts({30: 0.5, 60: 0.45}, [1.0, 2.0]); self.assertEqual((m['confirmed'], m['unconfirmed'], m['shifted'], m['extra']), (2, [], [], []))
    def test_low_contrast_cut_is_unconfirmed_not_missing(self):
        m = self.cuts({30: 0.5, 60: 0.18}, [1.0, 2.0]); self.assertEqual((m['confirmed'], m['unconfirmed'], m['extra']), (1, [2.0], []))
    def test_stray_frame_before_a_cut_is_shifted(self):
        m = self.cuts({29: 0.4, 30: 0.08}, [1.0]); self.assertEqual(m['shifted'], [{'cut': 1.0, 'frames': -1}])
    def test_peak_after_the_planned_frame_is_shifted_late(self):
        self.assertEqual(self.cuts({30: 0.1, 31: 0.6}, [1.0])['shifted'], [{'cut': 1.0, 'frames': 1}])
    def test_peak_on_the_planned_frame_is_not_shifted(self):
        self.assertEqual(self.cuts({29: 0.31, 30: 0.5, 31: 0.4}, [1.0])['shifted'], [])
    def test_strong_change_inside_a_shot_is_extra(self):
        m = self.cuts({30: 0.5, 45: 0.4}, [1.0]); self.assertEqual(m['extra'], [1.5])
    def test_first_frame_is_never_a_cut(self): self.assertEqual(self.cuts({0: 0.9}, [1.0])['extra'], [])
    def test_spec_from_plan(self):
        plan = json.loads((Path(__file__).parent / 'plan-example.json').read_text(encoding='utf-8')); s = v.build_spec(plan=plan)
        self.assertEqual((s['width'], s['height'], s['fill'], s['sound'], s['cuts']), (1080, 1920, 'required', 'required', [1.0, 2.5]))
        plan['shots'][0]['fit'] = 'blur'; plan['audio'] = {}; s = v.build_spec(plan=plan); self.assertEqual((s['fill'], s['sound']), ('designed', 'silent'))
    def test_missing_file_is_invalid(self):
        with contextlib.redirect_stdout(io.StringIO()): self.assertEqual(v.main(['check', 'no-such-file.mp4']), 2)
    def test_empty_opening(self):
        w, h = 48, 27; dot = bytes(200 if 20 <= x < 24 and 12 <= y < 15 else 0 for y in range(h) for x in range(w)); busy = bytes((x * 37 + y * 91) % 256 for y in range(h) for x in range(w))
        self.assertTrue(v.emptiness(w, h, [dot] * 3)['empty']); self.assertFalse(v.emptiness(w, h, [busy] * 3)['empty']); self.assertTrue(v.emptiness(w, h, [bytes([128]) * (w * h)])['empty']); self.assertIsNone(v.emptiness(w, h, []))
    def glyphs(self, w, h, xs, scene=lambda x, y: 60 + (x + y) % 40):
        def px(x, y):
            for g in xs:
                if g - 2 <= x < g + 4 and h - 14 <= y < h - 4: return 235 if g <= x < g + 2 and h - 12 <= y < h - 6 else 10
            return scene(x, y)
        return bytes(px(x, y) for y in range(h) for x in range(w))
    def test_subtitle_band_found_and_changing(self):
        w, h = 160, 90; a = self.glyphs(w, h, range(30, 120, 8)); b = self.glyphs(w, h, list(range(20, 60, 8)) + list(range(90, 140, 8)))
        r = v.subtitle_band(w, h, [a, a, b, b, a, b]); self.assertEqual(r['kind'], 'subtitles'); self.assertGreater(r['rows'][0], 0.75); self.assertGreaterEqual(r['changes'], 2)
        self.assertEqual(v.subtitle_band(w, h, [a] * 6)['kind'], 'static text')
    def test_subtitle_band_ignores_text_high_in_frame_and_busy_pictures(self):
        w, h = 160, 90; plain = bytes(60 + (x + y) % 40 for y in range(h) for x in range(w)); self.assertIsNone(v.subtitle_band(w, h, [plain] * 6))
        busy = bytes(240 if (x // 2 + y // 3) % 2 else 5 for y in range(h) for x in range(w)); self.assertIsNone(v.subtitle_band(w, h, [busy] * 6))
        top = bytes(reversed(self.glyphs(w, h, range(30, 120, 8)))); self.assertIsNone(v.subtitle_band(w, h, [top] * 6))
    def test_upload_budget(self):
        self.assertEqual(v.budget(10, 24.0), {'suggest_video_kbps': 2940, 'audio_kbps': 160}); self.assertEqual(v.budget(10, None), {})
    def test_upload_route_sets_limit(self):
        self.assertEqual(v.build_spec(upload='browser-extension')['max_mb'], 10); self.assertEqual(v.build_spec(spec={'upload': 'browser-extension', 'max_mb': 4})['max_mb'], 4)
        with self.assertRaises(ValueError): v.build_spec(upload='nowhere')
        with self.assertRaises(ValueError): v.build_spec(upload='_note')
    def test_panel_sum_then_hook(self):
        reviews = [{'lens': 'hook', 'scores': {'A': 8, 'B': 6}}, {'lens': 'story', 'scores': {'A': 5, 'B': 7}}, {'lens': 'lore', 'scores': {'A': 6, 'B': 6}}]
        r = v.panel({'reviews': reviews}); self.assertEqual(r['winner'], 'A'); self.assertEqual(r['ranking'][0]['total'], 19); self.assertEqual(r['verdict'], 'READY_FOR_REVIEW')
        tie = [{'lens': 'hook', 'scores': {'A': 5, 'B': 7}}, {'lens': 'story', 'scores': {'A': 8, 'B': 6}}, {'lens': 'lore', 'scores': {'A': 6, 'B': 6}}]; self.assertEqual(v.panel({'reviews': tie})['winner'], 'B')
        reviews[2]['errors'] = [{'variant': 'A', 'claim': 'wrong episode number'}]; r = v.panel({'reviews': reviews}); self.assertIn('PANEL_FACTS', codes(r, 'WARN')); self.assertEqual(r['verdict'], 'REVIEW')
        self.assertIn('PANEL_LENSES', codes(v.panel({'reviews': reviews[:2]}), 'UNKNOWN'))
        with self.assertRaises(ValueError): v.panel({'reviews': [{'lens': 'vibes', 'scores': {'A': 1}}]})
        with self.assertRaises(ValueError): v.panel({'reviews': [{'lens': 'hook', 'scores': {'A': 11}}]})
    def test_text_lint_json_and_srt(self):
        with tempfile.TemporaryDirectory() as d:
            j = Path(d) / 'pack.json'; j.write_text(json.dumps({'title': 'Fine', 'nested': ['â€”']}, ensure_ascii=False), encoding='utf-8'); self.assertEqual(v.lint_file(j)['verdict'], 'BLOCK')
            s = Path(d) / 'c.srt'; s.write_text('1\n00:00:00,000 --> 00:00:02,000\nHello there\n', encoding='utf-8'); self.assertEqual(v.lint_file(s, 2.0)['verdict'], 'READY_FOR_REVIEW')


@unittest.skipUnless(FFMPEG, 'ffmpeg and ffprobe are required for render tests')
class RenderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(); cls.dir = Path(cls.tmp.name); tone = ['-f', 'lavfi', '-i', 'sine=f=440:d=2']; enc = ['-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-movflags', '+faststart']
        def make(name, *args): subprocess.run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-nostdin', '-y', *args, str(cls.dir / name)], check=True)
        make('good.mp4', '-f', 'lavfi', '-i', 'testsrc2=s=180x320:r=30:d=2', *tone, *enc)
        make('wide.mp4', '-f', 'lavfi', '-i', 'testsrc2=s=320x180:r=30:d=3', *tone, *enc)
        make('bars.mp4', '-f', 'lavfi', '-i', 'testsrc2=s=180x100:r=30:d=2', *tone, '-vf', 'pad=180:320:0:110:black', *enc)
        make('black.mp4', '-f', 'lavfi', '-i', 'color=black:s=180x320:r=30:d=1', '-f', 'lavfi', '-i', 'testsrc2=s=180x320:r=30:d=1', *tone, '-filter_complex', '[0][1]concat=n=2:v=1[v]', '-map', '[v]', '-map', '2', *enc)
        make('mute.mp4', '-f', 'lavfi', '-i', 'testsrc2=s=180x320:r=30:d=2', '-f', 'lavfi', '-i', 'anullsrc=r=48000:cl=stereo', '-t', '2', *enc)
        make('cut.mp4', '-f', 'lavfi', '-i', 'testsrc2=s=180x320:r=30:d=1', '-f', 'lavfi', '-i', 'smptebars=s=180x320:r=30:d=1', *tone, '-filter_complex', '[0][1]concat=n=2:v=1[v]', '-map', '[v]', '-map', '2', *enc)
        make('stray.mp4', '-f', 'lavfi', '-i', 'testsrc2=s=180x320:r=30:d=1', '-f', 'lavfi', '-i', 'color=white:s=180x320:r=30', '-f', 'lavfi', '-i', 'smptebars=s=180x320:r=30:d=1', *tone, '-filter_complex', '[0]trim=end_frame=29[a];[1]trim=end_frame=1[w];[a][w][2]concat=n=3:v=1[v]', '-map', '[v]', '-map', '3', *enc)
        make('song.wav', '-f', 'lavfi', '-i', 'sine=f=220:d=6,volume=0.1')
        glyph = lambda xs, on: ','.join("drawbox=x=%d:y=150:w=8:h=18:color=black:t=fill:enable='%s',drawbox=x=%d:y=152:w=3:h=14:color=white:t=fill:enable='%s'" % (x - 2, on, x, on) for x in xs)
        make('subs.mp4', '-f', 'lavfi', '-i', 'testsrc2=s=320x180:r=30:d=3', *tone, '-vf', glyph(range(60, 260, 10), 'lt(t,1)') + ',' + glyph(range(40, 140, 9), 'between(t,1,2)') + ',' + glyph(list(range(100, 180, 11)) + list(range(200, 290, 8)), 'gt(t,2)'), *enc)
        make('dot.mp4', '-f', 'lavfi', '-i', 'color=black:s=320x180:r=30:d=1,drawbox=x=140:y=70:w=40:h=40:color=red:t=fill', '-f', 'lavfi', '-i', 'testsrc2=s=320x180:r=30:d=1', *tone, '-filter_complex', '[0][1]concat=n=2:v=1[v]', '-map', '[v]', '-map', '2', *enc)
        (cls.dir / 'stub.mp4').write_bytes((cls.dir / 'good.mp4').read_bytes()[:261])
    @classmethod
    def tearDownClass(cls): cls.tmp.cleanup()
    def check(self, name, **spec): return v.inspect(self.dir / name, {**SIZE, **spec})
    def test_good_clip_has_no_block(self):
        r = self.check('good.mp4', fps=30, duration=2.0); self.assertNotEqual(r['verdict'], 'BLOCK', r['checks']); self.assertTrue({'FILE', 'STREAMS', 'DIMENSIONS', 'FPS', 'OPENING', 'BARS', 'PADDING', 'FASTSTART', 'DURATION'} <= codes(r, 'PASS'), r['checks'])
        self.assertIs(r['authorization'], False); self.assertTrue(r['not_checked']); self.assertEqual(len(r['sha256']), 64)
    def test_report_is_strict_json(self): json.loads(json.dumps(self.check('mute.mp4'), allow_nan=False))
    def test_stub_blocks(self): self.assertEqual(codes(self.check('stub.mp4'), 'BLOCK'), {'FILE'})
    def test_black_bars_block(self):
        r = self.check('bars.mp4'); self.assertIn('BARS', codes(r, 'BLOCK')); bars = next(c for c in r['checks'] if c['code'] == 'BARS'); self.assertLess(bars['measured']['fill'], 0.4)
    def test_padding_blocks_only_when_fill_required(self):
        self.assertIn('PADDING', codes(self.check('bars.mp4'), 'WARN')); self.assertIn('PADDING', codes(self.check('bars.mp4', fill='required'), 'BLOCK'))
    def test_waiver_with_reason_downgrades(self):
        r = self.check('bars.mp4', waivers=[{'check': 'BARS', 'reason': 'cinematic letterbox approved by owner'}]); self.assertIn('BARS', codes(r, 'WAIVED')); self.assertNotIn('BARS', codes(r, 'BLOCK'))
    def test_black_opening_blocks(self): self.assertIn('OPENING', codes(self.check('black.mp4'), 'BLOCK'))
    def test_silent_track_blocks_unless_planned(self):
        self.assertIn('LOUDNESS', codes(self.check('mute.mp4'), 'BLOCK')); self.assertIn('LOUDNESS', codes(self.check('mute.mp4', sound='silent'), 'PASS'))
    def test_wrong_size_and_duration_block(self):
        r = v.inspect(self.dir / 'good.mp4', {'width': 1080, 'height': 1920, 'duration': 5.0}); self.assertTrue({'DIMENSIONS', 'DURATION'} <= codes(r, 'BLOCK'))
    def test_no_target_is_unknown_not_pass(self): self.assertIn('DIMENSIONS', codes(v.inspect(self.dir / 'good.mp4', {}), 'UNKNOWN'))
    def test_planned_cut_is_confirmed(self):
        r = self.check('cut.mp4', cuts=[1.0]); cut = next(c for c in r['checks'] if c['code'] == 'CUTS'); self.assertEqual((cut['level'], cut['measured']['confirmed'], cut['measured']['extra']), ('PASS', 1, []), cut)
    def test_cut_in_the_wrong_place_warns(self):
        cut = next(c for c in self.check('cut.mp4', cuts=[0.5])['checks'] if c['code'] == 'CUTS'); self.assertEqual((cut['level'], cut['measured']['confirmed'], cut['measured']['extra']), ('WARN', 0, [1.0]), cut)
    def test_stray_frame_before_cut_warns(self):
        cut = next(c for c in self.check('stray.mp4', cuts=[1.0])['checks'] if c['code'] == 'CUTS'); self.assertEqual(cut['level'], 'WARN', cut); self.assertEqual(cut['measured']['shifted'], [{'cut': 1.0, 'frames': -1}], cut)
    def test_sheet(self):
        out = v.sheet(self.dir / 'good.mp4', self.dir / 'sheet.jpg', count=6, cols=3, guides='vertical'); self.assertTrue((self.dir / 'sheet.jpg').stat().st_size > 1000); self.assertEqual(len(out['tiles']), 6)
    def test_good_clip_opening_and_subtitles_pass(self):
        r = self.check('good.mp4'); self.assertTrue({'OPENING', 'SUBTITLES'} <= codes(r, 'PASS'), r['checks'])
    def test_burned_in_subtitles_warn(self):
        r = v.inspect(self.dir / 'subs.mp4', {'width': 320, 'height': 180}); self.assertIn('SUBTITLES', codes(r, 'WARN'), r['checks'])
        found = next(c for c in r['checks'] if c['code'] == 'SUBTITLES')['measured']; self.assertEqual(found['kind'], 'subtitles'); self.assertGreater(found['rows'][0], 0.75)
        self.assertIn('SUBTITLES', codes(v.inspect(self.dir / 'wide.mp4', {'width': 320, 'height': 180}), 'PASS'))
    def test_sheet_marks_subtitle_band(self):
        out = v.sheet(self.dir / 'subs.mp4', self.dir / 'subs.jpg', count=4, cols=4, subtitles=True); self.assertEqual(out['subtitles']['kind'], 'subtitles'); self.assertTrue((self.dir / 'subs.jpg').stat().st_size > 1000)
        self.assertIs(v.sheet(self.dir / 'wide.mp4', self.dir / 'wide.jpg', count=4, subtitles=True)['subtitles']['found'], False)
    def test_empty_hook_warns_not_blocks(self):
        r = v.inspect(self.dir / 'dot.mp4', {'width': 320, 'height': 180}); self.assertIn('OPENING', codes(r, 'WARN'), r['checks'])
        self.assertTrue(next(c for c in r['checks'] if c['code'] == 'OPENING')['measured']['empty'])
    def test_upload_route_blocks_oversize_copy(self):
        r = self.check('good.mp4', upload='browser-extension', max_mb=0.01); size = next(c for c in r['checks'] if c['code'] == 'SIZE')
        self.assertEqual(size['level'], 'BLOCK'); self.assertEqual(size['measured']['upload'], 'browser-extension'); self.assertIn('suggest_video_kbps', size['measured'])
        with contextlib.redirect_stdout(io.StringIO()) as o: self.assertNotEqual(v.main(['check', str(self.dir / 'good.mp4'), '--upload', 'browser-extension']), 2)
        self.assertEqual(json.loads(o.getvalue())['spec']['max_mb'], 10)
    def test_hook_strip(self):
        out = v.strip(self.dir / 'wide.mp4', self.dir / 'strip.jpg', until=5); self.assertEqual(len(out['tiles']), 8); self.assertLessEqual(out['tiles'][-1]['time'], 3.0); self.assertEqual({t['row'] for t in out['tiles']}, {1})
        with contextlib.redirect_stdout(io.StringIO()): self.assertEqual(v.main(['strip', str(self.dir / 'wide.mp4'), str(self.dir / 'strip2.jpg'), '--until', '1', '--count', '4']), 0)
    def plan(self, **extra):
        plan = {'title': 'Round trip', 'promise': 'Pattern, then pattern again.', 'approach': 'footage-edit', 'width': 180, 'height': 320, 'fps': 30, 'duration': 2.0, 'fit': 'fill', 'rights': {'music': 'original', 'footage': 'original'}, 'audio': {'file': 'song.wav', 'start': 0.5},
                'shots': [{'id': 'a', 'source': 'wide.mp4', 'in': 0.2, 'out': 1.2, 'start': 0.0, 'end': 1.0, 'job': 'hook'}, {'id': 'b', 'source': 'wide.mp4', 'in': 1.5, 'out': 2.5, 'start': 1.0, 'end': 2.0, 'job': 'payoff'}], **extra}
        path = self.dir / 'plan.json'; path.write_text(json.dumps(plan), encoding='utf-8'); return path
    def test_assemble_round_trip_and_pack(self):
        out = self.dir / 'final.mp4'; r = assemble.assemble(self.plan(), out); self.assertEqual(r['stage'], 'verified', r); self.assertNotEqual(r['verdict'], 'BLOCK', r)
        report = json.loads(Path(r['report']).read_text(encoding='utf-8')); self.assertTrue({'DIMENSIONS', 'DURATION', 'LOUDNESS', 'BARS', 'PADDING', 'AV_LENGTH'} <= codes(report, 'PASS'), report['checks'])
        pack = {'file': 'final.mp4', 'report': 'final.report.json', 'title': 'Round trip', 'hashtags': ['#one', '#two'], 'rights': {'music': 'original', 'footage': 'original'}}
        p = v.pack(pack, self.dir); self.assertEqual(p['verdict'], 'REVIEW'); self.assertTrue({'PACK_VIEWED', 'PACK_APPROVAL'} <= codes(p, 'UNKNOWN'))
        pack.update(viewed={'by': 'agent', 'how': 'contact sheet, audio measured not heard', 'sha256': p['sha256']}, approval={'confirmed': True, 'by': 'owner', 'sha256': p['sha256']})
        if report['verdict'] == 'READY_FOR_REVIEW': self.assertEqual(v.pack(pack, self.dir)['verdict'], 'READY_FOR_REVIEW')
        pack['rights']['music'] = 'not cleared: commercial track'; self.assertIn('PACK_RIGHTS', codes(v.pack(pack, self.dir), 'WARN'))
        with open(out, 'ab') as f: f.write(b'\0')
        self.assertIn('PACK_REPORT', codes(v.pack(pack, self.dir), 'BLOCK'))
    def test_assemble_pad_is_caught_as_bars(self):
        r = assemble.assemble(self.plan(fit='pad'), self.dir / 'padded.mp4'); self.assertEqual(r['verdict'], 'BLOCK'); self.assertIn('BARS', {c['code'] for c in r['problems']})
    def test_assemble_refuses_blocked_plan(self):
        r = assemble.assemble(self.plan(duration=9.0), self.dir / 'never.mp4'); self.assertEqual((r['verdict'], r['stage']), ('BLOCK', 'plan')); self.assertFalse((self.dir / 'never.mp4').exists())
    def test_assemble_reports_short_source(self):
        path = self.plan(); plan = json.loads(path.read_text(encoding='utf-8')); plan['shots'][1].update({'in': 2.6, 'out': 3.6}); path.write_text(json.dumps(plan), encoding='utf-8')
        with self.assertRaises(ValueError): assemble.assemble(path, self.dir / 'short.mp4')


if __name__ == '__main__': unittest.main()
