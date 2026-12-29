"""Documented calls must use arguments that exist, so examples can be copied as they are."""

import ast
import functools
import inspect
import re
import textwrap
from pathlib import Path

import pytest

import biodbs.analysis
import biodbs.fetch
import biodbs.graph
import biodbs.taxonomy
import biodbs.translate

ROOT = Path(__file__).parents[1]
PAGES = [ROOT / "README.md", *sorted(p for p in (ROOT / "docs").rglob("*.md") if p.parent.name not in ("dev", "releases"))]
PUBLIC = {name: getattr(module, name)
          for module in (biodbs.fetch, biodbs.translate, biodbs.analysis, biodbs.taxonomy, biodbs.graph)
          for name in module.__all__}
PUBLIC["significant_terms"] = functools.partial(biodbs.analysis.ORAResult.significant_terms, None)


def _wrong_calls(page):
    for block in re.findall(r"^( *)```python\n(.*?)^\1```", page.read_text(encoding="utf-8"), re.S | re.M):
        try:
            tree = ast.parse(textwrap.dedent(block[1]))
        except SyntaxError:  # abbreviated snippets
            continue
        for call in ast.walk(tree):
            if not isinstance(call, ast.Call):
                continue
            function = PUBLIC.get(getattr(call.func, "id", None) or getattr(call.func, "attr", None))
            if not callable(function) or any(isinstance(arg, ast.Starred) for arg in call.args) \
                    or None in {keyword.arg for keyword in call.keywords}:
                continue
            try:
                inspect.signature(function).bind_partial(*call.args, **{k.arg: k.value for k in call.keywords})
            except TypeError as error:
                yield f"{ast.unparse(call)[:110]}: {error}"


@pytest.mark.parametrize("page", PAGES, ids=lambda page: page.relative_to(ROOT).as_posix())
def test_documented_calls_use_real_arguments(page):
    assert list(_wrong_calls(page)) == []
