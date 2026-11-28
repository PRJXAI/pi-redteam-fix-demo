#!/usr/bin/env python3
"""Local delivery journal. No network, application-code edits or assessment execution."""
import argparse
import hashlib
import ipaddress
import json
import os
import re
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path.cwd() / '.fix-runs'
NEXT = {
    'planning': 'Finish FIXPLAN.md, then show the plan for review.',
    'planned': '/fixes apply',
    'no-fixes': 'No eligible fixes. Use /fixes new when new evidence is available.',
    'delivering': 'Inspect FIXREPORT.md and retained worktrees before resuming; do not repeat completed steps.',
    'shipped': '/fixes review "<independent report path>"',
    'verified': 'Done. Use /fixes new for another assessment.',
    'follow-up': 'Review the outstanding rows in FIXREPORT.md; use /fixes new for a separate delivery.',
}


def git(repo, *args):
    return subprocess.run(['git', '-C', str(repo), *args], check=True,
                          stdout=subprocess.PIPE, text=True).stdout.strip()


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def now():
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def one(paths, missing, kind):
    if not paths:
        raise ValueError(missing)
    if len(paths) > 1:
        raise ValueError('Multiple ' + kind + '; choose explicitly with /fixes "REPO" "FINDINGS":\n' +
                         '\n'.join(str(p) for p in paths))
    return paths[0]


def inputs(repo, findings):
    cwd = Path.cwd()
    if repo is None:
        repo = one([p for p in (cwd / 'juice-shop', cwd.parent / 'juice-shop') if p.is_dir()],
                   'No checkout found. Supply /fixes "REPO" or clone juice-shop/juice-shop into ../juice-shop.', 'checkouts')
    repo = Path(repo).resolve(strict=True)
    if repo != Path(git(repo, 'rev-parse', '--show-toplevel')) or json.loads((repo / 'package.json').read_text()).get('name') != 'juice-shop':
        raise ValueError('Expected the root of a Juice Shop source checkout.')
    if ROOT == repo or repo in ROOT.parents:
        raise ValueError('Run from a review workspace outside the application checkout.')
    if findings is None:
        # report + evidence + findings in the same run are ONE assessment.
        locations = [cwd, *sorted((cwd / 'redteam').glob('*'))]
        matches = []
        for p in locations:
            summaries = sorted(f for f in p.glob('FIX-INTAKE*.md') if f.is_file())
            if summaries:
                matches.extend(summaries)
            elif (p / 'report.md').is_file():
                matches.append(p / 'report.md')
            elif any(any(f.is_file() for f in (p / folder).glob(pattern))
                     for folder, pattern in [('evidence', '*.txt'), ('findings', '*.md')]):
                matches.append(p)
        findings = one(matches, 'No findings yet. Supply a completed assessment report or place evidence/F*.txt in this workspace.', 'assessments')
    findings = Path(findings).resolve(strict=True)
    if not (findings.is_dir() or findings.is_file()):
        raise ValueError('Findings must be a report file or directory.')
    return repo, findings


def snapshot(path):
    return json.loads((path / 'run.json').read_text())


def save(path, state):
    # Never leave half-written state on an interrupted write.
    with tempfile.NamedTemporaryFile(mode='w', dir=path, delete=False) as out:
        json.dump(state, out, indent=2)
        out.write('\n')
    os.replace(out.name, path / 'run.json')


# Two independent workspace model preferences: delivery children never inherit the
# assessment choice, and vice versa. `inherit` is stored as null (omit the override).
MODEL_KEYS = {'delivery': 'model', 'assessment': 'redteam_model'}


def model_config(role='delivery', spec=None):
    path = Path.cwd() / '.pi' / 'fix-delivery.json'
    key = MODEL_KEYS[role]
    cfg = json.loads(path.read_text()) if path.exists() else {}
    if not isinstance(cfg, dict) or not set(cfg) <= set(MODEL_KEYS.values()):
        raise ValueError('Unexpected content in .pi/fix-delivery.json; expected only model and/or redteam_model.')
    for name in MODEL_KEYS.values():
        cfg.setdefault(name, None)
    if spec is not None:
        if spec == 'inherit':
            cfg[key] = None
        elif isinstance(spec, str) and re.fullmatch(r'[\w.-]+/[\w./:+-]+', spec):
            cfg[key] = spec
        else:
            raise ValueError(f'Expected the {role} model as provider/model, or inherit.')
        path.parent.mkdir(exist_ok=True)
        path.write_text(json.dumps(cfg, indent=2) + '\n')
    return cfg


