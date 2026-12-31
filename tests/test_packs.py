"""Validate the standalone packs with no DB, server, model or network."""
import json
import re
from pathlib import Path

import pytest


SKILLS = Path(__file__).resolve().parents[1] / 'skills'
INDUSTRIES = {
    'hotel': ('酒店', '前台'),
    'food': ('餐饮', '服务员'),
    'retail': ('服装零售', '导购'),
    'general': ('通用服务', '客服'),
}


def _nonblank(*values):
    for value in values:
        assert isinstance(value, str) and value.strip() and value == value.strip()


def _unique(values, minimum=1):
    assert isinstance(values, list) and len(values) >= minimum
    _nonblank(*values)
    assert len(values) == len(set(values))


@pytest.fixture(params=INDUSTRIES)
def pack(request):
    key = request.param
    data = json.loads((SKILLS / key / 'pack.json').read_text(encoding='utf-8'))
    name, primary = INDUSTRIES[key]
    assert (data['id'], data['name'], data['jobs'][0]) == (key, name, primary)
    return data


def test_portable_skill(pack):
    _unique(pack['jobs'])
    assert re.fullmatch(r'[0-9]+(?:\.[0-9]+)+', pack['version'])
    guide = (SKILLS / pack['id'] / 'SKILL.md').read_text(encoding='utf-8')
    assert guide.startswith('---\n')
    meta, instructions = guide[4:].split('\n---\n', 1)
    assert f"name: {pack['id']}" in meta.splitlines()
    assert re.search(r'^description: \S.+', meta, re.MULTILINE)
    for topic in (pack['version'], 'pack.json', '演练', '核实', '更新'):
        assert topic in instructions


def test_job_coverage(pack):
    _unique(pack['questions'], minimum=6)
    assert all(q.endswith(('？', '?')) for q in pack['questions'])
    for collection in (pack['rules'], pack['scenarios']):
        _unique([row['title'] for row in collection], minimum=6)
        jobs = [row['job'] for row in collection]
        assert set(jobs) == {'', *pack['jobs']}
        assert sum(job in ('', pack['jobs'][0]) for job in jobs) > len(jobs) / 2
    for rule in pack['rules']:
        _nonblank(rule['body'])


def test_practice_fields(pack):
    _unique([s['id'] for s in pack['scenarios']])
    for s in pack['scenarios']:
        assert re.fullmatch(r'[a-z][a-z0-9_-]*', s['id'])
        _nonblank(s['opening'], s['fact'], s['demand'], s['example'])
        assert s['opening'] != s['demand']
        _unique(s['focus'], minimum=2)
        assert 2 <= len(s['steps']) <= 4
        _unique([a['label'] for a in s['steps']])
        _unique([a['result'] for a in s['steps']])


def test_no_invented_store_values(pack):
    # Training templates can describe what to check, never a store's actual rates or floor.
    content = json.dumps(pack['rules'] + pack['scenarios'], ensure_ascii=False)
    assert not re.search(r'[零一二三四五六七八九十百两0-9]+(?:楼|层|元|折)|\d{1,2}[:：]\d\d', content)


def test_customer_clarifications(pack):
    for scene in pack['scenarios']:
        clue = scene['clarify']
        _nonblank(clue['pattern'], clue['reply'])
        assert not re.search(clue['pattern'], '您好，请问有什么可以帮您？')
        assert clue['reply'] not in (scene['opening'], scene['demand'], scene['example'])
