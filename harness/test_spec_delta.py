import json

import pytest

import spec_delta as sd

LIVING = """# Goblin-Flip living spec

## What it must do

### R-ladder-01: stage ids
Stages are goblin then dwarf.

### R-ladder-02: dwarf unlock
The dwarf unlocks at 10000.

## Do Not
- no network
"""


def edit_spec(sha, body):
    return f"""# Feature: ladder change

## Baseline
- living `goblin-flip` `{sha}`

## Delta
{body}
## What it must do
Change the ladder.
"""


@pytest.fixture
def env(tmp_path):
    root, arch = tmp_path / 'living', tmp_path / 'archive'
    (root / 'goblin-flip').mkdir(parents=True)
    (root / 'goblin-flip' / 'spec.md').write_text(LIVING, encoding='utf-8')
    return root, arch, sd.sha12(LIVING)


def write(tmp_path, text, name='ladder-change'):
    d = tmp_path / 'specs' / name
    d.mkdir(parents=True, exist_ok=True)
    p = d / 'spec.md'
    p.write_text(text, encoding='utf-8')
    return p


def passing_log(tmp_path, line='QUEST: PASS. Pushed gan/x. main is unchanged — merge it if you agree.'):
    p = tmp_path / 'quest.log'
    p.write_text('5 commit ok\n\n' + line + '\n', encoding='utf-8')
    return p


DELTA = """### Added
#### R-ladder-03: dragon boss
The dragon is the boss stage.

### Modified
#### R-ladder-02: dwarf unlock
The dwarf unlocks the first time the balance reaches 10000.

### Removed
- R-ladder-01
"""


def test_no_baseline_is_untouched(env):
    root, _, _ = env
    assert sd.problems('# plain spec\n\n## What it must do\nx\n', root) == []


def test_valid_delta_applies(env):
    root, _, sha = env
    new = sd.apply(edit_spec(sha, DELTA), root)
    assert 'R-ladder-01' not in new
    assert 'first time the balance reaches 10000' in new and 'unlocks at 10000.' not in new
    assert new.rstrip().endswith('The dragon is the boss stage.')
    assert '## Do Not\n- no network' in new
    assert list(sd.requirements(new)) == ['R-ladder-02', 'R-ladder-03']


def test_stale_baseline_refused(env):
    root, _, _ = env
    probs = sd.problems(edit_spec('0' * 12, DELTA), root)
    assert probs == [f'## Baseline is stale: living spec is now {sd.sha12(LIVING)}']


def test_bad_ids_refused(env):
    root, _, sha = env
    body = '### Added\n#### R-ladder-01: again\nx\n\n### Modified\n#### R-ladder-09: missing\ny\n\n### Removed\n- R-ladder-08\n'
    probs = sd.problems(edit_spec(sha, body), root)
    assert 'Added R-ladder-01 already exists' in probs[0]
    assert any('Modified R-ladder-09 is not in the living spec' in p for p in probs)
    assert any('Removed R-ladder-08 is not in the living spec' in p for p in probs)


def test_malformed_sections_refused(env):
    root, _, sha = env
    assert 'exactly one line' in sd.problems('## Baseline\n- living goblin-flip abc\n', root)[0]
    assert 'needs a ## Delta' in sd.problems(f'## Baseline\n- living `goblin-flip` `{sha}`\n', root)[0]
    assert 'empty' in sd.problems(edit_spec(sha, '### Added\n'), root)[0]
    assert 'no living spec' in sd.problems(edit_spec(sha, DELTA).replace('goblin-flip', 'nope'), root)[0]


def test_publish_needs_a_real_pass(env, tmp_path):
    root, arch, sha = env
    spec = write(tmp_path, edit_spec(sha, DELTA))
    with pytest.raises(ValueError, match='passing Gated Quest'):
        sd.publish(spec, passing_log(tmp_path, 'QUEST: PASS (dry run). Nothing was committed or pushed.'), root, arch)
    with pytest.raises(ValueError, match='passing Gated Quest'):
        sd.publish(spec, tmp_path / 'missing.log', root, arch)
    assert (root / 'goblin-flip' / 'spec.md').read_text(encoding='utf-8') == LIVING


def test_publish_archives_and_refuses_a_repeat(env, tmp_path):
    root, arch, sha = env
    spec = write(tmp_path, edit_spec(sha, DELTA))
    log = passing_log(tmp_path)
    old, new, dest = sd.publish(spec, log, root, arch)
    assert old == sha and new == sd.sha12((root / 'goblin-flip' / 'spec.md').read_text(encoding='utf-8'))
    assert (dest / 'living-before.md').read_text(encoding='utf-8') == LIVING
    assert (dest / 'edit-spec.md').is_file() and (dest / 'quest.log').is_file()
    rec = json.loads((arch / 'goblin-flip' / 'published.jsonl').read_text(encoding='utf-8').splitlines()[0])
    assert rec['from'] == old and rec['to'] == new
    with pytest.raises(ValueError, match='already published'):
        sd.publish(spec, log, root, arch)
    # the living spec moved on, so the same edit is also stale now
    assert sd.problems(spec.read_text(encoding='utf-8'), root)[0].startswith('## Baseline is stale')


def test_cli_refusal_exit_code(env, tmp_path, monkeypatch, capsys):
    root, arch, _ = env
    monkeypatch.setattr(sd, 'LIVING', root)
    spec = write(tmp_path, edit_spec('0' * 12, DELTA))
    assert sd.main(['apply', str(spec)]) == 2
    assert 'REFUSED: ## Baseline is stale' in capsys.readouterr().err
