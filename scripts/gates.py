#!/usr/bin/env python3
"""VideoGuard 5.1 shared rules: thresholds, delivery profiles, verdicts, text and caption lint. Reads only its own data files."""
import json, re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GATES = json.loads((ROOT / 'data/gates.json').read_text(encoding='utf-8'))
PLATFORMS = json.loads((ROOT / 'data/platforms.json').read_text(encoding='utf-8'))


def check(code, level, message, **measured):
    out = {'code': code, 'level': level, 'message': message}
    if measured: out['measured'] = measured
    return out


def profile(name):
    if not isinstance(name, str) or name.startswith('_') or name not in PLATFORMS: raise ValueError('unknown target: %s' % name)
    p = dict(PLATFORMS[name])
    return {**profile(p.pop('like')), **p} if 'like' in p else p


def waive(checks, waivers, fixed=()):
    reasons = {w.get('check'): str(w.get('reason', '')).strip() for w in waivers or [] if isinstance(w, dict)}
    for c in checks:
        if c['level'] in ('WARN', 'BLOCK') and c['code'] not in fixed and reasons.get(c['code']):
            c['waived_from'], c['level'], c['reason'] = c['level'], 'WAIVED', reasons[c['code']]
    return checks


def verdict(checks):
    levels = {c['level'] for c in checks}
    return 'BLOCK' if 'BLOCK' in levels else 'REVIEW' if levels & {'WARN', 'UNKNOWN'} else 'READY_FOR_REVIEW'


# UTF-8 bytes shown through a Windows-1252 decoder: a lead byte C2-F4 followed by continuation bytes 80-BF.
_TAIL = '\u0080-¿€‚ƒ„…†‡ˆ‰Š‹ŒŽ‘’“”•–—˜™š›œžŸ'
_SUSPECT = re.compile('[Â-ô][%s]{1,3}' % _TAIL)
_PLACEHOLDER = re.compile(r'\b(?:TODO|TBD|FIXME|XXX|[Ll]orem ipsum)\b|\{\{[^}]*\}\}|<[A-Z][A-Z0-9_ ]{2,}>')


def _cp1252(text):
    out = bytearray()
    for ch in text:
        try: out += ch.encode('cp1252')
        except UnicodeEncodeError:
            if ord(ch) > 255: raise
            out.append(ord(ch))
    return bytes(out)


def mojibake(text):
    hits = [{'found': '�', 'likely': 'undecodable byte'}] if '�' in text else []
    for m in _SUSPECT.finditer(text):
        try: hits.append({'found': m.group(), 'likely': _cp1252(m.group()).decode('utf-8')})
        except (UnicodeEncodeError, UnicodeDecodeError): continue
    return hits


def placeholders(text):
    return sorted({m.group() for m in _PLACEHOLDER.finditer(text)})


def lint_text(label, text):
    out = []
    bad = mojibake(text)
    if bad: out.append(check('MOJIBAKE', 'BLOCK', '%s contains mis-decoded text; re-read the source as UTF-8 and write it back as UTF-8.' % label, hits=bad[:8]))
    left = placeholders(text)
    if left: out.append(check('PLACEHOLDER', 'BLOCK', '%s still contains template placeholders.' % label, hits=left[:8]))
    return out


CLEARED = ('own', 'owned', 'original', 'licensed', 'platform-library', 'public-domain', 'cc0', 'cc-by', 'cc-by-sa', 'permission')
UNCLEARED = ('not-cleared', 'uncleared', 'unlicensed', 'third-party')


def lint_rights(rights, code):
    """Free text cannot pass: the value must open with a status word, and an uncleared status is a warning the owner has to waive in writing."""
    out = []
    for part in ('music', 'footage'):
        value = str((rights or {}).get(part) or '').strip().lower().replace('not cleared', 'not-cleared'); word = re.split(r'[\s:;,.]', value, 1)[0]
        if word in CLEARED: continue
        if word in UNCLEARED: out.append(check(code, 'WARN', 'Rights for %s are not cleared. It can be cut and reviewed; posting it is a risk only the owner can accept, with a written waiver.' % part, part=part, status=word))
        else: out.append(check(code, 'UNKNOWN', 'Rights for %s are not recorded. Start the value with one of: %s.' % (part, ', '.join(CLEARED + UNCLEARED)), part=part))
    return out


_CUE = re.compile(r'(\d+):(\d\d):(\d\d)[,.](\d{1,3})\s*-->\s*(\d+):(\d\d):(\d\d)[,.](\d{1,3})')


def parse_srt(text):
    cues = []
    for block in re.split(r'\r?\n\s*\r?\n', text.lstrip('﻿').strip()):
        lines = block.splitlines()
        at = next((i for i, line in enumerate(lines) if _CUE.search(line)), None)
        if at is None: continue
        t = [int(x) for x in _CUE.search(lines[at]).groups()]
        clock = lambda h, m, s, ms: h * 3600 + m * 60 + s + ms / 1000
        body = [re.sub(r'<[^>]+>|\{\\[^}]*\}', '', line).strip() for line in lines[at + 1:]]
        cues.append({'start': clock(*t[:4]), 'end': clock(*t[4:]), 'lines': [b for b in body if b]})
    return cues


def lint_captions(cues, duration=None):
    g = GATES['captions']; out = []; fast = []; brief = []; tall = []; wide = []; overlap = []; broken = []
    for n, c in enumerate(cues, 1):
        span = c['end'] - c['start']; text = ' '.join(c['lines'])
        if span <= 0 or not text: broken.append(n); continue
        if len(text) / span > g['max_cps']: fast.append(n)
        if span < g['min_s']: brief.append(n)
        if len(c['lines']) > g['max_lines']: tall.append(n)
        if any(len(line) > g['max_line_chars'] for line in c['lines']): wide.append(n)
        if n < len(cues) and cues[n]['start'] < c['end'] - 0.001: overlap.append(n)
    if not cues: return [check('CAPTIONS', 'BLOCK', 'No caption cues parsed.')]
    if broken: out.append(check('CAPTION_CUE', 'BLOCK', 'Cues with no text or non-positive duration.', cues=broken[:20]))
    if duration and cues[-1]['end'] > duration + 0.05: out.append(check('CAPTION_END', 'BLOCK', 'Captions run past the end of the video.', last_end=cues[-1]['end'], duration=duration))
    for code, rows, why in (('CAPTION_SPEED', fast, 'Faster than %s characters per second.' % g['max_cps']), ('CAPTION_SHORT', brief, 'On screen for under %s s.' % g['min_s']), ('CAPTION_LINES', tall, 'More than %s lines.' % g['max_lines']), ('CAPTION_WIDTH', wide, 'Line longer than %s characters.' % g['max_line_chars']), ('CAPTION_OVERLAP', overlap, 'Overlaps the next cue.')):
        if rows: out.append(check(code, 'WARN', why, cues=rows[:20], count=len(rows)))
    out += lint_text('Captions', '\n'.join(' '.join(c['lines']) for c in cues))
    return out or [check('CAPTIONS', 'PASS', 'Timing, speed and encoding within limits.', cues=len(cues))]
