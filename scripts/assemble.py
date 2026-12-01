#!/usr/bin/env python3
"""VideoGuard 5.1 rough-cut assembler: one edit plan in, one verified delivery file out. Cuts, speed, framing and one audio bed; effects belong to your editing engine."""
import argparse, hashlib, json, re, subprocess, sys
from pathlib import Path
from gates import GATES
import plan as planner
from verify import build_spec, inspect, probe, run, tool

STILLS = ('.png', '.jpg', '.jpeg', '.webp', '.bmp')


def framing(fit, w, h, focus):
    if fit == 'pad': return 'scale=%d:%d:force_original_aspect_ratio=decrease,pad=%d:%d:(ow-iw)/2:(oh-ih)/2:black' % (w, h, w, h)
    if fit == 'blur': return 'split[a][b];[a]scale=%d:%d:force_original_aspect_ratio=increase,crop=%d:%d,gblur=sigma=%d,eq=brightness=-0.12[bg];[b]scale=%d:%d:force_original_aspect_ratio=decrease[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2' % (w, h, w, h, max(8, w // 36), w, h)
    return 'scale=%d:%d:force_original_aspect_ratio=increase,crop=%d:%d:(iw-%d)*%s:(ih-%d)*%s' % (w, h, w, h, w, focus[0], h, focus[1])


def segment(shot, plan, source, work, index):
    w, h, fps = plan['width'], plan['height'], plan['fps']; frames = round((float(shot['end']) - float(shot['start'])) * fps); still = source.suffix.lower() in STILLS
    rate = (float(shot['out']) - float(shot['in'])) / (float(shot['end']) - float(shot['start'])) if shot.get('ramp') else float(shot.get('speed', 1))
    fit = shot.get('fit', plan.get('fit', 'fill')); focus = [min(1.0, max(0.0, float(n))) for n in shot.get('focus', [0.5, 0.5])]; stat = source.stat()
    key = hashlib.sha256(json.dumps([str(source), stat.st_size, stat.st_mtime_ns, shot.get('in'), frames, rate, fit, focus, w, h, fps]).encode()).hexdigest()[:12]
    out = work / ('seg-%03d-%s.mp4' % (index, key))
    if not (out.is_file() and (probe(out)['video'] or {}).get('frames') == frames):
        chain = ','.join(['setpts=(PTS-STARTPTS)/%s' % rate, 'fps=%s' % fps, framing(fit, w, h, focus), 'setsar=1', 'format=yuv420p'])
        feed = ['-loop', '1', '-framerate', str(fps), '-i', str(source)] if still else ['-ss', '%.6f' % float(shot['in']), '-i', str(source)]
        rc, _, log = run([tool('ffmpeg'), '-hide_banner', '-loglevel', 'error', '-nostdin', '-y'] + feed + ['-vf', chain, '-frames:v', str(frames), '-an', '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '12', '-pix_fmt', 'yuv420p', str(out)])
        made = (probe(out)['video'] or {}).get('frames') if rc == 0 and out.is_file() else None
        if made != frames: raise ValueError('shot %s rendered %s of %d frames; the source ends early or the range is wrong. %s' % (shot['id'], made, frames, log.strip()[-200:]))
    return out


def loudnorm(audio, start, duration, target):
    """Two-pass: a single pass is dynamic and pumps music."""
    base = 'loudnorm=I=%s:TP=-1.5:LRA=11' % target
    _, _, log = run([tool('ffmpeg'), '-hide_banner', '-nostats', '-nostdin', '-ss', str(start), '-t', str(duration), '-i', str(audio), '-vn', '-af', base + ':print_format=json', '-f', 'null', '-'])
    found = re.findall(r'\{[^{}]*"input_i"[^{}]*\}', log)
    try: m = json.loads(found[-1]); float(m['input_i']); return base + ':measured_I=%s:measured_TP=%s:measured_LRA=%s:measured_thresh=%s:offset=%s:linear=true' % (m['input_i'], m['input_tp'], m['input_lra'], m['input_thresh'], m['target_offset'])
    except (IndexError, KeyError, ValueError): return base


def assemble(plan_path, out, work=None, dry_run=False):
    plan_path = Path(plan_path).resolve(); plan = json.loads(plan_path.read_text(encoding='utf-8')); root = plan_path.parent; out = Path(out).resolve()
    spec = build_spec(plan=plan); plan = {**plan, 'width': spec.get('width'), 'height': spec.get('height')}
    lint = planner.lint(plan)
    if lint['verdict'] == 'BLOCK': return {'verdict': 'BLOCK', 'stage': 'plan', 'plan': lint, 'authorization': False}
    missing = [s['id'] for s in plan['shots'] if not (root / str(s.get('source', ''))).is_file()]
    if missing: raise ValueError('source file missing for shots: ' + ', '.join(missing))
    if dry_run: return {'verdict': lint['verdict'], 'stage': 'dry-run', 'plan': lint, 'authorization': False}
    work = Path(work).resolve() if work else out.parent / (out.stem + '.work'); work.mkdir(parents=True, exist_ok=True)
    parts = [segment(s, plan, root / s['source'], work, i) for i, s in enumerate(plan['shots'], 1)]
    listing = work / 'concat.txt'; listing.write_text(''.join("file '%s'\n" % p.as_posix().replace("'", "'\\''") for p in parts), encoding='utf-8')
    sound = plan.get('audio') or {}; duration = lint['duration']; cmd = [tool('ffmpeg'), '-hide_banner', '-loglevel', 'error', '-nostdin', '-y', '-f', 'concat', '-safe', '0', '-i', str(listing)]
    if sound.get('file'):
        track = root / sound['file']; start = float(sound.get('start', 0)); fade = min(float(sound.get('fade_out', 0.3)), duration / 2)
        if not track.is_file(): raise ValueError('audio file missing: %s' % track)
        chain = loudnorm(track, start, duration, sound.get('target_lufs', GATES['loudness']['target_lufs'])) + ',apad,afade=t=out:st=%.3f:d=%.3f' % (duration - fade, fade)
        cmd += ['-ss', str(start), '-i', str(track), '-af', chain]
    else: cmd += ['-f', 'lavfi', '-i', 'anullsrc=r=48000:cl=stereo']
    cmd += ['-map', '0:v:0', '-map', '1:a:0', '-t', '%.6f' % duration, '-c:v', 'libx264', '-preset', 'medium', '-crf', '18', '-pix_fmt', 'yuv420p', '-r', str(plan['fps']), '-c:a', 'aac', '-b:a', '192k', '-ar', '48000', '-movflags', '+faststart', str(out)]
    rc, _, log = run(cmd)
    if rc != 0: raise ValueError('final encode failed: ' + log.strip()[-300:])
    report = inspect(out, spec); target = out.with_suffix('.report.json'); target.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    return {'verdict': report['verdict'], 'stage': 'verified', 'file': str(out), 'sha256': report['sha256'], 'report': str(target), 'problems': [c for c in report['checks'] if c['level'] not in ('PASS', 'WAIVED')], 'plan': {'verdict': lint['verdict'], 'problems': [c for c in lint['checks'] if c['level'] != 'PASS']}, 'not_checked': report['not_checked'], 'authorization': False}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__); p.add_argument('plan'); p.add_argument('out'); p.add_argument('--work'); p.add_argument('--dry-run', action='store_true'); a = p.parse_args(argv)
    try: out = assemble(a.plan, a.out, a.work, a.dry_run)
    except (ValueError, KeyError, TypeError, ArithmeticError, AttributeError, OSError, subprocess.SubprocessError) as e:
        print(json.dumps({'status': 'INVALID', 'error': str(e)})); return 2
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 1 if out['verdict'] == 'BLOCK' else 0


if __name__ == '__main__': sys.exit(main())
