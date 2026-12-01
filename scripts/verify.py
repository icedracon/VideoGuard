#!/usr/bin/env python3
"""VideoGuard 5.1 output gate: measures a rendered file with ffprobe/ffmpeg. Never edits, uploads or publishes."""
import argparse, hashlib, json, math, os, re, shutil, struct, subprocess, sys
from pathlib import Path
from gates import GATES, PLATFORMS, check, lint_captions, lint_rights, lint_text, parse_srt, profile, verdict, waive

NOT_CHECKED = ['faces, hands, anatomy and identity drift', 'whether the hook, story and pacing work', 'audio content: wrong track, distortion, lip sync', 'legibility and placement of on-screen text', 'music, footage and likeness rights']
FIXED = ('FILE', 'STREAMS', 'PACK_FILE', 'PACK_REPORT', 'MOJIBAKE', 'PLACEHOLDER')


def tool(name):
    path = os.environ.get('VIDEOGUARD_' + name.upper()) or shutil.which(name)
    if not path: raise ValueError('%s not found; install FFmpeg or set VIDEOGUARD_%s' % (name, name.upper()))
    return path


def run(cmd, binary=False, timeout=3600):
    p = subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)
    return p.returncode, p.stdout if binary else p.stdout.decode('utf-8', 'replace'), p.stderr.decode('utf-8', 'replace')


def num(value):
    try: value = float(value)
    except (TypeError, ValueError): return None
    return value if math.isfinite(value) else None


def ratio(text):
    a, _, b = str(text or '').replace(':', '/').partition('/')
    a, b = num(a), num(b) if b else 1.0
    return a / b if a is not None and b else None


def atoms(path):
    order = []; size = os.path.getsize(path); pos = 0
    with open(path, 'rb') as f:
        while pos + 8 <= size and len(order) < 64:
            f.seek(pos); n, kind = struct.unpack('>I4s', f.read(8))
            if n == 1: n = struct.unpack('>Q', f.read(8))[0]
            elif n == 0: n = size - pos
            if n < 8: break
            order.append(kind.decode('latin-1')); pos += n
    return order


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(1 << 20), b''): h.update(block)
    return h.hexdigest()


def probe(path):
    path = Path(path)
    if not path.is_file(): raise ValueError('no such file: %s' % path)
    rc, out, _ = run([tool('ffprobe'), '-v', 'error', '-print_format', 'json', '-show_format', '-show_streams', str(path)])
    try: data = json.loads(out) if rc == 0 else {}
    except ValueError: data = {}
    fmt = data.get('format', {}); streams = data.get('streams', [])
    facts = {'file': str(path), 'bytes': path.stat().st_size, 'sha256': sha256(path), 'readable': bool(streams), 'container': fmt.get('format_name'), 'duration': num(fmt.get('duration')), 'tags': fmt.get('tags', {}), 'video': None, 'audio': None}
    for s in streams:
        kind = s.get('codec_type')
        if kind == 'video' and not facts['video'] and not s.get('disposition', {}).get('attached_pic'):
            turn = num(s.get('tags', {}).get('rotate')) or 0
            for side in s.get('side_data_list', []): turn = num(side.get('rotation')) or turn
            sar = ratio(s.get('sample_aspect_ratio')) or 1.0; w, h = s.get('width') or 0, s.get('height') or 0
            shown = (h, round(w * sar)) if round(abs(turn)) % 180 == 90 else (round(w * sar), h)
            facts['video'] = {'codec': s.get('codec_name'), 'pix_fmt': s.get('pix_fmt'), 'width': w, 'height': h, 'display_width': shown[0], 'display_height': shown[1], 'sar': round(sar, 4), 'fps': ratio(s.get('avg_frame_rate')), 'base_fps': ratio(s.get('r_frame_rate')), 'frames': int(num(s.get('nb_frames')) or 0) or None, 'duration': num(s.get('duration'))}
        if kind == 'audio' and not facts['audio']:
            facts['audio'] = {'codec': s.get('codec_name'), 'sample_rate': int(num(s.get('sample_rate')) or 0) or None, 'channels': s.get('channels'), 'duration': num(s.get('duration'))}
    order = atoms(path) if any(k in str(facts['container']) for k in ('mp4', 'mov')) else []
    facts['faststart'] = order.index('moov') < order.index('mdat') if 'moov' in order and 'mdat' in order else None
    return facts


def spans(text, start, end, total):
    out = []; opened = None
    for m in re.finditer(r'%s:\s*(-?[\d.]+)|%s:\s*(-?[\d.]+)' % (start, end), text):
        if m.group(1) is not None: opened = max(0.0, float(m.group(1)))
        elif opened is not None: out.append([round(opened, 3), round(float(m.group(2)), 3)]); opened = None
    if opened is not None and total: out.append([round(opened, 3), round(total, 3)])
    return out


