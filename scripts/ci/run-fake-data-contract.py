"""Run only the fake-data contract, split into bounded CI batches."""
import argparse
import os
import subprocess
import sys
from pathlib import Path

# Throwaway branch: only the connector, diagnostic and history tests, never merged.
FILES = sorted({
    str(path) for pattern in ('test_mcp_*.py', 'test_diagnostic_*.py', 'test_entity_history*.py')
    for path in Path('content/tests').rglob(pattern)
}) + [
    'accounts/tests/test_data_model_views.py',
    'accounts/tests/test_proposal_client_service.py',
    'content/tests/views/test_proposal_clients_views.py',
    'content/tests/services/test_client_merge_apply.py',
    'content/tests/services/test_data_integrity_apply.py',
    'content/tests/services/test_data_integrity_rules_naming_fixes.py',
    'content/tests/services/test_editorial_defaults.py',
    'content/tests/views/test_panel_sends.py',
    'content/tests/views/test_uploaded_pdf_integrity.py',
    'content/tests/views/test_web_app_diagnostic.py',
    'content/tests/views/test_proposal_requirements_discovery.py',
    'content/tests/views/test_contract_template_mcp.py',
    'content/tests/views/test_contract_template_mirrors.py',
    'content/tests/views/test_ownership_parity.py',
    'content/tests/views/test_pa401_requirements_mcp.py',
]
# Every other test that calls a connector: the unknown-field check reaches all of them.
FILES += sorted(
    str(path) for path in Path('.').rglob('test_*.py')
    if str(path) not in FILES and any(
        mark in path.read_text()
        for mark in ('tools/call', 'handle_message', 'call_tool_inprocess', '/api/mcp/', 'data_integrity_helpers')
    )
)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--shard', type=int, required=True)
    parser.add_argument('--shards', type=int, default=4)
    args = parser.parse_args()
    if os.environ.get('GITHUB_ACTIONS') != 'true':
        parser.error('Fake-data automated validation runs exclusively in CI.')
    if not 1 <= args.shard <= args.shards:
        parser.error('Invalid shard.')
    collected = subprocess.run(
        [sys.executable, '-m', 'pytest', '-o', 'addopts=', '--collect-only', '-q', '--no-cov', *FILES],
        capture_output=True, text=True,
    )
    if collected.returncode:
        print(collected.stdout)
        print(collected.stderr, file=sys.stderr)
        return collected.returncode
    nodes = [line.strip() for line in collected.stdout.splitlines()
             if line.startswith(tuple(FILES)) and '::' in line]
    selected = nodes[args.shard - 1::args.shards]
    if not selected:
        raise RuntimeError('No contract tests collected for this shard.')
    print(f'Fake-data contract: {len(nodes)} collected, {len(selected)} in this shard.', flush=True)
    return subprocess.run([
        sys.executable, '-m', 'pytest', '--no-cov', '-q', '--tb=short',
        f'--junitxml=fake-data-{args.shard}-0.xml', *selected,
    ]).returncode


if __name__ == '__main__':
    sys.exit(main())
