"""Audit a source-only release. Findings never print matching content or terms."""
import argparse
import json
from pathlib import Path
import re
import sys

IGNORED_DIRS = {'.git', '.venv', 'venv', 'env', 'node_modules', '__pycache__',
                '.pytest_cache', '.mypy_cache', '.ruff_cache', 'dist', 'build'}
PRIVATE_DIRS = {'data', 'uploads', 'exports', 'backups', 'logs', 'runtime', 'private', 'private-data'}
ALLOWED_SUFFIXES = {'.py', '.ts', '.tsx', '.js', '.css', '.svg', '.html', '.json',
                    '.toml', '.ini', '.mako', '.md', '.yml', '.yaml'}
SPECIAL_FILES = {'.gitignore', '.gitattributes', '.env.example'}
PATTERNS = {
    'private-key': re.compile(r'-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----'),
    'access-token': re.compile(r'\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,}|AKIA[A-Z0-9]{16})\b'),
    'personal-path': re.compile(r'/Users/[A-Za-z0-9_.-]+|/home/[A-Za-z0-9_.-]+|[A-Za-z]:\\Users\\[^\\\s]+'),
    'embedded-database-password': re.compile(r'(?i)\b(?:postgres(?:ql)?(?:\+\w+)?|mysql|redis)://[^/\s:@]+:[^@\s/]+@'),
    'literal-secret': re.compile(r'''(?im)^\s*(?:api_key|client_secret|access_token|password|passwd)\s*[:=]\s*['"][^'"\n]{6,}['"]'''),
}


def normalized(value):
    return ''.join(char for char in value.casefold() if char.isalnum())


def audit(root, private_terms=()):
    root = Path(root)
    findings, scanned = [], 0
    needles = [normalized(term) for term in private_terms if normalized(term)]

    def walk(folder):
        for path in sorted(folder.iterdir()):
            relative = path.relative_to(root)
            if path.is_symlink():
                findings.append({'file': str(relative), 'reason': 'symbolic-link'})
            elif path.is_dir():
                if path.name in PRIVATE_DIRS:
                    findings.append({'file': str(relative), 'reason': 'runtime-or-private-directory'})
                elif path.name not in IGNORED_DIRS:
                    yield from walk(path)
            else:
                yield path

    for path in walk(root):
        relative = str(path.relative_to(root))
        # README screenshots of fictional demo data are the only images allowed.
        if relative.startswith('docs/screenshots/') and path.suffix == '.png':
            continue
        if path.name not in SPECIAL_FILES and path.suffix not in ALLOWED_SUFFIXES:
            findings.append({'file': relative, 'reason': 'unexpected-file-type'})
            continue
        if path.name.startswith('.env') and path.name != '.env.example':
            findings.append({'file': relative, 'reason': 'private-environment-file'})
            continue
        if re.search(r'(?i)(credentials|secrets|private_terms|shared_users|shared_config)', path.name):
            findings.append({'file': relative, 'reason': 'private-settings-file'})
            continue
        try:
            content = path.read_text(encoding='utf-8')
        except (UnicodeError, OSError):
            findings.append({'file': relative, 'reason': 'non-text-or-unreadable-file'})
            continue
        scanned += 1
        for reason, expression in PATTERNS.items():
            if expression.search(content):
                findings.append({'file': relative, 'reason': reason})
        if needles:
            text = normalized(relative + '\n' + content)
            if any(term in text for term in needles):
                findings.append({'file': relative, 'reason': 'private-term-match'})
    return {'passed': not findings, 'files_scanned': scanned,
            'private_terms_checked': len(needles), 'findings': findings}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--private-terms', type=Path,
                        help='Optional JSON list held OUTSIDE the repository; terms are never echoed.')
    args = parser.parse_args()
    terms = json.loads(args.private_terms.read_text(encoding='utf-8')) if args.private_terms else []
    if not isinstance(terms, list) or not all(isinstance(term, str) for term in terms):
        raise SystemExit('Private terms must be a JSON list of strings.')
    report = audit(args.root, terms)
    print(json.dumps(report, indent=2))
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    sys.exit(main())
