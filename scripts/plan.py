#!/usr/bin/env python3
"""VideoGuard 5.0 edit-plan gate: lints a montage plan before anything is rendered. Reads JSON only."""
import argparse, json, sys
from pathlib import Path
from gates import GATES, check, lint_text, profile, verdict, waive

FITS = ('fill', 'pad', 'blur')
OPENERS = ('title', 'card', 'logo', 'black')


def texts(node):
    if isinstance(node, str): yield node
    elif isinstance(node, dict):
        for key, value in node.items():
            if key not in ('source', 'file'): yield from texts(value)
    elif isinstance(node, list):
        for value in node: yield from texts(value)


def lint(plan):
    g = GATES['plan']; out = []; add = lambda *args, **kw: out.append(check(*args, **kw)); shots = plan.get('shots')
    if not isinstance(shots, list) or not shots: raise ValueError('plan needs a non-empty shots list')
    ids = [s.get('id') for s in shots]
    if not all(isinstance(i, str) and i for i in ids) or len(set(ids)) != len(ids): raise ValueError('every shot needs a unique id')
    fps = float(plan['fps']); frame = 1 / fps; base = profile(plan['target']) if plan.get('target') else {}
    size = [plan.get('width', base.get('width')), plan.get('height', base.get('height'))]
    if not all(size): add('SIZE', 'BLOCK', 'No frame size: set target, or width and height.')
    elif base and size != [base['width'], base['height']]: add('SIZE', 'WARN', 'Frame size differs from the target profile.', got=size, profile=[base['width'], base['height']])
    cursor = 0.0; gaps, grid, short, jobless, speed, cards = [], [], [], [], [], []
    for s in shots:
        a, b = float(s['start']), float(s['end']); fit = s.get('fit', plan.get('fit'))
        if b <= a: raise ValueError('shot %s ends before it starts' % s['id'])
        if fit is not None and fit not in FITS: raise ValueError('shot %s: fit must be one of %s' % (s['id'], ', '.join(FITS)))
        if abs(a - cursor) > frame / 2: gaps.append({'shot': s['id'], 'expected': round(cursor, 3), 'start': a})
        if any(abs(t * fps - round(t * fps)) > 0.01 for t in (a, b)): grid.append(s['id'])
        if round((b - a) * fps) < g['min_shot_frames']: short.append(s['id'])
        if not str(s.get('job', '')).strip(): jobless.append(s['id'])
        if 'in' in s and 'out' in s:
            src = float(s['out']) - float(s['in'])
            if src <= 0: raise ValueError('shot %s: source range is empty' % s['id'])
            if not s.get('ramp') and abs(src / float(s.get('speed', 1)) - (b - a)) > frame: speed.append({'shot': s['id'], 'source_s': round(src, 3), 'speed': s.get('speed', 1), 'slot_s': round(b - a, 3)})
        cards.append({'id': s['id'], 'start': a, 'end': b, 'frames': round((b - a) * fps), 'source': s.get('source'), 'job': s.get('job', '')})
        cursor = b
    if gaps: add('TIMELINE', 'BLOCK', 'Gap or overlap between shots; the render will drift from the music.', shots=gaps[:20])
    if plan.get('duration') is not None and abs(cursor - float(plan['duration'])) > frame / 2: add('DURATION', 'BLOCK', 'Shots do not add up to the stated duration.', shots_end=round(cursor, 3), duration=plan['duration'])
    if base.get('max_duration') and cursor > base['max_duration']: add('DURATION_LIMIT', 'WARN', 'Longer than the profile limit (heuristic; confirm the current limit).', duration=round(cursor, 3), limit=base['max_duration'])
    if grid: add('GRID', 'WARN', 'Times that are not whole frames; round once from cumulative time, never per shot.', shots=grid[:20])
    if short: add('SHORT_SHOT', 'WARN', 'Shots under %d frames read as a glitch unless they are a deliberate flash.' % g['min_shot_frames'], shots=short[:20])
    if speed: add('SPEED', 'BLOCK', 'Source range divided by speed does not fill the slot; the renderer will freeze or truncate.', shots=speed[:20])
    if jobless: add('JOB', 'WARN', 'Shots with no stated job. A shot that is only cool weakens the edit; say what it does or cut it.', shots=jobless[:20])
    seen = sorted((s['source'], float(s['in']), float(s['out']), s['id']) for s in shots if s.get('source') and 'in' in s and 'out' in s)
    reused = [[x[3], y[3]] for i, x in enumerate(seen) for y in seen[i + 1:] if x[0] == y[0] and y[1] < x[2] - frame]
    if reused: add('REUSE', 'WARN', 'The same source frames appear in more than one shot.', pairs=reused[:20])
    cuts = [(s['id'], float(s['start'])) for s in shots[1:]]; beats = (plan.get('audio') or {}).get('beats') or []; tol = g['beat_tolerance_frames'] * frame
    miss = lambda t: min(abs(t - x) for x in beats)
    need = [(i, t) for (i, t), s in zip(cuts, shots[1:]) if s.get('sync') == 'beat']
    if need and not beats: add('BEAT', 'UNKNOWN', 'Shots ask for beat sync but the plan has no beat map; analyse the track first.', shots=[i for i, _ in need][:20])
    elif beats:
        late = [{'shot': i, 'off_ms': round(miss(t) * 1000)} for i, t in need if miss(t) > tol]; on = sum(1 for _, t in cuts if miss(t) <= tol)
        stats = {'cuts': len(cuts), 'on_beat': on, 'tolerance_ms': round(tol * 1000, 1), 'frame_ms': round(frame * 1000, 1)}
        if late: add('BEAT', 'BLOCK', 'Cuts marked sync=beat miss the beat map.', shots=late[:20], **stats)
        else: add('BEAT', 'PASS', 'Beat-synced cuts land on the map. A frame is the finest precision this plan can claim.', **stats)
    if not str(plan.get('promise', '')).strip(): add('PROMISE', 'WARN', 'No promise: state in one sentence what the first second tells the viewer they will get.')
    if shots[0].get('kind') in OPENERS: add('HOOK', 'WARN', 'Opens on a %s; open on the subject or on an action that completes on the first beat.' % shots[0]['kind'])
    safe = base.get('safe'); slow, outside, covered = [], [], []
    for s in shots:
        t = s.get('text')
        if not isinstance(t, dict) or not str(t.get('value', '')).strip(): continue
        value = str(t['value']); span = float(t.get('end', s['end'])) - float(t.get('start', s['start']))
        if span < max(len(value) / g['text_cps'], len(value.split()) * g['text_s_per_word']): slow.append({'shot': s['id'], 'seconds': round(span, 2), 'chars': len(value)})
        box = t.get('box')
        if not box: continue
        x, y, w, h = [float(n) for n in box]
        if x < 0 or y < 0 or x + w > 1 or y + h > 1: outside.append(s['id'])
        elif safe and (x < safe['left'] or y < safe['top'] or x + w > 1 - safe['right'] or y + h > 1 - safe['bottom']): covered.append(s['id'])
    if slow: add('TEXT_SPEED', 'WARN', 'Text is on screen for less time than it takes to read.', shots=slow[:20])
    if outside: add('TEXT_ZONE', 'BLOCK', 'Text box leaves the frame.', shots=outside[:20])
    if covered: add('TEXT_ZONE', 'WARN', 'Text box enters the area the feed interface covers (heuristic margins).', shots=covered[:20], safe=safe)
    if any(s.get('fit', plan.get('fit')) is None for s in shots): add('FIT', 'UNKNOWN', 'Framing is undecided. fill crops or reframes to the whole frame; pad and blur leave a landscape clip using about a third of a vertical screen. Decide it with the owner, then record it.')
    rights = plan.get('rights') or {}
    for part in ('music', 'footage'):
        if not str(rights.get(part, '')).strip() or str(rights.get(part)).lower() == 'unknown': add('RIGHTS', 'UNKNOWN', 'Rights for %s are not recorded.' % part)
    banned = {str(r.get('approach', '')).strip().lower() for r in plan.get('rejected') or [] if isinstance(r, dict)} - {''}
    if str(plan.get('approach', '')).strip().lower() in banned: add('REJECTED', 'BLOCK', 'The owner already rejected this approach. Do not rebuild it; propose a different one.', approach=plan['approach'])
    out += lint_text('Plan text', '\n'.join(texts(plan)))
    waive(out, plan.get('waivers'), ('TIMELINE', 'DURATION', 'SPEED', 'REJECTED', 'MOJIBAKE', 'PLACEHOLDER'))
    return {'verdict': verdict(out), 'duration': round(cursor, 3), 'frames': round(cursor * fps), 'shots': len(shots), 'cards': cards, 'checks': out, 'authorization': False}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__); p.add_argument('command', choices=['lint']); p.add_argument('input', type=Path); a = p.parse_args(argv)
    try: out = lint(json.loads(a.input.read_text(encoding='utf-8')))
    except (ValueError, KeyError, TypeError, ArithmeticError, AttributeError, OSError) as e:
        print(json.dumps({'status': 'INVALID', 'error': str(e)})); return 2
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 1 if out['verdict'] == 'BLOCK' else 0


if __name__ == '__main__': sys.exit(main())
