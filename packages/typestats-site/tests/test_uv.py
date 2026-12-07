"""Tests for `typestats_site._uv`."""

import subprocess
from pathlib import Path
from unittest.mock import AsyncMock

import anyio
import pytest

from typestats_site._uv import (
    PYTHON_VERSION,
    create_venv,
    discover_packages,
    install,
    install_to_venv,
    site_packages_dir,
)


class TestCreateVenv:
    pytestmark = pytest.mark.anyio

    async def test_creates_venv_and_returns_python(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        mock = AsyncMock(
            return_value=subprocess.CompletedProcess(args=[], returncode=0),
        )
        monkeypatch.setattr("anyio.run_process", mock)

        venv = tmp_path / "venv"
        result = await create_venv(venv)

        assert result == anyio.Path(venv) / "bin" / "python"
        mock.assert_awaited_once()
        args = mock.call_args[0][0]
        assert args == [
            "uv",
            "venv",
            "--no-project",
            "--no-config",
            "--python",
            PYTHON_VERSION,
            str(venv),
        ]

    async def test_raises_on_failure(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        mock = AsyncMock(
            return_value=subprocess.CompletedProcess(
                args=[],
                returncode=1,
                stderr=b"error",
            ),
        )
        monkeypatch.setattr("anyio.run_process", mock)

        with pytest.raises(subprocess.CalledProcessError):
            await create_venv(tmp_path / "bad")


class TestInstall:
    pytestmark = pytest.mark.anyio

    async def test_installs_with_deps(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        mock = AsyncMock(
            return_value=subprocess.CompletedProcess(args=[], returncode=0),
        )
        monkeypatch.setattr("anyio.run_process", mock)

        python = tmp_path / "venv" / "bin" / "python"
        await install(python, "mypkg", "1.0.0")

        mock.assert_awaited_once()
        args = mock.call_args[0][0]
        assert args[0] == "uv"
        assert "--no-deps" not in args
        assert "--no-cache" in args
        assert f"--python={python}" in args or str(python) in args
        assert "mypkg==1.0.0" in args

    async def test_no_deps_skips_dep_resolution(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        mock = AsyncMock(
            return_value=subprocess.CompletedProcess(args=[], returncode=0),
        )
        monkeypatch.setattr("anyio.run_process", mock)

        python = tmp_path / "venv" / "bin" / "python"
        await install(python, "mypkg", "1.0.0", no_deps=True)

        mock.assert_awaited_once()
        args = mock.call_args[0][0]
        assert "--no-deps" in args
        assert "mypkg==1.0.0" in args

    async def test_with_extras(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        mock = AsyncMock(
            return_value=subprocess.CompletedProcess(args=[], returncode=0),
        )
        monkeypatch.setattr("anyio.run_process", mock)

        python = tmp_path / "venv" / "bin" / "python"
        await install(python, "ops", "3.0.0", extras=("testing", "tracing"))

        mock.assert_awaited_once()
        args = mock.call_args[0][0]
        assert "--no-deps" not in args
        assert "ops[testing,tracing]==3.0.0" in args

    async def test_falls_back_to_no_deps(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        mock = AsyncMock(
            side_effect=[
                subprocess.CompletedProcess(args=[], returncode=1, stderr=b"boom"),
                subprocess.CompletedProcess(args=[], returncode=0),
            ],
        )
        monkeypatch.setattr("anyio.run_process", mock)

        python = tmp_path / "venv" / "bin" / "python"
        await install(python, "mypkg", "1.0.0")

        assert mock.await_count == 2
        first_args = mock.call_args_list[0][0][0]
        second_args = mock.call_args_list[1][0][0]
        assert "--no-deps" not in first_args
        assert "--no-deps" in second_args
        assert "mypkg==1.0.0" in second_args

    async def test_no_fallback_with_extras(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        mock = AsyncMock(
            return_value=subprocess.CompletedProcess(
                args=[], returncode=1, stderr=b"boom"
            ),
        )
        monkeypatch.setattr("anyio.run_process", mock)

        python = tmp_path / "venv" / "bin" / "python"
        with pytest.raises(subprocess.CalledProcessError):
            await install(python, "ops", "3.0.0", extras=("testing",))
        mock.assert_awaited_once()

    async def test_reraises_when_no_deps_also_fails(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        mock = AsyncMock(
            return_value=subprocess.CompletedProcess(
                args=[],
                returncode=1,
                stderr=b"boom",
            ),
        )
        monkeypatch.setattr("anyio.run_process", mock)

        python = tmp_path / "venv" / "bin" / "python"
        with pytest.raises(subprocess.CalledProcessError):
            await install(python, "mypkg", "1.0.0")

        assert mock.await_count == 2


class TestSitePackagesDir:
    pytestmark = pytest.mark.anyio

    async def test_finds_site_packages(self, tmp_path: Path) -> None:
        sp = tmp_path / "lib" / "python3.12" / "site-packages"
        sp.mkdir(parents=True)

        result = await site_packages_dir(tmp_path)
        assert result == anyio.Path(sp)

    async def test_raises_when_missing(self, tmp_path: Path) -> None:
        (tmp_path / "lib").mkdir()

        with pytest.raises(FileNotFoundError, match="No site-packages"):
            await site_packages_dir(tmp_path)

    async def test_raises_when_no_lib(self, tmp_path: Path) -> None:
        with pytest.raises(FileNotFoundError):
            await site_packages_dir(tmp_path)


class TestInstallToVenv:
    pytestmark = pytest.mark.anyio

    async def test_returns_site_packages(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Combines create_venv + install + site_packages_dir."""
        venv = tmp_path / "mypkg-1.0.0"
        sp = venv / "lib" / "python3.12" / "site-packages"

        def create_dirs(
            *_args: object,
            **_kwargs: object,
        ) -> subprocess.CompletedProcess[bytes]:
            sp.mkdir(parents=True, exist_ok=True)
            return subprocess.CompletedProcess(args=[], returncode=0)

        mock = AsyncMock(side_effect=create_dirs)
        monkeypatch.setattr("anyio.run_process", mock)

        result = await install_to_venv(tmp_path, "mypkg", "1.0.0")

        assert result == anyio.Path(sp)
        assert mock.await_count == 2  # create_venv + install

    async def test_reuses_existing_venv(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Skips create_venv + install when site-packages already exists."""
        mock = AsyncMock()
        monkeypatch.setattr("anyio.run_process", mock)

        # Pre-create the site-packages dir
        venv = tmp_path / "mypkg-1.0.0"
        sp = venv / "lib" / "python3.12" / "site-packages"
        sp.mkdir(parents=True)

        result = await install_to_venv(tmp_path, "mypkg", "1.0.0")

        assert result == anyio.Path(sp)
        mock.assert_not_awaited()

    async def test_concurrent_calls_serialize(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Concurrent calls for the same venv must not race on `uv venv`."""
        venv = tmp_path / "mypkg-1.0.0"
        sp = venv / "lib" / "python3.12" / "site-packages"

        def create_dirs(
            *_args: object,
            **_kwargs: object,
        ) -> subprocess.CompletedProcess[bytes]:
            sp.mkdir(parents=True, exist_ok=True)
            return subprocess.CompletedProcess(args=[], returncode=0)

        mock = AsyncMock(side_effect=create_dirs)
        monkeypatch.setattr("anyio.run_process", mock)

        results: list[anyio.Path] = []

        async def call() -> None:
            results.append(await install_to_venv(tmp_path, "mypkg", "1.0.0"))

        async with anyio.create_task_group() as tg:
            for _ in range(4):
                tg.start_soon(call)

        assert results == [anyio.Path(sp)] * 4
        # Only one task should have run create_venv + install (2 subprocess
        # calls); the rest reuse the already-created site-packages dir.
        assert mock.await_count == 2


class TestDiscoverPackages:
    pytestmark = pytest.mark.anyio

    async def test_package_dir(self, tmp_path: Path) -> None:
        pkg = tmp_path / "mypkg"
        pkg.mkdir()
        (pkg / "__init__.py").write_text("")

        result = await discover_packages(tmp_path)
        assert result == (str(pkg.resolve()),)

    async def test_stub_package_dir(self, tmp_path: Path) -> None:
        pkg = tmp_path / "mypkg"
        pkg.mkdir()
        (pkg / "__init__.pyi").write_text("")

        result = await discover_packages(tmp_path)
        assert result == (str(pkg.resolve()),)

    async def test_top_level_module(self, tmp_path: Path) -> None:
        """Single-file modules (e.g. six.py) are included."""
        mod = tmp_path / "six.py"
        mod.write_text("")

        result = await discover_packages(tmp_path)
        assert result == (str(mod.resolve()),)

    async def test_top_level_stub_module(self, tmp_path: Path) -> None:
        mod = tmp_path / "six.pyi"
        mod.write_text("")

        result = await discover_packages(tmp_path)
        assert result == (str(mod.resolve()),)

    async def test_skips_non_identifier_module(self, tmp_path: Path) -> None:
        (tmp_path / "not-an-identifier.py").write_text("")

        result = await discover_packages(tmp_path)
        # falls back to site_packages itself
        assert result == (str(await anyio.Path(tmp_path).resolve()),)

    async def test_skips_dir_without_init(self, tmp_path: Path) -> None:
        (tmp_path / "not_a_pkg").mkdir()
        (tmp_path / "not_a_pkg" / "thing.py").write_text("")

        result = await discover_packages(tmp_path)
        assert result == (str(await anyio.Path(tmp_path).resolve()),)

    async def test_returns_absolute_paths_from_relative_input(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Relative input must still yield absolute paths."""
        pkg = tmp_path / "mypkg"
        pkg.mkdir()
        (pkg / "__init__.py").write_text("")

        monkeypatch.chdir(tmp_path)
        result = await discover_packages(".")
        assert result == (str(pkg.resolve()),)
        assert Path(result[0]).is_absolute()

    @pytest.mark.parametrize(
        ("module", "distinfo", "dist_name"),
        [
            ("mypkg", "mypkg-1.0.0.dist-info", "mypkg"),
            ("my_mod.py", "My_Mod-2.0.dist-info", "My-Mod"),
        ],
        ids=["package", "normalized-file"],
    )
    async def test_scopes_to_dist_modules(
        self, tmp_path: Path, module: str, distinfo: str, dist_name: str
    ) -> None:
        """With dist_name, only that distribution's own modules are returned."""
        target = tmp_path / module
        if module.endswith(".py"):
            target.write_text("")
            record = f"{module},,\n"
        else:
            target.mkdir()
            (target / "__init__.py").write_text("")
            record = f"{module}/__init__.py,,\n"

        dep = tmp_path / "dep"  # installed dependency, not part of the distribution
        dep.mkdir()
        (dep / "__init__.py").write_text("")
        (tmp_path / distinfo).mkdir()
        (tmp_path / distinfo / "RECORD").write_text(record)

        result = await discover_packages(tmp_path, dist_name=dist_name)
        assert result == (str(target.resolve()),)

    async def test_namespace_package(self, tmp_path: Path) -> None:
        """A PEP 420 namespace package (no `__init__`) is its own module root."""
        pkg = tmp_path / "pyannote"
        (pkg / "core").mkdir(parents=True)
        (pkg / "core" / "__init__.py").write_text("")
        info = tmp_path / "pyannote_core-6.0.0.dist-info"
        info.mkdir()
        (info / "RECORD").write_text("pyannote/core/__init__.py,,\n")

        result = await discover_packages(tmp_path, dist_name="pyannote.core")
        assert result == (str(pkg.resolve()),)

    async def test_meta_package_uses_direct_deps(self, tmp_path: Path) -> None:
        """A dist that ships no modules is represented by its direct deps."""
        for name in ("cuda/bindings", "numpy"):  # numpy is transitive, so excluded
            (tmp_path / name).mkdir(parents=True)
            (tmp_path / name / "__init__.py").write_text("")

        meta = tmp_path / "cuda_python-13.0.0.dist-info"
        meta.mkdir()
        (meta / "RECORD").write_text("cuda_python-13.0.0.dist-info/METADATA,,\n")
        (meta / "METADATA").write_text(
            "Name: cuda-python\n"
            "Requires-Dist: cuda-bindings==13.*\n"
            'Requires-Dist: pytest; extra == "test"\n',
        )
        for dist, record in (
            ("cuda_bindings-13.0.0", "cuda/bindings/__init__.py"),
            ("numpy-2.0.0", "numpy/__init__.py"),
        ):
            (tmp_path / f"{dist}.dist-info").mkdir()
            (tmp_path / f"{dist}.dist-info" / "RECORD").write_text(f"{record},,\n")

        result = await discover_packages(tmp_path, dist_name="cuda-python")
        assert result == (str((tmp_path / "cuda").resolve()),)

    async def test_includes_extras_dists(self, tmp_path: Path) -> None:
        """The dists of the requested extras (e.g. sidecars) are included."""
        for name in ("ops", "scenario", "ops_tracing", "yaml", "pytest"):
            (tmp_path / name).mkdir()
            (tmp_path / name / "__init__.py").write_text("")

        (tmp_path / "ops-3.0.0.dist-info").mkdir()
        (tmp_path / "ops-3.0.0.dist-info" / "RECORD").write_text("ops/__init__.py,,\n")
        (tmp_path / "ops-3.0.0.dist-info" / "METADATA").write_text(
            "Name: ops\n"
            "Requires-Dist: pyyaml==6.*\n"
            'Requires-Dist: ops-scenario==8.0.0; extra == "testing"\n'
            'Requires-Dist: ops-tracing==3.0.0; extra == "tracing"'
            f' and python_version == "{PYTHON_VERSION}"\n'
            'Requires-Dist: pyyaml>=6.0.1; extra == "testing"\n'
            'Requires-Dist: ops-scenario; python_version < "3"\n'
            'Requires-Dist: pytest; extra == "dev"\n',
        )
        for dist, record in (
            ("ops_scenario-8.0.0", "scenario/__init__.py"),
            ("ops_tracing-3.0.0", "ops_tracing/__init__.py"),
            ("pyyaml-6.0.0", "yaml/__init__.py"),
            ("pytest-9.0.0", "pytest/__init__.py"),
        ):
            (tmp_path / f"{dist}.dist-info").mkdir()
            (tmp_path / f"{dist}.dist-info" / "RECORD").write_text(f"{record},,\n")

        def resolved(*names: str) -> tuple[str, ...]:
            return tuple(sorted(str((tmp_path / n).resolve()) for n in names))

        assert await discover_packages(tmp_path, dist_name="ops") == resolved("ops")
        result = await discover_packages(
            tmp_path, dist_name="ops", extras=("testing", "tracing")
        )
        assert result == resolved("ops", "ops_tracing", "scenario")

    async def test_mixed_package_and_module(self, tmp_path: Path) -> None:
        pkg = tmp_path / "mypkg"
        pkg.mkdir()
        (pkg / "__init__.py").write_text("")
        mod = tmp_path / "six.py"
        mod.write_text("")

        result = await discover_packages(tmp_path)
        assert set(result) == {str(pkg.resolve()), str(mod.resolve())}
