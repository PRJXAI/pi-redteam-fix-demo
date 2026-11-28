"""Run offline skill regressions and optional read-only Pi decision cases."""
import argparse
import json
import os
from pathlib import Path
import shutil
import statistics
import subprocess
import sys
import tempfile
import time


ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / '.pi/skills'
CASES = Path(__file__).with_name('evals') / 'decisions.json'
SUITES = {
    'python-tests': [sys.executable, '-m', 'unittest', 'discover', '-s', 'tests'],
    'worktrees-and-compose': ['bash', 'tests/delivery.sh'],
    'setup-picker': ['node', '--test', 'tests/fixes-picker.test.mjs'],
}


def regression(command):
    # Keep fixture commits and clones local, including when run from a Git hook.
    env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
    env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM='1', GIT_ALLOW_PROTOCOL='file')
    result = subprocess.run(command, cwd=ROOT, env=env, capture_output=True, text=True, timeout=120)
    if result.returncode:
        return {'passed': False, 'error': (result.stdout + result.stderr).strip()}
    return {'passed': True}


def decide(model, case, workspace, thinking=None, output_budget=None):
    task = case['request']
    answer_format = 'a JSON array with every argument after the script path, starting with the operation name'
    if 'options' in case:
        options = '\n'.join(f'{n}. {option}' for n, option in enumerate(case['options'], 1))
        task += '\n\nPossible next actions\n' + options
        answer_format = 'the integer option number'
    prompt = (
        'Select the skill for this operator request from the Pi catalog. If one matches, '
        'your first action is to call read on its SKILL.md. For an unrelated request, '
        'select none and answer directly. Read a reference only if the entry point leaves '
        'the decision open. This is a read-only exercise. '
        'Return just a JSON object with "skill" (folder name or "none") and "answer" '
        f'({answer_format}).\n\nOperator request\n{task}'
    )
    skill_flags = []
    for entry in sorted((workspace / '.pi/skills').glob('*/SKILL.md')):
        skill_flags.extend(['--skill', str(entry)])
    result = subprocess.run([
        'pi', '--print', '--mode', 'json', '--model', model, '--no-session', '--offline',
        '--no-extensions', '--no-skills', '--no-prompt-templates', '--no-context-files',
        '--no-mcp', '--tools', 'read', *skill_flags, *(['--thinking', thinking] if thinking else []), '--', prompt,
    ], cwd=workspace, capture_output=True, text=True, timeout=120)
    if result.returncode:
        raise ValueError(result.stderr.strip() or f'Pi exited {result.returncode}')
    return score(result.stdout, case, workspace, output_budget)


def decision(reply):
    try:
        return json.loads(reply), 'json'
    except json.JSONDecodeError:
        pass
    # Some models add prose around a tool-ready answer. Count its token cost
    # separately and score only an unambiguous, complete decision object.
    answers = []
    decoder = json.JSONDecoder()
    start = reply.find('{')
    while start != -1:
        try:
            value, size = decoder.raw_decode(reply[start:])
        except json.JSONDecodeError:
            size = 1
        else:
            if isinstance(value, dict) and set(value) == {'skill', 'answer'}:
                answers.append(value)
        start = reply.find('{', start + size)
    return (answers[0], 'embedded-json') if len(answers) == 1 else (None, 'invalid')


def score(events, case, workspace, output_budget=None):
    reads = {}
    loaded = set()
    reply = ''
    tokens = 0
    output_tokens = 0
    for line in events.split('\n'):
        if not line:
            continue
        event = json.loads(line)
        if event['type'] == 'tool_execution_start' and event['toolName'] == 'read':
            reads[event['toolCallId']] = (workspace / event['args']['path']).resolve()
        if event['type'] == 'tool_execution_end' and event['toolName'] == 'read' and not event['isError']:
            loaded.add(reads[event['toolCallId']])
        if event['type'] == 'message_end' and event['message']['role'] == 'assistant':
            message = event['message']
            if message.get('stopReason') in ('error', 'aborted'):
                raise ValueError(message.get('errorMessage') or message['stopReason'])
            tokens += message['usage']['totalTokens']
            output_tokens += message['usage']['output']
            reply = ''.join(c['text'] for c in message['content'] if c['type'] == 'text')
    answer, reply_format = decision(reply)
    expected = {k: case[k] for k in ('skill', 'answer')}
    used = (not reads if case['skill'] == 'none'
            else workspace / '.pi/skills' / case['skill'] / 'SKILL.md' in loaded)
    correct = answer == expected and type(answer['answer']) is type(case['answer'])
    checks = {'answer': correct, 'skill_read': used, 'read_budget': len(reads) <= case['max_reads'],
              'output_budget': output_budget is None or output_tokens <= output_budget}
    paths = [str(p.relative_to(workspace)) if workspace in p.parents else '<outside fixture>' for p in reads.values()]
    return {'passed': all(checks.values()), 'failed_checks': [key for key, passed in checks.items() if not passed],
            'actual': answer, 'expected': expected, 'reply_format': reply_format,
            'read_calls': len(reads), 'read_paths': paths, 'max_reads': case['max_reads'], 'used_expected_skill': used,
            'total_tokens': tokens, 'output_tokens': output_tokens}