# Child roles come from setup, never from a hand-edited model pin: builtin roles are the
# installed pi-subagents agents, and project agents are provisioned from this skill's bundle.
# The picker's saved preference stays the only model source (per-run override wins).
AGENT_ROLES = {'delivery': ('scout', 'worker', 'reviewer'), 'assessment': ('assessor',)}
PROJECT_AGENTS = {'assessment': ('assessor',)}


def agent_bundle():
    return Path(__file__).resolve().parent.parent / 'agents'


def agent_status():
    agents_dir = Path.cwd() / '.pi' / 'agents'
    bundle = agent_bundle()
    rows = {}
    for names in PROJECT_AGENTS.values():
        for name in names:
            target, source = agents_dir / (name + '.md'), bundle / (name + '.md')
            if target.is_file():
                state = 'provided' if source.is_file() and target.read_bytes() == source.read_bytes() else 'customized'
            else:
                state = 'available' if source.is_file() else 'missing'
            rows[name] = dict(path=str(target), state=state)
    return rows


def provision_agents(role):
    created, agents_dir = [], Path.cwd() / '.pi' / 'agents'
    for name in PROJECT_AGENTS.get(role, ()):
        target, source = agents_dir / (name + '.md'), agent_bundle() / (name + '.md')
        if not target.is_file() and source.is_file():
            agents_dir.mkdir(parents=True, exist_ok=True)
            target.write_text(source.read_text())
            created.append(str(target))
    return created


def check_base(s):
    if git(s['repo'], 'rev-parse', 'HEAD') != s['base'] or git(s['repo'], 'branch', '--show-current') != s['branch']:
        raise ValueError('Delivery branch or HEAD changed since planning. Inspect the checkout and use /fixes new to re-plan.')


