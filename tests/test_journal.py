"""Offline operator journeys, using the same CLI and paths as the skill."""
import hashlib
import json
import re
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / '.pi/skills/fix-delivery/scripts/run.py'


class JournalTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        parent = Path(tmp.name).resolve()
        self.repo = parent / 'juice-shop'
        self.ws = parent / 'review workspace'
        self.ws.mkdir()
        self.repo.mkdir()
        self.git('init', '-q', '-b', 'delivery')
        self.git('config', 'user.name', 'test')
        self.git('config', 'user.email', 'test@example.invalid')
        self.git('config', 'commit.gpgsign', 'false')
        (self.repo / 'package.json').write_text('{"name":"juice-shop"}')
        self.git('add', '.')
        self.git('commit', '-qm', 'initial')

    def git(self, *args):
        return subprocess.check_output(['git', '-C', str(self.repo), *args], text=True).strip()

    def cli(self, *args, error=None):
        result = subprocess.run([sys.executable, CLI, *args], cwd=self.ws, text=True, capture_output=True)
        if error:
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(error, result.stderr)
        else:
            self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def plan(self):
        (self.ws / 'FIX-INTAKE.md').write_text('Existing assessment')
        path = Path(json.loads(self.cli('open'))['run'])
        (path / 'FIXPLAN.md').write_text('Reviewed regression plan\n\n| ID | Endpoint |\n|---|---|\n| F1 | GET /rest/products/search |\n| F2 | POST /rest/user/login |\n| F3 | GET /rest/basket |\n')
        self.cli('seal', '--run', path)
        return path

    def test_journal_records_notes_and_plan_amendments(self):
        run = self.plan()
        plan = run / 'FIXPLAN.md'
        self.cli('note', '--run', run, 'no-delegation: subagent is not callable here')
        plan.write_text('Reviewed regression plan; checks run in the container')
        self.cli('begin', '--run', run, error='Plan changed')
        amended = json.loads(self.cli('amend', '--run', run, 'container test venue, acknowledged by operator'))
        self.assertEqual(amended['plan_sha256'], hashlib.sha256(plan.read_bytes()).hexdigest())
        self.assertEqual([a['reason'] for a in amended['amendments']], ['container test venue, acknowledged by operator'])
        self.cli('begin', '--run', run)
        tree = Path(str(self.repo) + '.fix-F1')
        self.git('worktree', 'add', '-q', '-b', 'fix/delivery/F1', str(tree))
        self.cli('reserve', '--run', run, 'patch', tree, '--finding', 'F1')
        self.cli('note', '--run', run, 'patch worker owns this step')
        self.cli('amend', '--run', run, 'mid-child', error='outstanding child')
        self.cli('settle', '--run', run, 'not-launched', 'failed')
        state = json.loads(self.cli('status'))
        self.assertEqual([n['text'] for n in state['notes']],
                         ['no-delegation: subagent is not callable here', 'patch worker owns this step'])
        self.assertEqual(len(state['amendments']), 1)

    def test_parallel_lanes_reserve_attach_and_settle(self):
        run = self.plan()
        self.assertEqual('/fixes apply', json.loads(self.cli('next', '--run', run))['next'])
        self.cli('begin', '--run', run)
        self.assertIn('worktree.sh create', json.loads(self.cli('next', '--run', run))['next'])
        trees = {}
        for fid in ('F1', 'F2', 'F3'):
            tree = Path(str(self.repo) + '.fix-' + fid)
            self.git('worktree', 'add', '-q', '-b', 'fix/delivery/' + fid, str(tree))
            trees[fid] = tree
        self.cli('reserve', '--run', run, 'patch', str(trees['F1']), '--lane', error='lane reservation needs')
        for fid in ('F1', 'F2', 'F3'):
            self.cli('reserve', '--run', run, 'patch', str(trees[fid]), '--finding', fid, '--lane')
        self.cli('reserve', '--run', run, 'patch', str(trees['F1']), '--finding', 'F1', '--lane',
                 error='already has an open lane')
        state = json.loads(self.cli('status'))
        self.assertEqual([lane['finding'] for lane in state['lanes']], ['F1', 'F2', 'F3'])
        self.assertIsNone(state.get('child'))
        self.assertIn('Outstanding child', json.loads(self.cli('next', '--run', run))['next'])
        for fid in ('F1', 'F2', 'F3'):
            self.cli('attach', '--run', run, 'lane-' + fid)
        self.cli('settle', '--run', run, 'lane-F2', 'completed')
        state = json.loads(self.cli('status'))
        self.assertEqual([lane['finding'] for lane in state['lanes']], ['F1', 'F3'])
        self.assertEqual([c['finding'] for c in state['children']], ['F2'])
        self.cli('reserve', '--run', run, 'release', str(self.repo),
                 error='outstanding child owns this step')
        for fid in ('F1', 'F3'):
            self.cli('settle', '--run', run, 'lane-' + fid, 'completed')
        state = json.loads(self.cli('status'))
        self.assertEqual(state['lanes'], [])
        self.assertEqual([c['finding'] for c in state['children']], ['F2', 'F1', 'F3'])
        self.assertIn('--finding F1 --lane', json.loads(self.cli('next', '--run', run))['next'])
        self.git('commit', '-q', '--allow-empty', '-m', 'fix(F1): search escapes its quote')
        self.assertIn('--finding F2 --lane', json.loads(self.cli('next', '--run', run))['next'])

    def test_lane_reservation_waits_for_the_primary_slot(self):
        run = self.plan()
        self.cli('begin', '--run', run)
        tree = Path(str(self.repo) + '.fix-F1')
        self.git('worktree', 'add', '-q', '-b', 'fix/delivery/F1', str(tree))
        self.cli('reserve', '--run', run, 'patch', str(tree), '--finding', 'F1')
        self.cli('reserve', '--run', run, 'patch', str(tree), '--finding', 'F2', '--lane',
                 error='outstanding child owns this step')
        self.cli('settle', '--run', run, 'not-launched', 'failed')
        second = Path(str(self.repo) + '.fix-F2')
        self.git('worktree', 'add', '-q', '-b', 'fix/delivery/F2', str(second))
        self.cli('reserve', '--run', run, 'patch', str(second), '--finding', 'F2', '--lane')

    def test_plan_amendment_needs_a_plan_and_a_permissible_stage(self):
        (self.ws / 'FIX-INTAKE.md').write_text('Existing assessment')
        run = Path(json.loads(self.cli('open'))['run'])
        (run / 'FIXPLAN.md').write_text('Reviewed regression plan')
        self.cli('amend', '--run', run, 'before sealing', error='while planning')
        self.cli('seal', '--run', run)
        self.cli('begin', '--run', run)
        self.git('commit', '-q', '--allow-empty', '-m', 'fix: fixture')
        sha = self.git('rev-parse', 'HEAD')
        (run / 'FIXREPORT.md').write_text('F1 delivered')
        self.cli('ship', '--run', run, f"Ready: http://127.0.0.1:3031 commit={sha} image=sha256:{'a' * 64} container={'b' * 12}")
        self.cli('amend', '--run', run, 'after handoff', error='while shipped')

    def test_assessment_to_independent_review(self):
        run = self.plan()
        self.assertEqual(json.loads(self.cli('open'))['run'], str(run))
        self.cli('begin', '--run', run)
        self.cli('begin', '--run', run, error='while delivering')
        self.git('commit', '-q', '--allow-empty', '-m', 'fix: fixture')
        sha = self.git('rev-parse', 'HEAD')
        ready = 'Ready: http://127.0.0.1:3031 commit=%s image=sha256:%s container=%s' % (sha, 'a' * 64, 'b' * 12)
        (run / 'FIXREPORT.md').write_text('F1 delivered')
        self.cli('ship', '--run', run, ready.replace(sha, '0' * 40), error='does not match')
        for host_port, error in [('localhost:3031', 'Ready:'), ('0.0.0.0:3031', 'concrete IP'),
                                 ('127.0.0.1:65536', 'valid port'), ('127.0.0.1:3031/path', 'Ready:')]:
            with self.subTest(endpoint=host_port):
                self.cli('ship', '--run', run, ready.replace('127.0.0.1:3031', host_port), error=error)
        self.assertEqual(json.loads(self.cli('status'))['stage'], 'delivering')
        self.assertFalse((run / 'VALIDATION.md').exists())
        self.cli('ship', '--run', run, ready)
        self.assertIn(sha, (run / 'VALIDATION.md').read_text())
        report = self.ws / 'independent review.md'
        report.write_text(f'Tested {sha}. F1: inconclusive')
        self.cli('record-review', '--run', run, 'wrong', report, 'verified', error='exact shipped SHA')
        self.cli('record-review', '--run', run, sha, run / 'VALIDATION.md', 'verified', error='not a delivery artifact')
        report.write_text('A report that does not identify the release')
        self.cli('record-review', '--run', run, sha, report, 'verified', error='full tested release SHA')
        report.write_text(f'Tested {sha}. F1: inconclusive')
        self.cli('record-review', '--run', run, sha, report, 'follow-up')
        second = self.ws / 'second review.md'
        second.write_text(f'Tested {sha}. F1: resolved; normal behavior intact')
        self.cli('record-review', '--run', run, sha, second, 'verified')
        state = json.loads(self.cli('status'))
        self.assertEqual(state['stage'], 'verified')
        self.assertEqual(len(state['reviews']), 2)

    def test_ipv6_readiness_handoff(self):
        run = self.plan()
        self.cli('begin', '--run', run)
        self.git('commit', '-q', '--allow-empty', '-m', 'fix: fixture')
        sha = self.git('rev-parse', 'HEAD')
        url = 'http://[::1]:3031'
        ready = f"Ready: {url} commit={sha} image=sha256:{'a' * 64} container={'b' * 12}"
        (run / 'FIXREPORT.md').write_text('F1 delivered')
        self.assertEqual(json.loads(self.cli('ship', '--run', run, ready))['release']['url'], url)
        self.assertIn(url, (run / 'VALIDATION.md').read_text())

    def test_discovery_and_explicit_selection(self):
        self.assertIn('No delivery yet', self.cli('status'))
        self.cli('open', error='No findings yet')
        self.assertFalse((self.ws / '.fix-runs').exists())
        for n in ('a', 'b'):
            p = self.ws / 'redteam' / n
            p.mkdir(parents=True)
            (p / 'report.md').write_text(n)
        self.cli('open', error='Multiple assessments')
        report = self.ws / 'redteam/a/report.md'
        state = json.loads(self.cli('open', self.repo, report))
        run = Path(state['run'])
        (run / 'FIXPLAN.md').write_text('No confirmed findings')
        self.cli('seal', '--run', run, '--no-fixes')
        self.cli('begin', '--run', run, error='while no-fixes')
        self.cli('open', self.repo, report.parent, error='differ')
        fresh = json.loads(self.cli('new', self.repo, report.parent))
        self.assertNotEqual(fresh['run'], str(run))
        self.assertTrue((run / 'FIXPLAN.md').is_file())

    def test_supervisor_receipt(self):
        self.assertIsNone(json.loads(self.cli('model'))['model'])
        self.assertIsNone(json.loads(self.cli('redteam-model'))['redteam_model'])
        self.cli('model', 'not a model', error='provider/model')
        self.cli('redteam-model', 'not a model', error='provider/model')
        self.cli('model', 'provider/example')
        self.cli('redteam-model', 'provider/assessor')
        (self.ws / 'FIX-INTAKE.md').write_text('Existing assessment')
        run = Path(json.loads(self.cli('open'))['run'])
        (run / 'FIXPLAN.md').write_text('Plan')
        state = json.loads(self.cli('reserve', '--run', run, 'plan', self.repo))
        self.assertEqual(state['child']['model'], 'provider/example')
        self.assertNotIn('redteam_model', state['child'])
        self.cli('new', error='current child')
        self.cli('attach', '--run', run, 'test-run-1', '--artifacts', '/tmp/example')
        self.cli('reserve', '--run', run, 'plan', self.repo, error='outstanding child')
        self.cli('seal', '--run', run, error='outstanding child')
        self.cli('settle', '--run', run, 'other', 'completed', error='different or missing')
        self.cli('settle', '--run', run, 'test-run-1', 'completed')
        self.cli('model', 'inherit')
        self.cli('seal', '--run', run)
        state = json.loads(self.cli('status'))
        self.assertNotIn('child', state)
        self.assertEqual(state['children'][0]['async_id'], 'test-run-1')
        self.assertIsNone(json.loads(self.cli('model'))['model'])
        # Clearing the delivery preference must not touch the assessment choice.
        self.assertEqual(json.loads(self.cli('redteam-model'))['redteam_model'], 'provider/assessor')

    def test_setup_provides_child_roles(self):
        roles = json.loads(self.cli('agents'))['roles']
        self.assertEqual(roles, {'delivery': ['scout', 'worker', 'reviewer', 'verifier'], 'assessment': ['assessor']})
        self.assertEqual(json.loads(self.cli('agents'))['agents']['assessor']['state'], 'available')
        self.assertFalse((self.ws / '.pi/agents/assessor.md').exists())
        saved = json.loads(self.cli('redteam-model', 'provider/assessor'))
        self.assertEqual([Path(p).name for p in saved['provided']], ['assessor.md'])
        self.assertEqual(json.loads(self.cli('agents'))['agents']['assessor']['state'], 'provided')
        self.assertEqual(json.loads(self.cli('agents'))['agents']['verifier']['state'], 'available')
        self.assertEqual([Path(p).name for p in json.loads(self.cli('model', 'provider/example'))['provided']],
                         ['verifier.md'])
        self.assertEqual(json.loads(self.cli('agents'))['agents']['verifier']['state'], 'provided')
        (self.ws / '.pi/agents/assessor.md').write_text('operator brief')
        self.assertEqual(json.loads(self.cli('agents'))['agents']['assessor']['state'], 'customized')
        self.assertEqual(json.loads(self.cli('model'))['model'], 'provider/example')
        self.assertEqual(json.loads(self.cli('redteam-model'))['redteam_model'], 'provider/assessor')

    def test_lanes_run_in_parallel_and_the_journal_names_the_next_step(self):
        (self.ws / 'FIX-INTAKE.md').write_text('Existing assessment')
        run = Path(json.loads(self.cli('open'))['run'])
        (run / 'FIXPLAN.md').write_text('| F1 | search |\n| F2 | basket |')
        self.cli('seal', '--run', run)
        self.cli('begin', '--run', run)
        for name in ('F1', 'F2'):
            self.git('worktree', 'add', '-q', '-b', f'fix/delivery/{name}', str(Path(str(self.repo) + '.fix-' + name)))
        self.assertIn('patch', json.loads(self.cli('next', '--run', run))['next'])
        for name, async_id in (('F1', 'lane-1'), ('F2', 'lane-2')):
            state = json.loads(self.cli('reserve', '--run', run, 'patch', Path(str(self.repo) + '.fix-' + name),
                                        '--finding', name, '--lane'))
            self.assertEqual(sorted(c['finding'] for c in state['lanes']),
                             ['F1'] if name == 'F1' else ['F1', 'F2'])
            self.assertIsNone(state.get('child'))
            self.cli('attach', '--run', run, async_id)
        self.cli('reserve', '--run', run, 'patch', Path(str(self.repo) + '.fix-F1'),
                 '--finding', 'F1', '--lane', error='already has an open lane')
        self.cli('reserve', '--run', run, 'release', self.repo, error='outstanding child')
        self.assertIn('Outstanding child', json.loads(self.cli('next', '--run', run))['next'])
        self.cli('settle', '--run', run, 'lane-1', 'completed')
        state = json.loads(self.cli('status'))
        self.assertEqual([c['finding'] for c in state['lanes']], ['F2'])
        self.assertEqual([c['finding'] for c in state['children']], ['F1'])
        self.cli('settle', '--run', run, 'lane-2', 'completed')
        self.assertFalse(json.loads(self.cli('status')).get('lanes'))

    def test_assessment_lanes_scope_to_the_checkout(self):
        (self.ws / 'FIX-INTAKE.md').write_text('Existing assessment')
        run = Path(json.loads(self.cli('open'))['run'])
        self.git('worktree', 'add', '-q', '-b', 'fix/delivery/F1', str(Path(str(self.repo) + '.fix-F1')))
        state = json.loads(self.cli('reserve', '--run', run, 'inspect', self.repo, '--finding', 'SEARCH', '--lane'))
        self.assertEqual(state['lanes'][0]['finding'], 'SEARCH')
        self.cli('reserve', '--run', run, 'inspect', Path(str(self.repo) + '.fix-F1'),
                 '--finding', 'AUTH', '--lane', error='recorded checkout')

    def test_workspace_pins_no_model_id(self):
        settings = json.loads((Path(__file__).resolve().parents[1] / '.pi/settings.json').read_text())
        self.assertEqual(settings['packages'], ['npm:pi-subagents'])
        pinned = [v for v in json.dumps(settings).split('"') if re.fullmatch(r'[\w.-]+/[\w./+-]+', v)]
        self.assertEqual(pinned, [])

    def test_legacy_model_config_still_reads(self):
        cfg = self.ws / '.pi' / 'fix-delivery.json'
        cfg.parent.mkdir()
        cfg.write_text('{\n  "model": "provider/legacy"\n}\n')
        state = json.loads(self.cli('model'))
        self.assertEqual(state['model'], 'provider/legacy')
        self.assertIsNone(state['redteam_model'])
        self.cli('redteam-model', 'provider/assessor')
        self.assertEqual(json.loads(cfg.read_text()), {'model': 'provider/legacy', 'redteam_model': 'provider/assessor'})

    def test_patch_dispatch_requires_finding_worktree(self):
        run = self.plan()
        self.cli('begin', '--run', run)
        self.cli('reserve', '--run', run, 'patch', self.repo, '--finding', 'F1', error='isolated worktree')
        tree = Path(str(self.repo) + '.fix-F1')
        self.git('worktree', 'add', '-q', '-b', 'fix/delivery/F1', str(tree))
        state = json.loads(self.cli('reserve', '--run', run, 'patch', tree, '--finding', 'F1'))
        self.assertEqual(state['child']['target'], str(tree))
        self.cli('settle', '--run', run, 'not-launched', 'failed')

    def test_plan_guards(self):
        run = self.plan()
        plan = run / 'FIXPLAN.md'
        plan.write_text('different plan')
        self.cli('begin', '--run', run, error='Plan changed')
        plan.write_text('Reviewed regression plan')
        intake = self.ws / 'FIX-INTAKE.md'
        intake.write_text('different report')
        self.cli('begin', '--run', run, error='intake report changed')
        intake.write_text('Existing assessment')
        dirty = self.repo / 'new.txt'
        dirty.touch()
        self.cli('begin', '--run', run, error='dirty')
        dirty.unlink()
        self.git('switch', '-qc', 'other')
        self.cli('begin', '--run', run, error='branch or HEAD changed')
        self.assertEqual(json.loads(self.cli('status'))['stage'], 'planned')

    def test_model_spec_accepts_a_thinking_level(self):
        self.assertIn('"model": "anthropic/claude-opus-4:high"', self.cli('model', 'anthropic/claude-opus-4:high'))
        self.assertIn('"model_level": "high"', self.cli('model'))
        self.assertEqual(json.loads(self.cli('redteam-model'))['model'], 'anthropic/claude-opus-4:high')
        self.assertIn('"model_level": "high"', self.cli('redteam-model'))
        self.cli('model', 'inherit')
        self.assertIn('"model": null', self.cli('model'))
        self.assertIn('"model_level": null', self.cli('model'))
        # An unrecognised suffix belongs to the model id; only the seven levels are split off.
        self.cli('model', 'provider/model:ultra')
        self.assertEqual(json.loads(self.cli('model'))['model'], 'provider/model:ultra')
        self.assertIn('"model_level": null', self.cli('model'))
        self.cli('model', 'in:valid', error='Expected the delivery model as provider/model')
        self.cli('model', 'x:1/model:high', error='Expected the delivery model as provider/model')
        self.assertEqual(json.loads(self.cli('model'))['model'], 'provider/model:ultra')

    def test_redteam_model_spec_accepts_a_thinking_level(self):
        out = self.cli('redteam-model', 'openrouter/xyz-1:low')
        self.assertIn('"redteam_model": "openrouter/xyz-1:low"', out)
        self.assertIn('"redteam_model_level": "low"', out)
        self.assertIn('"assessment": ["assessor"]', out)
        # The delivery preference is independent of the assessment preference.
        self.assertIn('"model": null', self.cli('model'))
        self.cli('redteam-model', 'in:valid', error='Expected the assessment model as provider/model')
        self.assertEqual(json.loads(self.cli('redteam-model'))['redteam_model'], 'openrouter/xyz-1:low')
        self.cli('redteam-model', 'inherit')
        self.assertIn('"redteam_model": null', self.cli('redteam-model'))


if __name__ == '__main__':
    unittest.main()
