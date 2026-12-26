"""MEDEX competition CLI. No network except explicit live mode."""
import argparse
import getpass
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import unittest
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parent
PRIVATE = ROOT / 'reports' / 'FINAL_SUBMISSION_PRIVATE'
DEFAULT_QUESTION = 'What does NIST recommend for identifying and managing AI risks?'


def utc():
    return datetime.now(timezone.utc).isoformat()


def source_digest():
    digest = hashlib.sha256()
    paths = [ROOT / 'medex_final.py']
    for folder in ('core', 'integrations', 'tests'):
        paths.extend((ROOT / folder).rglob('*.py'))
    for path in sorted(set(paths)):
        digest.update(str(path.relative_to(ROOT)).encode())
        digest.update(b'\0')
        digest.update(hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def receipt(name, data):
    PRIVATE.mkdir(parents=True, exist_ok=True)
    payload = dict(data, timestamp=utc(), source_sha256=source_digest())
    temp = PRIVATE / (name + '.tmp')
    temp.write_text(json.dumps(payload, indent=2), encoding='utf-8')
    temp.replace(PRIVATE / (name + '.json'))


def guard():
    attempts = []
    def hook(event, args):
        if event in {'socket.connect', 'socket.getaddrinfo', 'socket.gethostbyname',
                     'socket.gethostbyaddr', 'socket.sendto', 'socket.sendmsg'}:
            attempts.append(event)
            raise RuntimeError('OFFLINE_NETWORK_GUARD')
    sys.addaudithook(hook)
    return attempts


def disable_live():
    for key in ('MEDEX_NEBIUS_LIVE', 'MEDEX_TAVILY_LIVE'):
        os.environ[key] = '0'
    for key in ('NEBIUS_API_KEY', 'TAVILY_API_KEY'):
        os.environ.pop(key, None)


def offline_tests():
    disable_live()
    attempts = guard()
    suite = unittest.defaultTestLoader.discover(str(ROOT / 'tests'), pattern='test*.py')
    result = unittest.TextTestRunner(verbosity=1).run(suite)
    ok = (result.wasSuccessful() and result.testsRun >= 249 and not result.skipped
          and not result.expectedFailures and not result.unexpectedSuccesses and not attempts)
    data = {'status': 'PASS' if ok else 'FAIL', 'tests': result.testsRun,
            'failures': len(result.failures), 'errors': len(result.errors),
            'skipped': len(result.skipped), 'network_attempts': len(attempts)}
    receipt('offline', data)
    print(json.dumps(data, indent=2))
    return 0 if ok else 1


def offline_demo():
    disable_live()
    attempts = guard()
    from unittest.mock import Mock, patch
    from core.super_brain import OmegaSuperBrain
    from core.research_engine import ResearchEngine
    from integrations.tavily import TavilyAdapter
    from core.final_research import research_and_reason
    brain = OmegaSuperBrain(Mock(), None, None)
    engine = ResearchEngine(TavilyAdapter(live=False, cost_guard=None))
    fixture = {'provider': 'tavily', 'search_depth': 'basic', 'source_count': 1,
               'reservation_id': None, 'fact_verified': False, 'sources': [
                   {'title': 'Synthetic fixture', 'url': 'https://example.com/a',
                    'content': 'Solar energy is renewable. Synthetic demonstration only.', 'score': .9}]}
    answer = json.dumps({'claims': [{'claim': 'Solar energy is renewable.', 'source_id': 1,
                                    'quote': 'Solar energy is renewable.'}]})
    with patch.object(TavilyAdapter, 'search', return_value=fixture), patch.object(
        brain, 'ask', return_value={'answer': answer, 'model': 'mock', 'provider': 'mock'}):
        result = research_and_reason(brain, engine, 'solar energy')
    print('OFFLINE MOCK DEMO - NOT A LIVE PROVIDER TEST')
    print(json.dumps(result, indent=2, ensure_ascii=True))
    return 0 if result['quote_check_passed'] and not attempts else 1


def current_pass(name):
    try:
        data = json.loads((PRIVATE / (name + '.json')).read_text(encoding='utf-8'))
        return data.get('status') == 'PASS' and data.get('source_sha256') == source_digest()
    except (OSError, ValueError):
        return False


def live(args):
    if not current_pass('offline'):
        raise RuntimeError('RUN_CURRENT_OFFLINE_TESTS_FIRST')
    if not args.question.strip() or len(args.question) > 500:
        raise ValueError('INVALID_QUESTION')
    if not sys.stdin.isatty():
        raise RuntimeError('INTERACTIVE_TERMINAL_REQUIRED')
    print('Live test: one Tavily search and one intended single-model inference.')
    print('Provider charges may apply. Local reservation limits are not dollar limits.')
    print('Use your established budget databases if you have already made live calls.')
    print('Only submit public, non-sensitive research questions.')
    if input('Type ENABLE LIVE to authorize this run: ').strip() != 'ENABLE LIVE':
        print('LIVE CANCELLED'); return 2
    for key in ('NEBIUS_API_KEY', 'TAVILY_API_KEY'):
        value = os.environ.get(key) or getpass.getpass(key + ' (hidden): ')
        if not value.strip():
            raise RuntimeError('API_KEY_MISSING')
        os.environ[key] = value.strip()
    os.environ['MEDEX_NEBIUS_LIVE'] = '1'
    os.environ['MEDEX_TAVILY_LIVE'] = '1'
    PRIVATE.mkdir(parents=True, exist_ok=True)
    nb = Path(args.nebius_budget).resolve() if args.nebius_budget else PRIVATE / 'nebius_budget.sqlite3'
    tv = Path(args.tavily_budget).resolve() if args.tavily_budget else PRIVATE / 'tavily_budget.sqlite3'
    if nb == tv:
        raise RuntimeError('SEPARATE_BUDGET_DATABASES_REQUIRED')
    if not nb.exists() or not tv.exists():
        if input('Confirm first-use budget DB creation (type FIRST LIVE): ').strip() != 'FIRST LIVE':
            print('LIVE CANCELLED'); return 2
    for p in (nb, tv):
        p.parent.mkdir(parents=True, exist_ok=True)
    receipt('live', {'status': 'RUNNING', 'fact_verified': False})
    from core.cost_guard import PersistentCostGuard
    from core.audit_logger import AuditLogger
    from core.performance_monitor import ModelPerformanceMonitor
    from core.super_brain import OmegaSuperBrain
    from core.research_engine import ResearchEngine
    from core.final_research import research_and_reason
    from integrations.nebius import NebiusAdapter
    from integrations.tavily import TavilyAdapter
    # Do not bypass existing adapter authorization or accounting. No reset.
    nb_guard = PersistentCostGuard(str(nb), daily_calls=4, total_calls=10,
                                   daily_tokens=20000, total_tokens=80000)
    tv_guard = PersistentCostGuard(str(tv), daily_calls=4, total_calls=10,
                                   daily_tokens=100, total_tokens=1000)
    nebius = NebiusAdapter(live=True, max_calls=1, cost_guard=nb_guard)
    tavily = TavilyAdapter(live=True, cost_guard=tv_guard)
    brain = OmegaSuperBrain(nebius, ModelPerformanceMonitor(str(PRIVATE / 'performance.sqlite3')),
                            AuditLogger(str(PRIVATE / 'audit.sqlite3')))
    engine = ResearchEngine(tavily)
    try:
        result = research_and_reason(brain, engine, args.question)
        print('LIVE RESULT - MODEL CLAIMS ARE NOT FACT VERIFIED')
        print(json.dumps(result, indent=2, ensure_ascii=True))
        ok = bool(result['quote_check_passed'] and result['model'])
        receipt('live', {'status': 'PASS' if ok else 'REVIEW_REQUIRED',
                         'model': result['model'], 'model_provider': result['model_provider'],
                         'source_count': result['source_count'], 'claim_count': len(result['claims']),
                         'fact_verified': False})
        print('LIVE PIPELINE:', 'PASS' if ok else 'REVIEW_REQUIRED')
        return 0 if ok else 1
    except BaseException:
        receipt('live', {'status': 'FAILED_OR_INTERRUPTED', 'fact_verified': False})
        raise
    finally:
        disable_live()


# Heuristic check of the actual files selected for public release; not a full audit.
BLOCKED_DIRS = {'.git', '.venv', 'venv', 'reports', 'backups', '__pycache__', 'private', 'logs', 'secrets'}
BLOCKED_EXT = {'.db', '.sqlite', '.sqlite3', '.pem', '.pfx', '.key', '.log', '.zip', '.bak', '.pyc'}
PATTERNS = [re.compile(r'-----BEGIN (?:RSA |EC |OPENSSH |ENCRYPTED )?PRIVATE KEY-----'),
            re.compile(r'\b(?:tvly-[A-Za-z0-9_-]{18,}|sk-[A-Za-z0-9_-]{24,}|ghp_[A-Za-z0-9]{30,})\b'),
            re.compile(r'(?im)^\s*(?:NEBIUS_API_KEY|TAVILY_API_KEY)\s*[:=]\s*[\"\']?[A-Za-z0-9_-]{20,}[\"\']?\s*$')]


def audit_repo(repo):
    repo = repo.resolve()
    # Audit committed files, not unrelated local untracked private data.
    files = subprocess.check_output(['git', '-C', str(repo), 'ls-files', '-z']).decode('utf-8').split('\0')
    files = sorted(set(f for f in files if f))
    if not files:
        raise RuntimeError('NO_TRACKED_FILES')
    findings = []
    for name in files:
        p = repo / name
        rel = Path(name)
        if (any(part.lower() in BLOCKED_DIRS for part in rel.parts)
                or p.suffix.lower() in BLOCKED_EXT or p.name.lower().startswith('.env') and p.name != '.env.example'):
            findings.append((name, 'PRIVATE_OR_RUNTIME_FILE')); continue
        if p.is_symlink() or not p.is_file() or not p.resolve().is_relative_to(repo):
            findings.append((name, 'UNREVIEWABLE_PATH')); continue
        if p.stat().st_size > 5_000_000:
            findings.append((name, 'MANUAL_LARGE_FILE_REVIEW')); continue
        try:
            text = p.read_text(encoding='utf-8-sig')
        except UnicodeError:
            findings.append((name, 'MANUAL_BINARY_REVIEW')); continue
        if any(pattern.search(text) for pattern in PATTERNS):
            findings.append((name, 'POSSIBLE_SECRET'))
        if p.suffix == '.py':
            try: compile(text, name, 'exec')
            except SyntaxError: findings.append((name, 'PYTHON_SYNTAX_ERROR'))
    for file in ('README.md', 'LICENSE'):
        if file not in files:
            findings.append((file, 'REQUIRED_FILE_NOT_TRACKED'))
    dirty = subprocess.check_output(['git', '-C', str(repo), 'status', '--porcelain', '--untracked-files=no']).strip()
    if dirty:
        findings.append(('.', 'TRACKED_WORKTREE_NOT_CLEAN'))
    if not dirty:
        head = subprocess.check_output(['git', '-C', str(repo), 'rev-parse', 'HEAD']).decode().strip()
    else:
        head = None
    # Paths only; do not print secret matches.
    print(json.dumps({'status': 'HEURISTIC_PASS' if not findings else 'REVIEW_REQUIRED',
                      'tracked_files': len(files), 'commit': head, 'findings': findings}, indent=2))
    return 0 if not findings else 1


def status():
    print('OFFLINE TEST RECEIPT CURRENT:', current_pass('offline'))
    print('LIVE PIPELINE RECEIPT CURRENT:', current_pass('live'))
    print('MANUAL: inspect actual provider dashboards and quote/claim alignment')
    print('MANUAL: clean clone, dependencies, repository audit and OSI license')
    print('MANUAL: public video, public repo access, English materials, feedback, rules')
    print('DEVPOST SUBMISSION: MANUAL REVIEW REQUIRED')
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='mode', required=True)
    sub.add_parser('test'); sub.add_parser('demo'); sub.add_parser('status')
    live_parser = sub.add_parser('live')
    live_parser.add_argument('--question', default=DEFAULT_QUESTION)
    live_parser.add_argument('--nebius-budget'); live_parser.add_argument('--tavily-budget')
    audit = sub.add_parser('audit-repo'); audit.add_argument('repo', type=Path)
    args = parser.parse_args()
    try:
        if args.mode == 'test': return offline_tests()
        if args.mode == 'demo': return offline_demo()
        if args.mode == 'live': return live(args)
        if args.mode == 'audit-repo': return audit_repo(args.repo)
        return status()
    except Exception as exc:
        # Avoid printing provider exceptions that might contain credentials or request bodies.
        from core.final_research import EvidenceError
        print('FAILED:', str(exc) if isinstance(exc, EvidenceError) else type(exc).__name__)
        return 1


if __name__ == '__main__':
    sys.exit(main())
