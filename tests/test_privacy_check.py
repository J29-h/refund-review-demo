import csv
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def script(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / 'scripts' / (name + '.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_private_records_settings_and_archive_are_rejected(tmp_path):
    audit = script('privacy_check').audit
    (tmp_path / 'README.md').write_text('Generic demo')
    assert audit(tmp_path)['passed']
    for name in ['records.csv', 'archive.zip', 'database.db', '.env', 'credentials.json']:
        path = tmp_path / name
        path.write_text('test-only placeholder')
        assert not audit(tmp_path)['passed']
        path.unlink()
    (tmp_path / 'data').mkdir()
    assert not audit(tmp_path)['passed']


def test_private_terms_are_detected_without_echoing_them(tmp_path):
    term = 'Confidential Example Organization'
    (tmp_path / 'README.md').write_text(term.upper().replace(' ', '-'))
    result = script('privacy_check').audit(tmp_path, [term])
    assert not result['passed']
    assert result['findings'] == [{'file': 'README.md', 'reason': 'private-term-match'}]
    assert term.lower() not in str(result).lower()


def test_secrets_and_symlinks_are_rejected(tmp_path):
    audit = script('privacy_check').audit
    path = tmp_path / 'example.py'
    path.write_text('value = "' + 'ghp_' + 'a' * 36 + '"')
    assert any(item['reason'] == 'access-token' for item in audit(tmp_path)['findings'])
    path.unlink()
    path.symlink_to(tmp_path / 'outside')
    assert any(item['reason'] == 'symbolic-link' for item in audit(tmp_path)['findings'])


def test_generated_examples_are_identifiably_synthetic(tmp_path):
    path = script('generate_demo').generate(tmp_path / 'demo.csv')
    with path.open() as source:
        rows = list(csv.DictReader(source))
    assert len(rows) == 20
    assert all(row['Order ID'].startswith('DEMO-ORDER-') for row in rows)
    assert all(row['Reference Retrieval Number (RRN)'].startswith('DEMO-RRN-') for row in rows)
    from app.services.preview_service import parse_preview_file
    prepared, notes, _, _ = parse_preview_file(path.read_bytes(), 'demo.csv', 'source')
    assert len(prepared.records) == 13
    assert prepared.approved_rows == 3 and prepared.non_refund_rows == 4
    assert prepared.priority_rows == 2
    assert {'code': 'non_refund_excluded', 'count': 4} in notes
