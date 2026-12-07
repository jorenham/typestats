"""Tests for `typestats_site.__main__`."""

from pathlib import Path
from unittest.mock import AsyncMock

import pytest

from typestats_site import PROJECTS_PATH
from typestats_site.__main__ import Collect, _run

pytestmark = pytest.mark.anyio


@pytest.mark.parametrize(
    ("projects", "prune"),
    [(Path(PROJECTS_PATH), True), (Path("projects.toml"), False)],
)
async def test_collect_prunes_only_with_default_projects(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    projects: Path,
    prune: bool,
) -> None:
    collect_all = AsyncMock()
    monkeypatch.setattr("typestats_site.collect.collect_all", collect_all)
    monkeypatch.chdir(tmp_path)
    await _run(Collect(data_dir=tmp_path, projects=projects))
    (call,) = collect_all.await_args_list
    assert call.kwargs["prune"] is prune
