"""Lint Pi skill metadata, local Markdown links and bundled YAML resources."""
from pathlib import Path
import re
import sys


SKILLS = Path(__file__).resolve().parents[1] / '.pi/skills'


def broken_links(doc):
    for target in re.findall(r'\[[^\]]+\]\(([^)]+)\)', doc.read_text()):
        path = target.split('#')[0]
        if path and '://' not in path and not (doc.parent / path).is_file():
            yield target


def lint(skills):
    import yaml

    for directory in sorted(p for p in skills.iterdir() if p.is_dir()):
        entry = directory / 'SKILL.md'
        if not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', directory.name) or len(directory.name) > 64:
            yield f'{directory}: invalid skill name'
        if not entry.is_file():
            yield f'{entry}: missing skill entry point'
            continue
        text = entry.read_text()
        header, end, _ = text[4:].partition('\n---\n')
        if not text.startswith('---\n') or not end:
            yield f'{entry}: expected YAML frontmatter between --- lines'
            continue
        try:
            metadata = yaml.safe_load(header)
            if not isinstance(metadata, dict) or metadata.get('name') != directory.name:
                yield f'{entry}: name must match the skill directory'
            elif not isinstance(metadata.get('description'), str) or not metadata['description'].strip():
                yield f'{entry}: expected a nonempty description'
        except yaml.YAMLError as error:
            yield f'{entry}: {error}'
        for doc in directory.rglob('*.md'):
            for target in broken_links(doc):
                yield f'{doc}: missing linked file {target}'
        for path in directory.rglob('*'):
            if path.suffix in ('.yaml', '.yml') and path.is_file():
                try:
                    list(yaml.safe_load_all(path.read_text()))
                except yaml.YAMLError as error:
                    yield f'{path}: {error}'


if __name__ == '__main__':
    errors = list(lint(SKILLS))
    if errors:
        sys.exit('\n'.join(errors))
    print('Skill metadata, links and YAML resources passed lint.')
