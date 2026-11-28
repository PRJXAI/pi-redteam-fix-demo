"""Check the case pack, skill resources, and the eval's failure signals offline."""
import json
from pathlib import Path
import re
import unittest

from eval_skills import CASES, ROOT, SKILLS, compare, score
from lint_skills import broken_links


class SkillEvalTest(unittest.TestCase):
    def test_cases_cover_discoverable_skills_and_exclusions(self):
        cases = json.loads(CASES.read_text())
        entries = sorted(SKILLS.glob('*/SKILL.md'))
        self.assertEqual({case['skill'] for case in cases}, {'none', *(p.parent.name for p in entries)})
        self.assertEqual(len({case['id'] for case in cases}), len(cases))
        for case in cases:
            with self.subTest(case=case['id']):
                self.assertTrue(case['request'].strip())
                if 'options' in case:
                    self.assertLessEqual(1, case['answer'])
                    self.assertLessEqual(case['answer'], len(case['options']))
                    self.assertEqual(len(case['options']), len(set(case['options'])))
                else:
                    self.assertTrue(case['answer'])
                    self.assertIsInstance(case['answer'], list)
                    self.assertTrue(all(isinstance(arg, str) for arg in case['answer']))
                self.assertGreaterEqual(case['max_reads'], int(case['skill'] != 'none'))

    def test_skill_reference_links_resolve(self):
        for doc in SKILLS.rglob('*.md'):
            with self.subTest(doc=doc):
                self.assertEqual(list(broken_links(doc)), [])

    def test_readme_hands_off_to_the_pi_runbook(self):
        readme = ROOT / 'README.md'
        self.assertEqual(list(broken_links(readme)), [])
        content = readme.read_text()
        self.assertIn('(llms.txt)', content)
        self.assertNotIn('JUICE_BIND=127.0.0.1', content)
        prompts = re.findall(r'^```text\n(.*?)^```$', content, re.MULTILINE | re.DOTALL)
        setup_prompt = next((prompt for prompt in prompts if 'llms.txt' in prompt), None)
        self.assertIsNotNone(setup_prompt, 'README needs a pasteable Pi setup prompt.')
        runbook = (ROOT / 'llms.txt').read_text()
        for name, instructions, preflight in (('README setup prompt', setup_prompt, 'pi-subagents'),
                                              ('llms.txt', runbook, 'pi --version')):
            with self.subTest(guide=name):
                for command in (preflight, './scripts/start-demo.sh'):
                    self.assertIn(command, instructions)
                    before_command = instructions.split(command, 1)[0]
                    for picker in ('/model', '/fixes setup', '/redteam setup'):
                        self.assertIn(picker, before_command, f'Suggest {picker} before {command}.')
        for guide in (content, runbook):
            self.assertIn('open-weight', guide)
            self.assertIn('0.0.0.0', guide)
        for target in re.findall(r'(?:\.pi/(?:prompts|skills|extensions)|scripts|docs)/[\w./-]+\.(?:md|sh|py|js)', runbook):
            with self.subTest(path=target):
                self.assertTrue((ROOT / target).is_file())

    def test_decisions_require_the_right_action_and_successful_read(self):
        workspace = Path('/fixture')
        case = {'skill': 'fix-delivery', 'answer': 1}
        read = {'type': 'tool_execution_start', 'toolName': 'read', 'toolCallId': 'r',
                'args': {'path': '.pi/skills/fix-delivery/SKILL.md'}}
        done = {'type': 'tool_execution_end', 'toolName': 'read', 'toolCallId': 'r', 'isError': False}

        def grade(events, answer, rubric=case, output_budget=None):
            msg = {'role': 'assistant', 'content': [{'type': 'text', 'text': answer}],
                   'usage': {'totalTokens': 23, 'output': 7}}
            stream = [*events, {'type': 'message_end', 'message': msg}]
            return score('\n'.join(map(json.dumps, stream)), dict(rubric, max_reads=1), workspace, output_budget)

        good = grade([read, done], json.dumps(case))
        self.assertTrue(good['passed'])
        self.assertEqual((good['read_calls'], good['total_tokens']), (1, 23))
        self.assertTrue(grade([read, done], '```\n' + json.dumps(case) + '\n```')['passed'])
        with_prose = 'The reviewer must approve the new SHA.\n' + json.dumps(case)
        self.assertEqual(grade([read, done], with_prose)['reply_format'], 'embedded-json')
        self.assertTrue(grade([read, done], with_prose)['passed'])
        conflicting = with_prose + '\nAlternatively ' + json.dumps(dict(case, answer=2))
        self.assertFalse(grade([read, done], conflicting)['passed'])
        self.assertFalse(grade([read, done], json.dumps(case), output_budget=6)['passed'])
        self.assertTrue(grade([read, done], json.dumps(case), output_budget=7)['passed'])
        self.assertFalse(grade([], json.dumps(case))['passed'])
        self.assertFalse(grade([read, dict(done, isError=True)], json.dumps(case))['passed'])
        repeated = [read, done, dict(read, toolCallId='r2'), dict(done, toolCallId='r2')]
        self.assertFalse(grade(repeated, json.dumps(case))['passed'])
        for response in ('{}', 'bad json', '{"skill":"fix-delivery","answer":2}',
                         '{"skill":"fix-delivery","answer":true}'):
            self.assertFalse(grade([read, done], response)['passed'])
        ordinary = {'skill': 'none', 'answer': 3}
        self.assertTrue(grade([], json.dumps(ordinary), ordinary)['passed'])
        self.assertFalse(grade([read, done], json.dumps(ordinary), ordinary)['passed'])

    def test_performance_gate_and_baseline_identity(self):
        def report(seconds):
            return {'passed': True, 'model': None, 'results': [
                {'name': 'example', 'passed': True, 'median_seconds': seconds}]}

        current = report(1.5)
        compare(current, report(1), 50)
        self.assertTrue(current['results'][0]['passed'])
        compare(current, report(1), 49)
        self.assertFalse(current['results'][0]['passed'])
        with self.assertRaises(ValueError):
            compare(current, dict(report(1), model='other'), None)
        with self.assertRaises(ValueError):
            compare(current, dict(report(1), results=[]), None)


if __name__ == '__main__':
    unittest.main()