def detect(path, facts):
    g = GATES; cmd = [tool('ffmpeg'), '-hide_banner', '-nostats', '-nostdin', '-i', str(path)]
    cmd += ['-vf', 'blackdetect=d=0.03:pix_th=%s,freezedetect=n=%sdB:d=0.3' % (g['black']['pix_th'], g['freeze']['noise_db'])] if facts['video'] else ['-vn']
    cmd += ['-af', 'silencedetect=n=%sdB:d=0.3,ebur128=peak=true:framelog=verbose' % g['silence']['noise_db']] if facts['audio'] else ['-an']
    rc, _, log = run(cmd + ['-f', 'null', '-'])
    if rc != 0: return None
    total = facts['duration']; tail = log[log.rfind('Summary:'):] if 'Summary:' in log else ''
    grab = lambda pattern: num(m.group(1)) if (m := re.search(pattern, tail)) else None
    return {'black': spans(log, 'black_start', 'black_end', total), 'freeze': spans(log, 'freeze_start', 'freeze_end', total), 'silence': spans(log, 'silence_start', 'silence_end', total), 'lufs': grab(r'I:\s+(-?[\d.]+) LUFS'), 'true_peak': grab(r'Peak:\s+(-?[\d.]+) dBFS'), 'measured_audio': bool(tail)}


def sample(path, facts, count, long_side, until=None):
    v = facts['video']; k = long_side / max(v['display_width'], v['display_height'], 1)
    w, h = max(8, round(v['display_width'] * k)), max(8, round(v['display_height'] * k)); span = min(until or facts['duration'] or 1.0, facts['duration'] or 1.0)
    rate = min(v['fps'] or 30.0, count / max(span, 0.001)); window = ['-t', '%.3f' % span] if until else []
    rc, raw, _ = run([tool('ffmpeg'), '-hide_banner', '-loglevel', 'error', '-nostdin', *window, '-i', str(path), '-vf', 'fps=%.6f,scale=%d:%d:flags=area,format=gray' % (rate, w, h), '-an', '-f', 'rawvideo', '-'], binary=True)
    return w, h, [raw[i:i + w * h] for i in range(0, len(raw) - w * h + 1, w * h)] if rc == 0 else []


def edges(flags):
    lead = next((i for i, f in enumerate(flags) if not f), len(flags))
    return lead, next((i for i, f in enumerate(reversed(flags)) if not f), len(flags))


