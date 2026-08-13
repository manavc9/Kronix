"""
solver/tests/test_core_isolation.py
------------------------------------
Enforce the architectural rule: solver/core/ must have zero imports from app/.

Walks every .py file in solver/core/, parses its AST, and fails if any
import statement references the 'app' package.
"""

import ast
import os


def _core_dir() -> str:
    return os.path.join(os.path.dirname(__file__), '..', 'core')


def _iter_py_files(directory: str):
    for root, _, files in os.walk(directory):
        for fname in sorted(files):
            if fname.endswith('.py') and not fname.startswith('__'):
                yield os.path.join(root, fname)


def test_core_has_no_app_imports():
    """No file in solver/core/ may import from the 'app' package."""
    violations = []

    for path in _iter_py_files(_core_dir()):
        with open(path, encoding='utf-8') as fh:
            source = fh.read()

        try:
            tree = ast.parse(source, filename=path)
        except SyntaxError as exc:
            raise AssertionError(f'Syntax error in {path}: {exc}') from exc

        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                module = node.module or ''
                if module == 'app' or module.startswith('app.'):
                    violations.append(
                        f'{os.path.basename(path)}: '
                        f'line {node.lineno} imports from "{module}"'
                    )
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name == 'app' or alias.name.startswith('app.'):
                        violations.append(
                            f'{os.path.basename(path)}: '
                            f'line {node.lineno} imports "{alias.name}"'
                        )

    assert not violations, (
        'solver/core/ contains forbidden app/ imports:\n'
        + '\n'.join(f'  {v}' for v in violations)
    )


def test_core_has_no_solver_adapter_imports():
    """solver/core/ must not import from solver/adapters/ (adapters depend on core, not vice versa)."""
    violations = []

    for path in _iter_py_files(_core_dir()):
        with open(path, encoding='utf-8') as fh:
            source = fh.read()

        tree = ast.parse(source, filename=path)
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                module = node.module or ''
                if 'adapters' in module:
                    violations.append(
                        f'{os.path.basename(path)}: line {node.lineno} imports from adapters'
                    )

    assert not violations, (
        'solver/core/ imports from solver/adapters/ (dependency inversion violation):\n'
        + '\n'.join(f'  {v}' for v in violations)
    )