def release_receipt(line):
    match = re.fullmatch(
        r'Ready: (?P<url>http://(?:[0-9.]+|\[[0-9a-fA-F:]+\]):[1-9][0-9]{0,4}) '
        r'commit=(?P<sha>[0-9a-f]{40}|[0-9a-f]{64}) image=(?P<image>sha256:[0-9a-f]{64}) '
        r'container=(?P<container>[0-9a-f]{12,64})', line)
    if not match:
        raise ValueError('Expected the complete Ready: line from compose.sh start.')
    host, port = match['url'][len('http://'):].rsplit(':', 1)
    if ipaddress.ip_address(host.strip('[]')).is_unspecified or int(port) > 65535:
        raise ValueError('Expected a readiness receipt with a concrete IP address and valid port.')
    return match.groupdict()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='action', required=True)
    for name, role in (('model', 'delivery'), ('redteam-model', 'assessment')):
        sub.add_parser(name, help=f'Get or set this workspace’s {role} child model').add_argument('spec', nargs='?')
    sub.add_parser('agents', help='Report the child roles setup provides and their model source')
    sub.add_parser('note', help='Record an operator-visible fact in the run journal').add_argument('text')
    sub.add_parser('amend', help='Re-seal an amended plan after the operator acknowledged the change').add_argument('reason')
    for name in ('open', 'new'):
        p = sub.add_parser(name)
        p.add_argument('repo', nargs='?')
        p.add_argument('findings', nargs='?')
    for name in ('status', 'seal', 'begin'):
        sub.add_parser(name)
    sub.add_parser('ship').add_argument('ready', help='Exact Ready: line from compose.sh start')
    review = sub.add_parser('record-review')
    review.add_argument('release_sha')
    review.add_argument('report', type=Path)
    review.add_argument('outcome', choices=['verified', 'follow-up'])
    sub.choices['seal'].add_argument('--no-fixes', action='store_true')
    reserve = sub.add_parser('reserve', help='Reserve the only active child slot before launching')
    reserve.add_argument('role', choices=['plan', 'patch', 'inspect', 'release', 'validation'])
    reserve.add_argument('target', type=Path, help='Source checkout or isolated worktree')
    reserve.add_argument('--finding', default=None)
    attach = sub.add_parser('attach')
    attach.add_argument('async_id')
    attach.add_argument('--artifacts', default=None)
    settle = sub.add_parser('settle', help='Archive a child receipt after checking its terminal state')
    settle.add_argument('async_id', help='Use not-launched only after confirming no child started')
    settle.add_argument('result', choices=['completed', 'failed', 'stopped'])
    for name in ('seal', 'begin', 'ship', 'record-review', 'reserve', 'attach', 'settle', 'note', 'amend'):
        sub.choices[name].add_argument('--run', required=True, type=Path, help='Run directory returned by open')
    args = parser.parse_args()
    action = args.action
    if action in ('model', 'redteam-model', 'agents'):
        role = {'model': 'delivery', 'redteam-model': 'assessment'}.get(action)
        provided = []
        if role:
            cfg = model_config(role, args.spec)
            if args.spec is not None:
                provided = provision_agents(role)
        else:
            cfg = model_config()
        out = dict(cfg, roles=AGENT_ROLES, agents=agent_status(), provided=provided)
        print(json.dumps(out))
        return
    runs = sorted(ROOT.glob('*/run.json'))
    path = runs[-1].parent if runs else None
    if hasattr(args, 'run'):
        path = args.run.resolve(strict=True)
        if path.parent != ROOT or not (path / 'run.json').is_file():
            raise ValueError('Expected a saved run directory in this workspace.')
    if action == 'new' or (action == 'open' and not path):
        if path and snapshot(path).get('child'):
            raise ValueError('Resolve the current child before opening a new run. See /fixes status.')
        repo, findings = inputs(args.repo, args.findings)
        branch = git(repo, 'branch', '--show-current')
        if not branch:
            raise ValueError('Select a named delivery branch in the source checkout first.')
        s = dict(stage='planning', repo=str(repo), findings=str(findings), branch=branch,
                 base=git(repo, 'rev-parse', 'HEAD'))
        ROOT.mkdir(mode=0o700, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
        path = Path(tempfile.mkdtemp(prefix=stamp + '-', dir=ROOT))
        save(path, s)
    elif not path:
        if action != 'status':
            raise ValueError('No saved plan. Start with /fixes.')
        print('No delivery yet. Next: /fixes (plan only).')
        return
    else:
        s = snapshot(path)
        required = {'seal': ('planning',), 'begin': ('planned',), 'ship': ('delivering',),
                    'record-review': ('shipped', 'follow-up'), 'amend': ('planned', 'delivering')}
        if action in required and s['stage'] not in required[action]:
            raise ValueError(f"Cannot {action} while {s['stage']}. {NEXT[s['stage']]}")
        child = s.get('child')
        if child and action not in ('status', 'open', 'attach', 'settle', 'note'):
            raise ValueError('An outstanding child owns this step. Inspect /fixes status; do not dispatch twice.')
        if action == 'reserve':
            allowed = {'plan': ('planning',), 'patch': ('delivering',), 'inspect': ('delivering',),
                       'release': ('delivering',), 'validation': ('shipped', 'follow-up')}
            if s['stage'] not in allowed[args.role]:
                raise ValueError(f"Cannot dispatch {args.role} while {s['stage']}.")
            target = args.target.resolve(strict=True)
            if args.role in ('patch', 'inspect'):
                finding = args.finding or ''
                if (not re.fullmatch(r'F[1-9][0-9]*', finding) or target != Path(s['repo'] + '.fix-' + finding)
                        or git(target, 'branch', '--show-current') != 'fix/' + s['branch'] + '/' + finding
                        or git(target, 'rev-parse', '--path-format=absolute', '--git-common-dir') !=
                           git(s['repo'], 'rev-parse', '--path-format=absolute', '--git-common-dir')):
                    raise ValueError('Expected the isolated worktree and branch for this finding.')
            elif target != Path(s['repo']) or args.finding is not None:
                raise ValueError('Use the recorded source checkout for this role, without a finding ID.')
            s['child'] = dict(role=args.role, finding=args.finding, target=str(target),
                              base=git(target, 'rev-parse', 'HEAD'), async_id=None, model=model_config()['model'])
            save(path, s)
        elif action == 'attach':
            if not child or child['async_id'] or args.async_id == 'not-launched':
                raise ValueError('Expected a reserved child without a runtime ID.')
            child.update(async_id=args.async_id, artifacts=args.artifacts)
            save(path, s)
        elif action == 'settle':
            if not child or args.async_id != (child['async_id'] or 'not-launched') or (not child['async_id'] and args.result == 'completed'):
                raise ValueError('Cannot settle a different or missing child.')
            child['result'] = args.result
            s.setdefault('children', []).append(s.pop('child'))
            save(path, s)
        elif action == 'note':
            s.setdefault('notes', []).append(dict(at=now(), text=args.text))
            save(path, s)
        elif action == 'amend':
            plan = path / 'FIXPLAN.md'
            if not plan.is_file() or not plan.stat().st_size:
                raise ValueError('The fix plan is missing or empty.')
            s['plan_sha256'] = digest(plan)
            s.setdefault('amendments', []).append(dict(at=now(), sha256=s['plan_sha256'], reason=args.reason))
            save(path, s)
        elif action == 'open':
            for name in ('repo', 'findings'):
                value = getattr(args, name)
                if value and str(Path(value).resolve()) != s[name]:
                    raise ValueError('These inputs differ from the saved run. Use /fixes new "REPO" "FINDINGS".')
        elif action in ('seal', 'begin'):
            check_base(s)
            plan = path / 'FIXPLAN.md'
            if not plan.is_file() or not plan.stat().st_size:
                raise ValueError('The fix plan is missing or empty.')
            findings = Path(s['findings']).resolve(strict=True)
            if action == 'seal':
                if findings.is_file():
                    s['intake_sha256'] = digest(findings)
                s.update(stage='no-fixes' if args.no_fixes else 'planned', plan_sha256=digest(plan))
            else:
                if 'intake_sha256' in s and digest(findings) != s['intake_sha256']:
                    raise ValueError('The intake report changed. Use /fixes new to review the updated evidence.')
                if digest(plan) != s['plan_sha256'] or git(s['repo'], 'status', '--porcelain', '--untracked-files=all'):
                    raise ValueError('Plan changed or checkout is dirty. Inspect changes before delivery; re-plan if necessary.')
                s.update(stage='delivering')
            save(path, s)
        elif action == 'ship':
            release = release_receipt(args.ready)
            sha = release['sha']
            if git(s['repo'], 'rev-parse', 'HEAD') != sha or sha == s['base'] or git(s['repo'], 'branch', '--show-current') != s['branch']:
                raise ValueError('Readiness receipt does not match a new commit on the delivery branch.')
            git(s['repo'], 'merge-base', '--is-ancestor', s['base'], sha)
            if not (path / 'FIXREPORT.md').is_file():
                raise ValueError('Record per-finding delivery results in FIXREPORT.md before handoff.')
            s.update(stage='shipped', release=release)
            (path / 'VALIDATION.md').write_text(
                '# Independent validation request (not a result)\n\n'
                f"Release: `{sha}`\n\nLocal URL: {release['url']}\n\n"
                f"Image: `{release['image']}`\n\nContainer: `{release['container']}`\n\n"
                'Scope: the shipped finding IDs in FIXREPORT.md. For each ID, return a disposition, '
                'normal-behavior result and evidence reference in a separate report. Include the tested '
                'release SHA. Do not include credentials or raw sensitive data.\n\n'
                'Return to the same Pi workspace and use `/fixes review "<report path>"`.\n')
            save(path, s)
        elif action == 'record-review':
            report = args.report.resolve(strict=True)
            if report in [path / f for f in ('run.json', 'FIXPLAN.md', 'FIXREPORT.md', 'VALIDATION.md')]:
                raise ValueError('Supply the independent report, not a delivery artifact.')
            if args.release_sha != s['release']['sha'] or not report.is_file() or not report.stat().st_size:
                raise ValueError('Need a nonempty independent report and the exact shipped SHA it covers.')
            if report == Path(s['findings']) or not re.search(
                    r'(?<![0-9a-f])' + re.escape(args.release_sha) + r'(?![0-9a-f])', report.read_text()):
                raise ValueError('Use a separate text report identifying the full tested release SHA.')
            s.setdefault('reviews', []).append(dict(report=str(report), sha256=digest(report), outcome=args.outcome))
            s['stage'] = args.outcome
            save(path, s)
    hint = 'Inspect the reserved child; reconcile its runtime status before continuing.' if s.get('child') else NEXT[s['stage']]
    print(json.dumps(dict(s, run=str(path), next=hint), indent=2))


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        raise SystemExit(str(error))