def band(insets, a, b, edge):
    """Bar size is the 10th-percentile inset; consistency is the share of frames whose picture reaches that edge."""
    hit = [(i[a], i[b]) for i in insets if min(i[a], i[b]) >= edge]
    if not hit: return {'frames': 0, 'consistency': 0.0, 'size': [0, 0]}
    low = [sorted(x[k] for x in hit)[len(hit) // 10] for k in (0, 1)]
    return {'frames': len(hit), 'consistency': sum(1 for x in hit if x[0] <= low[0] + 1 and x[1] <= low[1] + 1) / len(hit), 'size': low}


def soft_bands(w, h, frames):
    """Blurred or gradient fill has far less fine detail than the picture it surrounds. Judged per frame, so full-bleed shots cannot mask padded ones; squared gradients, because blur keeps an edge's total variation and only spreads it."""
    pad = GATES['padding']; hits = []
    def side(detail, n):
        mid = sorted(detail[int(n * .3):int(n * .7)]); mid = mid[len(mid) // 2] if mid else 0
        e = edges([v < pad['soft_detail_ratio'] * mid for v in detail]) if mid > 0 else (0, 0)
        return list(e) if min(e) >= pad['soft_edge_fraction'] * n and sum(e) < n else [0, 0]
    for fr in frames:
        r = side([sum((p - q) ** 2 for p, q in zip(fr[y * w:(y + 1) * w], fr[y * w + 1:(y + 1) * w])) for y in range(h)], h)
        c = side([sum((p - q) ** 2 for p, q in zip(fr[x::w], fr[x + w::w])) for x in range(w)], w)
        if any(r + c): hits.append(r + c)
    if not frames or len(hits) / len(frames) <= pad['soft_frame_fraction']: return None
    mid = [sorted(x[k] for x in hits)[len(hits) // 2] for k in range(4)]
    return {'frames': len(hits), 'sampled': len(frames), 'rows': mid[:2], 'cols': mid[2:], 'fill': round((h - sum(mid[:2])) * (w - sum(mid[2:])) / (w * h), 3)}


def picture(w, h, frames):
    """Black bars per frame and static bands across time, from small grey frames."""
    bars, pad = GATES['bars'], GATES['padding']; lum = bars['luma']; insets = []; black = 0
    for fr in frames:
        top, bottom = edges([sum(1 for p in fr[y * w:(y + 1) * w] if p > lum) <= max(1, w // 50) for y in range(h)])
        if top == h: black += 1; continue
        insets.append((top, bottom) + edges([sum(1 for p in fr[x::w] if p > lum) <= max(1, h // 50) for x in range(w)]))
    found = max(({'axis': 'rows', **band(insets, 0, 1, bars['edge_fraction'] * h)}, {'axis': 'cols', **band(insets, 2, 3, bars['edge_fraction'] * w)}), key=lambda x: x['frames'])
    found['fraction'] = found['frames'] / len(insets) if insets else 0.0
    found['fill'] = 1 - sum(found['size']) / (h if found['axis'] == 'rows' else w)
    rows, cols = [0.0] * h, [0.0] * w
    for a, b in zip(frames, frames[1:]):
        for y in range(h): rows[y] += sum(abs(p - q) for p, q in zip(a[y * w:(y + 1) * w], b[y * w:(y + 1) * w]))
        for x in range(w): cols[x] += sum(abs(p - q) for p, q in zip(a[x::w], b[x::w]))
    pairs = max(1, len(frames) - 1); rows = [v / (pairs * w) for v in rows]; cols = [v / (pairs * h) for v in cols]
    peak = max(rows + cols) if frames else 0.0
    out = {'frames': len(frames), 'black_frames': black, 'bars': found, 'motion': round(peak, 3), 'static': None}
    if peak >= 0.5:
        floor = max(0.2, 0.01 * peak); r, c = edges([v < floor for v in rows]), edges([v < floor for v in cols])
        r = r if min(r) >= pad['edge_fraction'] * h else (0, 0); c = c if min(c) >= pad['edge_fraction'] * w else (0, 0)
        out['static'] = {'rows': list(r), 'cols': list(c), 'fill': round((h - sum(r)) * (w - sum(c)) / (w * h), 3)}
    return out


def emptiness(w, h, frames):
    """How much of each opening frame carries picture: share of non-black pixels and share of pixels on a visible edge. A small object on black or a flat field is a scroll-past even when it is not black."""
    g = GATES['hook']; lum = GATES['bars']['luma']; step = g['edge_step']; area, detail = [], []
    if not frames: return None
    for fr in frames:
        area.append(sum(1 for p in fr if p > lum) / len(fr))
        e = sum(1 for y in range(h) for p, q in zip(fr[y * w:(y + 1) * w], fr[y * w + 1:(y + 1) * w]) if abs(p - q) > step)
        e += sum(1 for p, q in zip(fr, fr[w:]) if abs(p - q) > step)
        detail.append(e / (2 * len(fr)))
    mid = lambda xs: sorted(xs)[len(xs) // 2]
    return {'frames': len(frames), 'area': round(mid(area), 4), 'detail': round(mid(detail), 4), 'empty': mid(area) < g['min_area'] or mid(detail) < g['min_detail']}


def stroke_rows(w, h, fr):
    """Per row, the share of pixels where a bright stroke meets a dark outline within gap_px: the signature of burned-in subtitle glyphs."""
    s = GATES['subtitles']; hi, lo, gap = s['hi'], s['lo'], s['gap_px']; out = []
    for y in range(h):
        row = fr[y * w:(y + 1) * w]
        out.append(sum(1 for p, q in zip(row, row[gap:]) if (p >= hi and q <= lo) or (p <= lo and q >= hi)) / max(1, w - gap))
    return out


def subtitle_band(w, h, frames):
    """Burned-in text in the bottom band: a short run of rows with far more bright/dark strokes than the rest of the picture, at a stable height, on many frames. Content that changes between frames reads as subtitles; content that never changes reads as a caption bar or watermark."""
    s = GATES['subtitles']; top = int(h * (1 - s['band'])); lo_rows, hi_rows = max(2, round(s['min_rows'] * h)), max(3, round(s['max_rows'] * h)); hits = []
    for n, fr in enumerate(frames):
        rows = stroke_rows(w, h, fr); upper = sorted(rows[:top]); base = upper[len(upper) // 2] if upper else 0.0
        floor = max(s['min_score'], s['ratio'] * base); runs = []; start = None; quiet = 0
        for y in range(top, h + 1):
            if y < h and rows[y] > floor:
                start = y if start is None else start; quiet = 0
            elif start is not None:
                quiet += 1
                if quiet > 1 or y == h: runs.append((start, y - quiet + 1)); start = None; quiet = 0
        runs = [r for r in runs if lo_rows <= r[1] - r[0] <= hi_rows]
        if runs:
            a, b = max(runs, key=lambda r: sum(rows[r[0]:r[1]]))
            hits.append((a, b, [1 if any(fr[y * w + x] >= s['hi'] for y in range(a, b)) else 0 for x in range(0, w, 2)]))
    if not frames or len(hits) / len(frames) < s['frame_fraction']: return None
    a = sorted(x[0] for x in hits)[len(hits) // 2]; b = sorted(x[1] for x in hits)[len(hits) // 2]; near = s['drift'] * h
    hits = [x for x in hits if abs(x[0] - a) <= near and abs(x[1] - b) <= near]
    if len(hits) / len(frames) < s['frame_fraction']: return None
    changes = sum(1 for x, y in zip(hits, hits[1:]) if sum(p != q for p, q in zip(x[2], y[2])) / max(1, sum(x[2]) + sum(y[2])) > s['change'])
    return {'frames': len(hits), 'sampled': len(frames), 'rows': [round(a / h, 3), round(b / h, 3)], 'changes': changes, 'kind': 'subtitles' if changes else 'static text'}


def scene_scores(path):
    """Scene-change score of every frame against the one before it; index is the frame number."""
    rc, _, log = run([tool('ffmpeg'), '-hide_banner', '-nostats', '-nostdin', '-i', str(path), '-vf', "select='gte(scene,0)',metadata=print:key=lavfi.scene_score", '-an', '-f', 'null', '-'])
    if rc != 0: return None
    scores = []
    for value in re.findall(r'lavfi\.scene_score=([\d.]+)', log): scores.append(float(value))
    return scores or None


def match_cuts(scores, cuts, fps):
    """A planned cut is confirmed by a strong scene change on its frame or a neighbour. Cuts between similar shots score no higher than fast motion, so an unconfirmed cut is not evidence of a missing one; a strong change elsewhere is. When the strongest change sits beside the planned frame there is a single odd frame at the join; the score of the frame after a strong change is damped by the filter, so only the position of the peak is trusted."""
    cfg = GATES['cuts']; high = cfg['scene']; reach = int(cfg['tolerance_frames']); planned = [round(c * fps) for c in cuts]; out = {'planned': len(cuts), 'confirmed': 0, 'unconfirmed': [], 'shifted': [], 'extra': []}
    for c, t in zip(planned, cuts):
        near = [n for n in range(c - reach, c + reach + 1) if 0 < n < len(scores)]; best = max(near, key=lambda n: scores[n], default=None)
        if best is None or scores[best] < high: out['unconfirmed'].append(round(t, 3)); continue
        out['confirmed'] += 1
        if best != c: out['shifted'].append({'cut': round(t, 3), 'frames': best - c})
    out['extra'] = [round(n / fps, 3) for n, s in enumerate(scores) if n and s >= high and all(abs(n - c) > reach for c in planned)]
    return out


def build_spec(target=None, spec=None, plan=None, upload=None):
    out = {}
    if plan:
        shots = plan.get('shots', []); sound = plan.get('audio') or {}
        out.update({k: plan[k] for k in ('target', 'width', 'height', 'fps', 'duration', 'waivers') if k in plan})
        out['fill'] = 'required' if all(s.get('fit', plan.get('fit', 'fill')) == 'fill' for s in shots) else 'designed'
        out['cuts'] = [s['start'] for s in shots[1:] if s.get('transition', 'cut') == 'cut']
        out['sound'] = 'required' if sound.get('file') else 'silent'
        if 'target_lufs' in sound: out['target_lufs'] = sound['target_lufs']
    out.update(spec or {})
    if target: out['target'] = target
    if upload: out['upload'] = upload
    if out.get('upload'):
        routes = PLATFORMS.get('_uploads', {}); name = str(out['upload'])
        if name.startswith('_') or name not in routes: raise ValueError('unknown upload route: %s' % name)
        out['max_mb'] = min(x for x in (out.get('max_mb'), routes[name]['max_mb']) if x)
    return {**profile(out['target']), **out} if out.get('target') else out


def budget(max_mb, seconds):
    """Video bitrate that fits max_mb after the audio track and a container margin: total kbps = MB * 8000 * margin / seconds."""
    s = GATES['size']
    if not seconds: return {}
    return {'suggest_video_kbps': max(0, int(max_mb * 8000 * s['bitrate_margin'] / seconds - s['audio_kbps'])), 'audio_kbps': s['audio_kbps']}


def inspect(path, spec):
    g = GATES; facts = probe(path); v, a, dur = facts['video'], facts['audio'], facts['duration']; out = []
    add = lambda *args, **kw: out.append(check(*args, **kw))
    def done():
        waive(out, spec.get('waivers'), FIXED)
        return {'verdict': verdict(out), 'file': facts['file'], 'sha256': facts['sha256'], 'checks': out, 'facts': facts, 'spec': spec, 'gates': {k: x for k, x in g.items() if k != '_note'}, 'not_checked': NOT_CHECKED, 'authorization': False}
    if facts['bytes'] < g['file']['min_bytes'] or not facts['readable'] or not dur:
        add('FILE', 'BLOCK', 'Stub or unreadable file; the render did not complete.', bytes=facts['bytes'], duration=dur); return done()
    add('FILE', 'PASS', 'Container readable.', bytes=facts['bytes'], duration=dur)
    if not v: add('STREAMS', 'BLOCK', 'No video stream.'); return done()
    sound = spec.get('sound')
    if a: add('STREAMS', 'PASS', 'Video and audio streams present.')
    else: add('STREAMS', 'BLOCK' if sound == 'required' else 'WARN', 'No audio stream; several feeds reject or mishandle video-only files. Mux the track, or a silent one when music is added at posting.')
    got = [v['display_width'], v['display_height']]; want = [spec.get('width'), spec.get('height')]
    if not all(want): add('DIMENSIONS', 'UNKNOWN', 'No target size supplied; pass --target, --spec or --plan.', got=got)
    elif got != want: add('DIMENSIONS', 'BLOCK', 'Frame size differs from the target.', got=got, want=want)
    else: add('DIMENSIONS', 'PASS', 'Frame size matches the target.', got=got)
    if abs(v['sar'] - 1) > 0.001: add('PIXELS', 'WARN', 'Non-square pixels; add setsar=1 after scaling.', sar=v['sar'])
    fps, base = v['fps'], v['base_fps']; allowed = spec.get('fps'); allowed = allowed if isinstance(allowed, list) else [allowed] if allowed else []
    if not fps: add('FPS', 'UNKNOWN', 'Frame rate not reported.')
    elif base and abs(fps - base) / base > g['fps']['vfr_tolerance']: add('FPS', 'WARN', 'Variable frame rate; conform with -fps_mode cfr before captioning or cutting.', average=round(fps, 3), base=round(base, 3))
    elif allowed and not any(abs(fps - f) / f < 0.002 for f in allowed): add('FPS', 'BLOCK' if len(allowed) == 1 else 'WARN', 'Frame rate differs from the target.', got=round(fps, 3), want=allowed)
    else: add('FPS', 'PASS', 'Constant frame rate.', fps=round(fps, 3))
    codec = []
    if spec.get('pix_fmts') and v['pix_fmt'] not in spec['pix_fmts']: codec.append(check('CODEC', 'BLOCK', 'Pixel format will not play on many phones; encode with -pix_fmt %s.' % spec['pix_fmts'][0], got=v['pix_fmt']))
    if spec.get('video_codecs') and v['codec'] not in spec['video_codecs']: codec.append(check('CODEC', 'WARN', 'Video codec outside the delivery profile.', got=v['codec'], want=spec['video_codecs']))
    if a and spec.get('audio_codecs') and a['codec'] not in spec['audio_codecs']: codec.append(check('CODEC', 'WARN', 'Audio codec outside the delivery profile.', got=a['codec'], want=spec['audio_codecs']))
    out += codec or [check('CODEC', 'PASS', 'Codecs and pixel format fit the profile.', video=v['codec'], pix_fmt=v['pix_fmt'], audio=a and a['codec'])]
    if facts['faststart'] is False: add('FASTSTART', 'WARN', 'moov atom is after the media data; remux with -movflags +faststart.')
    elif facts['faststart']: add('FASTSTART', 'PASS', 'moov atom precedes media data.')
    mb = facts['bytes'] / 1e6
    if spec.get('max_mb') and mb > spec['max_mb']: add('SIZE', 'BLOCK', 'File exceeds the %s limit. Re-encode a two-pass copy at the suggested video bitrate; keep the master.' % ('upload route' if spec.get('upload') else 'size'), mb=round(mb, 1), max_mb=spec['max_mb'], upload=spec.get('upload'), **budget(spec['max_mb'], dur))
    elif mb > g['size']['warn_mb']: add('SIZE', 'WARN', 'Large file; browser uploads stall on big masters. Keep the master and upload a re-encoded copy.', mb=round(mb, 1))
    else: add('SIZE', 'PASS', 'File size is practical to upload.', mb=round(mb, 1))
    if spec.get('duration') is not None:
        ok = abs(dur - spec['duration']) <= g['duration']['tolerance_s']
        add('DURATION', 'PASS' if ok else 'BLOCK', 'Duration matches the plan.' if ok else 'Duration differs from the plan; a segment is missing, short or repeated.', got=round(dur, 3), want=spec['duration'])
    if spec.get('max_duration') and dur > spec['max_duration']: add('DURATION_LIMIT', 'WARN', 'Longer than the profile limit (heuristic; confirm the current limit).', got=round(dur, 3), limit=spec['max_duration'])
    if a and v['duration'] and a['duration']:
        gap = abs(v['duration'] - a['duration']); level = 'BLOCK' if gap > g['av_sync']['block_s'] else 'WARN' if gap > g['av_sync']['warn_s'] else 'PASS'
        add('AV_LENGTH', level, 'Audio and video stream lengths %s.' % ('agree' if level == 'PASS' else 'differ; the tail is cut or padded'), video=round(v['duration'], 3), audio=round(a['duration'], 3))
    seen = detect(path, facts)
    if seen is None: add('DETECT', 'UNKNOWN', 'ffmpeg analysis pass failed; black, freeze and loudness were not measured.')
    else:
        opening = [s for s in seen['black'] if s[0] <= 0.05 and s[1] - s[0] >= g['black']['open_s']]; inner = [s for s in seen['black'] if s[0] > 0.05]
        if opening: add('OPENING', 'BLOCK', 'Opens on black. The first frame is the hook and the default thumbnail.', seconds=opening[0][1])
        else:
            hook = emptiness(*sample(path, facts, g['hook']['frames'], g['sample']['detail_long_side'], until=g['hook']['seconds']))
            if hook is None: add('OPENING', 'UNKNOWN', 'First frame is not black, but the opening could not be sampled.')
            elif hook['empty']: add('OPENING', 'WARN', 'The first %s s is nearly empty: picture covers %d%% of the frame with %.1f%% edge detail. A small object on black or a flat field is a scroll-past; open on the subject.' % (g['hook']['seconds'], round(hook['area'] * 100), hook['detail'] * 100), **hook)
            else: add('OPENING', 'PASS', 'Opening is not black and carries picture.', **hook)
        if sum(e - s for s, e in inner) >= g['black']['inner_s']: add('BLACK', 'WARN', 'Black spans inside the video; confirm each is intended.', spans=inner[:12])
        else: add('BLACK', 'PASS', 'No unexplained black spans.', spans=inner[:12])
        frozen = sum(e - s for s, e in seen['freeze']); held = [s for s in seen['freeze'] if s[1] - s[0] >= g['freeze']['warn_s']]
        if frozen / dur >= g['freeze']['block_fraction']: add('FREEZE', 'BLOCK', 'The picture never moves.', frozen_s=round(frozen, 2))
        elif held: add('FREEZE', 'WARN', 'Held frames; confirm each is an intended hold and not a missing clip.', spans=held[:12])
        else: add('FREEZE', 'PASS', 'No frozen spans.')
        if a:
            lufs, peak = seen['lufs'], seen['true_peak']; cfg = g['loudness']; target = spec.get('target_lufs', cfg['target_lufs']); quiet = lufs is not None and lufs <= cfg['silent_below_lufs']
            if not seen['measured_audio'] or lufs is None: add('LOUDNESS', 'UNKNOWN', 'Loudness was not measured.')
            elif sound == 'silent': add('LOUDNESS', 'PASS' if quiet else 'WARN', 'Silent track, as planned.' if quiet else 'The plan says silent but the track carries audio.', lufs=lufs)
            elif quiet: add('LOUDNESS', 'BLOCK', 'The audio track is silent.', lufs=lufs)
            elif abs(lufs - target) > cfg['tolerance_lu']: add('LOUDNESS', 'WARN', 'Integrated loudness is off target; normalise with two-pass loudnorm and measure the muxed file again.', lufs=lufs, target=target, true_peak=peak)
            elif peak is not None and peak > cfg['true_peak_max']: add('LOUDNESS', 'WARN', 'True peak too high; lossy transcodes will clip.', lufs=lufs, true_peak=peak, limit=cfg['true_peak_max'])
            else: add('LOUDNESS', 'PASS', 'Loudness and true peak on target.', lufs=lufs, true_peak=peak, target=target)
            gaps = [s for s in seen['silence'] if s[1] - s[0] >= g['silence']['warn_s']]
            if sound != 'silent' and not quiet: add('SILENCE', 'WARN' if gaps else 'PASS', 'Silent gaps in the audio; confirm each is intended.' if gaps else 'No silent gaps.', spans=gaps[:12])
    w, h, frames = sample(path, facts, g['sample']['frames'], g['sample']['long_side'])
    if len(frames) < 2: add('PICTURE', 'UNKNOWN', 'Could not sample frames; bars and padding were not measured.')
    else:
        pic = picture(w, h, frames); bars = pic['bars']
        if bars['fraction'] > g['bars']['frame_fraction']:
            sure = bars['consistency'] >= g['bars']['consistency']
            add('BARS', 'BLOCK' if sure else 'WARN', ('Black bars: the picture fills %d%% of the frame. Reframe or crop to fill.' if sure else 'Dark edges on many frames (picture area about %d%%); look at the contact sheet.') % round(bars['fill'] * 100), frames=bars['frames'], sampled=pic['frames'], axis=bars['axis'], fill=round(bars['fill'], 3))
        else: add('BARS', 'PASS', 'No black bars.', sampled=pic['frames'])
        static = pic['static']; soft = soft_bands(*sample(path, facts, g['sample']['detail_frames'], g['sample']['detail_long_side']))
        if static is None: add('PADDING', 'UNKNOWN', 'No motion between sampled frames; padding cannot be told apart from picture.', motion=pic['motion'])
        elif static['fill'] < 1: add('PADDING', 'BLOCK' if spec.get('fill') == 'required' else 'WARN', 'Static bands around the picture, which fills %d%% of the frame. A clip padded into the frame must be reframed; a designed layout needs a waiver or fit other than fill.' % round(static['fill'] * 100), **static)
        elif soft: add('PADDING', 'WARN', 'Low-detail bands at the edges on %d of %d sampled frames (blurred or gradient fill suspected); picture area about %d%%.' % (soft['frames'], soft['sampled'], round(soft['fill'] * 100)), **soft)
        else: add('PADDING', 'PASS', 'Moving picture reaches every edge.')
        subs = subtitle_band(*sample(path, facts, g['subtitles']['frames'], g['sample']['detail_long_side']))
        if subs: add('SUBTITLES', 'WARN', ('Likely burned-in subtitles in the bottom band (rows %d%%-%d%% of the height, text changed %d times across the sample). Crop above them or pick another source.' if subs['kind'] == 'subtitles' else 'Unchanging text in the bottom band (rows %d%%-%d%%, %d changes): a caption bar or watermark. Crop it or confirm it is yours.') % (round(subs['rows'][0] * 100), round(subs['rows'][1] * 100), subs['changes']), **subs)
        else: add('SUBTITLES', 'PASS', 'No stable text found in the bottom %d%% of the frame.' % round(g['subtitles']['band'] * 100))
    if spec.get('cuts'):
        scores = scene_scores(path)
        if scores is None: add('CUTS', 'UNKNOWN', 'Scene detection failed.')
        else:
            m = match_cuts(scores, spec['cuts'], v['fps'] or 30.0); why = []
            if m['extra']: why.append('scene changes inside shots (a source range spans a cut, or the timeline drifted)')
            if m['shifted']: why.append('cuts landing a frame early or late (a stray frame from the neighbouring source shot)')
            if m['confirmed'] < g['cuts']['min_confirmed'] * m['planned']: why.append('most planned cuts not found (drift, or soft transitions)')
            for key in ('unconfirmed', 'shifted', 'extra'): m[key] = m[key][:20]
            add('CUTS', 'WARN' if why else 'PASS', ('Rendered cuts differ from the plan: %s.' % '; '.join(why)) if why else 'No scene change away from a planned cut. Unconfirmed cuts join shots too similar to tell from motion; look at them on the sheet.', **m)
    tags = ' '.join(str(x) for k, x in facts['tags'].items() if k.lower() in ('title', 'comment', 'description', 'artist', 'copyright'))
    out += lint_text('Container metadata', tags)
    return done()


def sheet(path, out, times=None, count=12, cols=4, guides=None, subtitles=False):
    facts = probe(path); v = facts['video']
    if not v or not facts['duration']: raise ValueError('no video stream')
    fps = v['fps'] or 30.0; last = (v['frames'] or int(facts['duration'] * fps)) - 1
    times = times or [facts['duration'] * (i + 0.5) / count for i in range(count)]
    picks = sorted({max(0, min(last, round(t * fps))) for t in times}); rows = -(-len(picks) // cols); chain = ["select='%s'" % '+'.join('eq(n,%d)' % n for n in picks)]
    if guides:
        s = profile(guides)['safe']; W, H = v['display_width'], v['display_height']
        chain.append('drawbox=x=%d:y=%d:w=%d:h=%d:color=lime@0.9:t=%d' % (W * s['left'], H * s['top'], W * (1 - s['left'] - s['right']), H * (1 - s['top'] - s['bottom']), max(4, W // 180)))
    band = None
    if subtitles:
        W, H = v['display_width'], v['display_height']; band = subtitle_band(*sample(path, facts, GATES['subtitles']['frames'], GATES['sample']['detail_long_side']))
        top, bottom = (band['rows'][0], band['rows'][1]) if band else (1 - GATES['subtitles']['band'], 1.0)
        pad = 0.03 if band else 0.0; y0 = max(0.0, top - pad); y1 = min(1.0, bottom + pad)
        chain.append('drawbox=x=0:y=%d:w=%d:h=%d:color=%s:t=%d' % (H * y0, W, max(2, H * (y1 - y0)), 'red@0.9' if band else 'yellow@0.6', max(3, W // 240)))
    chain += ['scale=%d:-2' % (360 if v['display_height'] > v['display_width'] else 480), 'tile=%dx%d:padding=6:margin=6' % (cols, rows)]
    rc, _, log = run([tool('ffmpeg'), '-hide_banner', '-loglevel', 'error', '-nostdin', '-y', '-i', str(path), '-vf', ','.join(chain), '-frames:v', '1', '-update', '1', str(out)])
    if rc != 0 or not Path(out).is_file(): raise ValueError('contact sheet failed: ' + log.strip()[-300:])
    result = {'sheet': str(out), 'sha256': facts['sha256'], 'tiles': [{'index': i, 'row': i // cols + 1, 'col': i % cols + 1, 'time': round(n / fps, 3)} for i, n in enumerate(picks)], 'guides': guides, 'note': 'A sheet shows %d of %d frames. Looking at it supports claims about those frames only, not motion or audio.' % (len(picks), last + 1)}
    if subtitles: result['subtitles'] = band or {'found': False, 'scanned_rows': [round(1 - GATES['subtitles']['band'], 3), 1.0], 'legend': 'yellow box: band scanned, nothing found'}
    if band: band['legend'] = 'red box: detected text band'
    return result


def strip(path, out, until=5.0, count=8):
    """Hook strip for reviewers: count frames evenly across the first `until` seconds, in one row."""
    facts = probe(path)
    if not facts['duration']: raise ValueError('no duration')
    span = min(float(until), facts['duration'])
    if span <= 0 or count < 1: raise ValueError('until and count must be positive')
    r = sheet(path, out, [span * (i + 0.5) / count for i in range(count)], count, count)
    r['note'] = 'Hook strip: %d frames across the first %.2f s. It shows the opening, not its motion or sound.' % (len(r['tiles']), span)
    return r


LENSES = ('hook', 'story', 'lore')


def panel(data):
    """Judge panel aggregation: rank variants by the sum of lens scores, break ties on the hook lens; any reported factual error turns the verdict to REVIEW."""
    scores = {}; errors = []; out = []
    for review in data.get('reviews') or []:
        lens = review.get('lens')
        if lens not in LENSES: raise ValueError('lens must be one of %s' % ', '.join(LENSES))
        for variant, score in (review.get('scores') or {}).items():
            score = num(score)
            if score is None or not 0 <= score <= 10: raise ValueError('score for %s from %s must be 0-10' % (variant, lens))
            scores.setdefault(variant, {})[lens] = score
        errors += [{'lens': lens, **e} if isinstance(e, dict) else {'lens': lens, 'note': str(e)} for e in review.get('errors') or []]
    if not scores: raise ValueError('no reviews with scores')
    missing = sorted({lens for lens in LENSES} - {r.get('lens') for r in data.get('reviews') or []})
    rank = sorted(scores, key=lambda k: (-sum(scores[k].values()), -scores[k].get('hook', 0), k))
    table = [{'variant': k, 'total': sum(scores[k].values()), **scores[k]} for k in rank]
    if missing: out.append(check('PANEL_LENSES', 'UNKNOWN', 'Lenses with no reviewer: %s.' % ', '.join(missing)))
    if errors: out.append(check('PANEL_FACTS', 'WARN', 'Reviewers flagged factual or lore errors; fix them before posting, whatever the scores say.', errors=errors[:20]))
    else: out.append(check('PANEL_FACTS', 'PASS', 'No factual errors flagged.'))
    return {'verdict': verdict(out), 'winner': rank[0], 'ranking': table, 'rule': 'sum of lens scores; ties go to the higher hook score', 'checks': out, 'authorization': False}


def strings(node):
    if isinstance(node, str): yield node
    elif isinstance(node, dict):
        for value in node.values(): yield from strings(value)
    elif isinstance(node, list):
        for value in node: yield from strings(value)


def lint_file(path, duration=None):
    text = Path(path).read_text(encoding='utf-8', errors='replace')
    if str(path).lower().endswith(('.srt', '.vtt')): out = lint_captions(parse_srt(text), duration)
    else:
        try: text = '\n'.join(strings(json.loads(text))) if str(path).lower().endswith('.json') else text
        except ValueError: pass
        out = lint_text(Path(path).name, text) or [check('TEXT', 'PASS', 'No mis-decoded text or placeholders.')]
    return {'verdict': verdict(out), 'file': str(path), 'checks': out, 'authorization': False}


def pack(data, base):
    """Publication pack: the file about to be posted must be the file that was verified and approved."""
    out = []; add = lambda *args, **kw: out.append(check(*args, **kw)); media = base / str(data.get('file', '')); report = base / str(data.get('report', ''))
    if not data.get('file') or not media.is_file(): add('PACK_FILE', 'BLOCK', 'Media file missing.'); return {'verdict': 'BLOCK', 'checks': out, 'authorization': False}
    digest = sha256(media); add('PACK_FILE', 'PASS', 'Media file present.', sha256=digest)
    try: seen = json.loads(report.read_text(encoding='utf-8')) if data.get('report') else None
    except (OSError, ValueError): seen = None
    if not seen: add('PACK_REPORT', 'BLOCK', 'No verification report for this file; run verify.py check first.')
    elif seen.get('sha256') != digest: add('PACK_REPORT', 'BLOCK', 'The report describes a different file; the media changed after it was verified.')
    elif seen.get('verdict') == 'BLOCK': add('PACK_REPORT', 'BLOCK', 'The verification report is BLOCK.')
    else: add('PACK_REPORT', 'PASS' if seen.get('verdict') == 'READY_FOR_REVIEW' else 'WARN', 'Report matches the file; verdict %s.' % seen.get('verdict'))
    look = data.get('viewed') or {}
    if look.get('sha256') == digest and look.get('by') and look.get('how'): add('PACK_VIEWED', 'PASS', 'Viewing recorded for this exact file.', by=look['by'], how=look['how'])
    else: add('PACK_VIEWED', 'UNKNOWN', 'No record that anyone watched this exact file; record who, how (full playback, contact sheet, audio heard or only measured) and its sha256.')
    ok = data.get('approval') or {}
    if ok.get('confirmed') is True and ok.get('sha256') == digest and ok.get('by'): add('PACK_APPROVAL', 'PASS', 'Owner approval recorded for this exact file.', by=ok['by'])
    else: add('PACK_APPROVAL', 'UNKNOWN', 'No owner approval bound to this file hash; a new export needs a new approval.')
    out += lint_rights(data.get('rights'), 'PACK_RIGHTS')
    tags = data.get('hashtags') or []
    if any(not isinstance(t, str) or not re.fullmatch(r'#\w+', t) for t in tags) or len({str(t).lower() for t in tags}) != len(tags): add('PACK_TAGS', 'WARN', 'Hashtags must be unique single words starting with #.')
    out += lint_text('Title, description and credits', '\n'.join(strings({k: data.get(k) for k in ('title', 'description', 'caption', 'credits', 'hashtags')})))
    if not str(data.get('title') or data.get('caption') or '').strip(): add('PACK_TEXT', 'WARN', 'No title or caption.')
    waive(out, data.get('waivers'), FIXED)
    return {'verdict': verdict(out), 'file': str(media), 'sha256': digest, 'checks': out, 'note': 'A pack records evidence. It never authorises posting; the owner posts or gives a fresh instruction.', 'authorization': False}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__); sub = p.add_subparsers(dest='command', required=True)
    sub.add_parser('probe').add_argument('video')
    c = sub.add_parser('check'); c.add_argument('video'); c.add_argument('--target'); c.add_argument('--spec'); c.add_argument('--plan'); c.add_argument('--out')
    c.add_argument('--upload')
    s = sub.add_parser('sheet'); s.add_argument('video'); s.add_argument('image'); s.add_argument('--plan'); s.add_argument('--count', type=int, default=12); s.add_argument('--cols', type=int, default=4); s.add_argument('--guides'); s.add_argument('--subtitles', action='store_true')
    k = sub.add_parser('strip'); k.add_argument('video'); k.add_argument('image'); k.add_argument('--until', type=float, default=5.0); k.add_argument('--count', type=int, default=8)
    sub.add_parser('panel').add_argument('input')
    t = sub.add_parser('text'); t.add_argument('files', nargs='+'); t.add_argument('--duration', type=float)
    sub.add_parser('pack').add_argument('input')
    a = p.parse_args(argv); load = lambda path: json.loads(Path(path).read_text(encoding='utf-8')) if path else None
    try:
        if a.command == 'probe': out = probe(a.video)
        elif a.command == 'check':
            out = inspect(a.video, build_spec(a.target, load(a.spec), load(a.plan), a.upload))
            if a.out: Path(a.out).write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding='utf-8')
        elif a.command == 'sheet':
            plan = load(a.plan); out = sheet(a.video, a.image, [(x['start'] + x['end']) / 2 for x in plan['shots']] if plan else None, a.count, a.cols, a.guides, a.subtitles)
        elif a.command == 'strip': out = strip(a.video, a.image, a.until, a.count)
        elif a.command == 'panel': out = panel(load(a.input))
        elif a.command == 'text':
            parts = [lint_file(f, a.duration) for f in a.files]; out = {'verdict': verdict([c for r in parts for c in r['checks']]), 'files': parts, 'authorization': False}
        else: out = pack(load(a.input), Path(a.input).resolve().parent)
    except (ValueError, KeyError, TypeError, ArithmeticError, AttributeError, OSError, subprocess.SubprocessError) as e:
        print(json.dumps({'status': 'INVALID', 'error': str(e)})); return 2
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 1 if out.get('verdict') == 'BLOCK' else 0


if __name__ == '__main__': sys.exit(main())
