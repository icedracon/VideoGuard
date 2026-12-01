#!/usr/bin/env python3
"""VideoGuard 5.1 shot-list importer: converts a beat-indexed shot list from a custom effects engine into a v5 plan.json so plan.py lint can check it. Reads JSON only."""
import argparse, json, sys
from pathlib import Path

PASS_THROUGH = ('fit', 'focus', 'kind', 'ramp', 'transition')


def beat_time(beats, index):
    """Song time of a beat index; fractional indices interpolate between neighbouring beats, and indices past the map extrapolate with the nearest interval."""
    if len(beats) < 2: raise ValueError('beat map needs at least two beats')
    i = min(max(int(index // 1), 0), len(beats) - 2); frac = index - i
    return beats[i] + frac * (beats[i + 1] - beats[i])


def load_beats(node, base):
    if isinstance(node, str): node = json.loads((base / node).read_text(encoding='utf-8'))
    if isinstance(node, dict): node = node.get('beats')
    if not isinstance(node, list) or not all(isinstance(x, (int, float)) for x in node): raise ValueError('beats must be a list of song times in seconds, or a file holding one')
    if any(b <= a for a, b in zip(node, node[1:])): raise ValueError('beat times must increase')
    return [float(x) for x in node]


def convert(data, base=Path('.')):
    fps = float(data['fps']); song_in = float(data.get('song_in', 0.0)); beats = load_beats(data['beats'], base); sources = data.get('sources') or {}
    snap = lambda t: round(t * fps) / fps
    at = lambda index: snap(beat_time(beats, float(index)) - song_in)
    shots = []
    for n, row in enumerate(data.get('shots') or [], 1):
        a, b = float(row['a']), float(row['b'])
        if b <= a: raise ValueError('shot %d: end beat b must follow start beat a' % n)
        start, end = at(a), at(b); speed = float(row.get('speed', 1.0)); src_in = float(row['s'])
        shot = {'id': str(row.get('id') or 's%02d' % n), 'source': sources.get(row['src'], row['src']), 'in': round(src_in, 4), 'out': round(src_in + (end - start) * speed, 4), 'start': round(start, 4), 'end': round(end, 4), 'job': str(row.get('job', ''))}
        if speed != 1.0: shot['speed'] = speed
        if a == int(a) and n > 1: shot['sync'] = 'beat'
        shot.update({k: row[k] for k in PASS_THROUGH if k in row})
        words = row.get('words') or []
        if words:
            first = min(float(w['beat']) for w in words); until = row.get('text_until')
            shot['text'] = {'value': ' '.join(str(w['text']) for w in sorted(words, key=lambda w: float(w['beat']))), 'start': round(max(start, at(first)), 4), 'end': round(at(float(until)) if until is not None else end, 4)}
            if row.get('box'): shot['text']['box'] = row['box']
        shots.append(shot)
    if not shots: raise ValueError('shot list is empty')
    origin = shots[0]['start']
    for s in shots:
        for k in ('start', 'end'): s[k] = round(s[k] - origin, 4)
        if 'text' in s:
            for k in ('start', 'end'): s['text'][k] = round(s['text'][k] - origin, 4)
    first_song = song_in + origin; total = shots[-1]['end']
    plan = {k: data[k] for k in ('title', 'promise', 'approach', 'target', 'width', 'height', 'fit', 'rights', 'rejected', 'waivers') if k in data}
    plan.update(fps=fps, duration=total, shots=shots)
    audio = {'start': round(first_song, 4), 'beats': [round(t - first_song, 4) for t in beats if -1e-6 <= t - first_song <= total + 1e-6]}
    if data.get('song'): audio['file'] = data['song']
    plan['audio'] = audio
    plan['imported'] = {'from': 'beat-indexed shot list', 'song_in': song_in, 'beats': len(beats), 'note': 'Times snapped to whole frames from absolute beat times, so rounding never accumulates.'}
    return plan


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__); p.add_argument('input', type=Path); p.add_argument('--out', type=Path); a = p.parse_args(argv)
    try: plan = convert(json.loads(a.input.read_text(encoding='utf-8')), a.input.resolve().parent)
    except (ValueError, KeyError, TypeError, ArithmeticError, AttributeError, OSError) as e:
        print(json.dumps({'status': 'INVALID', 'error': str(e)})); return 2
    text = json.dumps(plan, ensure_ascii=False, indent=2)
    if a.out: a.out.write_text(text + '\n', encoding='utf-8'); print(json.dumps({'status': 'OK', 'plan': str(a.out), 'shots': len(plan['shots']), 'duration': plan['duration']}))
    else: print(text)
    return 0


if __name__ == '__main__': sys.exit(main())
