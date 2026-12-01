import contextlib, copy, io, json, sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import gates, plan as p

EXAMPLE = json.loads((Path(__file__).parent / 'plan-example.json').read_text(encoding='utf-8'))


def codes(report, level=None): return {c['code'] for c in report['checks'] if level is None or c['level'] == level}


class PlanTests(unittest.TestCase):
    def plan(self): return copy.deepcopy(EXAMPLE)
    def test_example_ready(self):
        r = p.lint(self.plan()); self.assertEqual(r['verdict'], 'READY_FOR_REVIEW'); self.assertEqual(r['frames'], 180); self.assertIs(r['authorization'], False)
    def test_gap_blocks(self):
        d = self.plan(); d['shots'][1]['start'] = 1.2; self.assertIn('TIMELINE', codes(p.lint(d), 'BLOCK'))
    def test_overlap_blocks(self):
        d = self.plan(); d['shots'][1]['start'] = 0.8; self.assertIn('TIMELINE', codes(p.lint(d), 'BLOCK'))
    def test_duration_mismatch_blocks(self):
        d = self.plan(); d['duration'] = 9; self.assertIn('DURATION', codes(p.lint(d), 'BLOCK'))
    def test_speed_must_fill_slot(self):
        d = self.plan(); d['shots'][0]['out'] = 20.0; self.assertIn('SPEED', codes(p.lint(d), 'BLOCK'))
    def test_ramp_exempt_from_speed(self):
        d = self.plan(); d['shots'][0]['out'] = 20.0; d['shots'][0]['ramp'] = True; self.assertNotIn('SPEED', codes(p.lint(d)))
    def test_beat_miss_blocks(self):
        d = self.plan(); d['audio']['beats'] = [0.0, 1.3, 2.5]; self.assertIn('BEAT', codes(p.lint(d), 'BLOCK'))
    def test_beat_sync_without_map_unknown(self):
        d = self.plan(); d['audio']['beats'] = []; self.assertIn('BEAT', codes(p.lint(d), 'UNKNOWN'))
    def test_half_frame_is_on_beat(self):
        d = self.plan(); d['audio']['beats'] = [0.0, 1.0 + 1 / 60, 2.5, 4.0]; self.assertIn('BEAT', codes(p.lint(d), 'PASS'))
    def test_job_required(self):
        d = self.plan(); d['shots'][2]['job'] = ' '; self.assertIn('JOB', codes(p.lint(d), 'WARN'))
    def test_reuse_warns(self):
        d = self.plan(); d['shots'][2].update(source=d['shots'][0]['source'], **{'in': 12.2, 'out': 13.7}); self.assertIn('REUSE', codes(p.lint(d), 'WARN'))
    def test_off_grid_warns(self):
        d = self.plan(); d['shots'][0]['end'] = 1.01; d['shots'][1]['start'] = 1.01; self.assertIn('GRID', codes(p.lint(d), 'WARN'))
    def test_short_shot_warns(self):
        d = self.plan(); d['shots'][0]['end'] = d['shots'][1]['start'] = 1 / 30; d['shots'][0]['out'] = 12 + 1 / 30; d['shots'][1].update(sync=None, **{'in': 30.0, 'out': 32.5 - 1 / 30})
        self.assertIn('SHORT_SHOT', codes(p.lint(d), 'WARN'))
    def test_text_needs_reading_time(self):
        d = self.plan(); d['shots'][0]['text'] = {'value': 'This sentence is far too long to read in one second flat.'}; self.assertIn('TEXT_SPEED', codes(p.lint(d), 'WARN'))
    def test_text_under_interface_warns(self):
        d = self.plan(); d['shots'][1]['text']['box'] = [0.1, 0.8, 0.6, 0.1]; self.assertIn('TEXT_ZONE', codes(p.lint(d), 'WARN'))
    def test_text_off_frame_blocks(self):
        d = self.plan(); d['shots'][1]['text']['box'] = [0.7, 0.3, 0.6, 0.1]; self.assertIn('TEXT_ZONE', codes(p.lint(d), 'BLOCK'))
    def test_undecided_framing_unknown(self):
        d = self.plan(); del d['fit']; r = p.lint(d); self.assertIn('FIT', codes(r, 'UNKNOWN')); self.assertEqual(r['verdict'], 'REVIEW')
    def test_unknown_rights_never_pass(self):
        d = self.plan(); d['rights']['music'] = 'unknown'; r = p.lint(d); self.assertIn('RIGHTS', codes(r, 'UNKNOWN')); self.assertEqual(r['verdict'], 'REVIEW')
    def test_uncleared_rights_warn_and_free_text_is_unknown(self):
        d = self.plan(); d['rights'] = {'music': 'NOT CLEARED: commercial track', 'footage': 'a clip I found'}; r = p.lint(d)
        self.assertEqual({(c['level'], c['measured']['part']) for c in r['checks'] if c['code'] == 'RIGHTS'}, {('WARN', 'music'), ('UNKNOWN', 'footage')})
    def test_uncleared_rights_need_a_written_waiver(self):
        d = self.plan(); d['rights'] = {'music': 'third-party: fan edit', 'footage': 'not-cleared'}; d['waivers'] = [{'check': 'RIGHTS', 'reason': 'owner accepts the risk for this fan edit'}]; r = p.lint(d)
        self.assertEqual(codes(r, 'WAIVED'), {'RIGHTS'}); self.assertEqual(r['verdict'], 'READY_FOR_REVIEW')
    def test_missing_rights_cannot_be_waived(self):
        d = self.plan(); d['rights'] = {}; d['waivers'] = [{'check': 'RIGHTS', 'reason': 'trust me'}]; r = p.lint(d); self.assertIn('RIGHTS', codes(r, 'UNKNOWN')); self.assertEqual(r['verdict'], 'REVIEW')
    def test_status_word_must_match_exactly(self):
        for value, level in (('own recording', None), ('licensed: invoice 12', None), ('cc-by, credited', None), ('ownership unclear', 'UNKNOWN'), ('originally from a stream', 'UNKNOWN'), ('uncleared', 'WARN')):
            found = {c['level'] for c in gates.lint_rights({'music': value, 'footage': 'own'}, 'RIGHTS')}; self.assertEqual(found, {level} if level else set(), value)
    def test_rejected_approach_blocks_and_cannot_be_waived(self):
        d = self.plan(); d['rejected'] = [{'approach': 'Footage-Edit', 'note': 'owner said no'}]; d['waivers'] = [{'check': 'REJECTED', 'reason': 'try again'}]
        self.assertIn('REJECTED', codes(p.lint(d), 'BLOCK'))
    def test_title_card_opening_warns(self):
        d = self.plan(); d['shots'][0]['kind'] = 'title'; self.assertIn('HOOK', codes(p.lint(d), 'WARN'))
    def test_mojibake_blocks(self):
        d = self.plan(); d['title'] = 'Before â€” after'; self.assertIn('MOJIBAKE', codes(p.lint(d), 'BLOCK'))
    def test_placeholder_blocks(self):
        d = self.plan(); d['shots'][1]['text']['value'] = '{{HOOK}}'; self.assertIn('PLACEHOLDER', codes(p.lint(d), 'BLOCK'))
    def test_waiver_needs_reason(self):
        d = self.plan(); d['shots'][2]['job'] = ''; d['waivers'] = [{'check': 'JOB', 'reason': ''}]; self.assertIn('JOB', codes(p.lint(d), 'WARN'))
        d['waivers'] = [{'check': 'JOB', 'reason': 'b-roll bridge approved by owner'}]; r = p.lint(d); self.assertIn('JOB', codes(r, 'WAIVED')); self.assertEqual(r['verdict'], 'READY_FOR_REVIEW')
    def test_duplicate_ids_invalid(self):
        d = self.plan(); d['shots'][1]['id'] = d['shots'][0]['id']
        with self.assertRaises(ValueError): p.lint(d)
    def test_bad_fit_invalid(self):
        d = self.plan(); d['fit'] = 'stretch'
        with self.assertRaises(ValueError): p.lint(d)
    def test_unknown_target_invalid(self):
        d = self.plan(); d['target'] = 'nowhere'
        with self.assertRaises(ValueError): p.lint(d)
    def test_cli_exit_codes(self):
        with contextlib.redirect_stdout(io.StringIO()): self.assertEqual(p.main(['lint', str(Path(__file__).parent / 'plan-example.json')]), 0)