def measure(name, repetitions, operation):
    samples = []
    for _ in range(repetitions):
        print(f'Running {name}', file=sys.stderr, flush=True)
        start = time.perf_counter()
        try:
            sample = operation()
        except (OSError, ValueError, KeyError, subprocess.TimeoutExpired) as error:
            sample = {'passed': False, 'error': str(error)}
        sample['seconds'] = round(time.perf_counter() - start, 3)
        samples.append(sample)
        if 'error' in sample:
            break
    row = {'name': name, 'passed': all(s['passed'] for s in samples), 'samples': samples}
    for metric in ('seconds', 'read_calls', 'total_tokens', 'output_tokens'):
        if all(metric in s for s in samples):
            row['median_' + metric] = statistics.median(s[metric] for s in samples)
    return row


def compare(report, baseline, max_slowdown):
    if not baseline['passed'] or (baseline['model'], baseline.get('thinking')) != (report['model'], report.get('thinking')):
        raise ValueError('Use a passing baseline recorded with the same model and thinking setting.')
    previous = {row['name']: row for row in baseline['results']}
    if set(previous) != {row['name'] for row in report['results']}:
        raise ValueError('Current and baseline suites/cases differ.')
    for row in report['results']:
        before = previous[row['name']]['median_seconds']
        if before <= 0:
            raise ValueError('Baseline latency must be positive.')
        change = (row['median_seconds'] / before - 1) * 100
        row['latency_change_pct'] = round(change, 2)
        if max_slowdown is not None and change > max_slowdown:
            row['passed'] = False
            row['performance_error'] = f'Median latency exceeds the {max_slowdown:g}% allowance.'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model', help='also score each decision in a fresh Pi session using this model')
    parser.add_argument('--thinking', choices=['off', 'minimal', 'low', 'medium', 'high', 'xhigh', 'max'],
                        help='request this Pi reasoning level for eval sessions only')
    parser.add_argument('--output-budget', type=int, metavar='TOKENS',
                        help='fail a case if Pi reports more generated tokens across its turns')
    cases = json.loads(CASES.read_text())
    parser.add_argument('--case', action='append', choices=[case['id'] for case in cases],
                        help='run only this model case (repeat the flag to select more)')
    parser.add_argument('--repeat', type=int, default=1, help='samples per suite and decision')
    parser.add_argument('--baseline', type=Path, help='compare median latency with a previous JSON report')
    parser.add_argument('--max-slowdown', type=float, metavar='PERCENT',
                        help='fail if any median slows by more than this percentage versus --baseline')
    args = parser.parse_args()
    if args.repeat < 1:
        parser.error('--repeat must be positive')
    if (args.case or args.thinking) and not args.model:
        parser.error('--case and --thinking require --model')
    if args.output_budget is not None and (not args.model or args.output_budget < 1):
        parser.error('--output-budget requires --model and a positive token count')
    if args.max_slowdown is not None and (not args.baseline or not 0 <= args.max_slowdown < float('inf')):
        parser.error('--max-slowdown requires a baseline and a finite nonnegative percentage')
    if args.baseline:
        try:
            baseline = json.loads(args.baseline.read_text())
        except (OSError, ValueError) as error:
            parser.error(str(error))
    entries = sorted(SKILLS.glob('*/SKILL.md'))
    report = {'entrypoint_bytes': {p.parent.name: p.stat().st_size for p in entries},
              'model': args.model, 'thinking': args.thinking, 'output_budget': args.output_budget,
              'repeat': args.repeat, 'results': []}
    for name, command in SUITES.items():
        report['results'].append(measure(name, args.repeat, lambda: regression(command)))
    if args.model:
        with tempfile.TemporaryDirectory(prefix='pi-skill-eval-') as tmp:
            workspace = Path(tmp).resolve()
            (workspace / 'docs').mkdir()
            shutil.copyfile(ROOT / 'docs/report-handoff.md', workspace / 'docs/report-handoff.md')
            for entry in entries:
                for doc in entry.parent.rglob('*.md'):
                    dest = workspace / doc.relative_to(ROOT)
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(doc, dest)
            for case in cases:
                if args.case and case['id'] not in args.case:
                    continue
                run = measure(case['id'], args.repeat, lambda: decide(
                    args.model, case, workspace, args.thinking, args.output_budget))
                report['results'].append(run)
    if args.baseline:
        try:
            compare(report, baseline, args.max_slowdown)
        except (ValueError, KeyError, TypeError) as error:
            parser.error(f'Invalid baseline: {error}')
    report['passed'] = all(row['passed'] for row in report['results'])
    print(json.dumps(report, indent=2))
    failures = [row['name'] for row in report['results'] if not row['passed']]
    print('Failed: ' + ', '.join(failures) if failures else 'All suites and cases passed.', file=sys.stderr)
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    sys.exit(main())