class TextTests(unittest.TestCase):
    def test_mojibake_decodes_back(self):
        self.assertEqual(gates.mojibake('cafÃ©')[0]['likely'], 'é'); self.assertEqual(gates.mojibake('wait â€” what')[0]['likely'], '—')
    def test_clean_unicode_untouched(self):
        self.assertEqual(gates.mojibake('café — ¿qué? Հայ 日本'), [])
    def test_replacement_char_flagged(self): self.assertTrue(gates.mojibake('bad � byte'))
    def test_placeholders(self):
        self.assertEqual(gates.placeholders('Title TODO and {{name}} and <SONG_NAME>'), ['<SONG_NAME>', 'TODO', '{{name}}']); self.assertEqual(gates.placeholders('A <b>bold</b> todo-list app'), [])
    def test_profile_inherits(self):
        s = gates.profile('shorts'); self.assertEqual((s['width'], s['height'], s['max_duration']), (1080, 1920, 180)); self.assertNotIn('like', s)
    def test_verdict_order(self):
        mk = lambda *levels: [gates.check('X', level, '') for level in levels]
        self.assertEqual(gates.verdict(mk('PASS', 'WAIVED')), 'READY_FOR_REVIEW'); self.assertEqual(gates.verdict(mk('PASS', 'UNKNOWN')), 'REVIEW'); self.assertEqual(gates.verdict(mk('WARN', 'BLOCK')), 'BLOCK')


SRT = '1\n00:00:00,000 --> 00:00:02,000\nShort line\n\n2\n00:00:02,000 --> 00:00:04,000\n<i>Second</i> line\n'


class CaptionTests(unittest.TestCase):
    def test_parse(self):
        cues = gates.parse_srt(SRT); self.assertEqual(len(cues), 2); self.assertEqual(cues[1]['lines'], ['Second line']); self.assertEqual(cues[1]['end'], 4.0)
    def test_clean_passes(self): self.assertEqual(gates.verdict(gates.lint_captions(gates.parse_srt(SRT), 4.0)), 'READY_FOR_REVIEW')
    def test_past_end_blocks(self): self.assertIn('CAPTION_END', {c['code'] for c in gates.lint_captions(gates.parse_srt(SRT), 3.0)})
    def test_speed_and_overlap(self):
        cues = [{'start': 0, 'end': 0.5, 'lines': ['x' * 30]}, {'start': 0.4, 'end': 2, 'lines': ['ok']}]; found = {c['code'] for c in gates.lint_captions(cues)}
        self.assertTrue({'CAPTION_SPEED', 'CAPTION_OVERLAP'} <= found)
    def test_empty_blocks(self): self.assertEqual(gates.verdict(gates.lint_captions([])), 'BLOCK')
    def test_broken_cue_blocks(self): self.assertEqual(gates.verdict(gates.lint_captions([{'start': 2, 'end': 1, 'lines': ['x']}])), 'BLOCK')


if __name__ == '__main__': unittest.main()
