import tomllib
from pathlib import Path

import pytest
from pydantic import ValidationError

from typestats.projects import Project, load_projects


class TestProject:
    def test_name_only(self) -> None:
        p = Project(name="pandas")
        assert p.name == "pandas"
        assert p.exclude == ()

    def test_with_exclude(self) -> None:
        p = Project(name="numpy", exclude=("tests/**", "benchmarks/**"))
        assert p.name == "numpy"
        assert p.exclude == ("tests/**", "benchmarks/**")

    def test_no_deps_default(self) -> None:
        assert Project(name="pandas").no_deps is False

    def test_with_no_deps(self) -> None:
        assert Project(name="torch", no_deps=True).no_deps is True

    def test_extras_default(self) -> None:
        assert Project(name="ops").extras == ()

    def test_with_extras(self) -> None:
        p = Project(name="ops", extras=("testing", "tracing"))
        assert p.extras == ("testing", "tracing")

    def test_aliases(self) -> None:
        assert Project(name="ops").aliases == ()
        p = Project(name="ops", aliases={"scenario": "ops.testing"})
        assert p.aliases == (("scenario", "ops.testing"),)
        assert hash(p) == hash(
            Project(name="ops", aliases=(("scenario", "ops.testing"),))
        )

    @pytest.mark.parametrize("name", ["", "ops.", "ops..testing", "ops-testing"])
    def test_aliases_invalid(self, name: str) -> None:
        with pytest.raises(ValidationError, match="invalid module name"):
            Project(name="ops", aliases=(("scenario", name),))
        with pytest.raises(ValidationError, match="invalid module name"):
            Project(name="ops", aliases=((name, "ops.testing"),))

    def test_aliases_duplicate(self) -> None:
        with pytest.raises(ValidationError, match="duplicate"):
            Project(name="ops", aliases=(("a", "x"), ("a", "y")))

    def test_frozen(self) -> None:
        p = Project(name="numpy")
        with pytest.raises(ValidationError):
            p.name = "other"  # type: ignore[misc]  # pyrefly: ignore[read-only]

    def test_missing_name(self) -> None:
        with pytest.raises(ValidationError):
            Project()  # type: ignore[call-arg]  # pyrefly: ignore[missing-argument]  # pyright: ignore[reportCallIssue]


class TestLoadProjects:
    def test_load_from_file(self, tmp_path: Path) -> None:
        toml_path = tmp_path / "projects.toml"
        toml_path.write_text("""\
projects = [
  { "name" = "numpy", "exclude" = ["numpy/typing/tests/**"] },
  { "name" = "scipy-stubs" },
]
""")
        projects = load_projects(toml_path)
        assert len(projects) == 2
        assert projects[0] == Project(name="numpy", exclude=("numpy/typing/tests/**",))
        assert projects[1] == Project(name="scipy-stubs")

    def test_load_no_deps(self, tmp_path: Path) -> None:
        toml_path = tmp_path / "projects.toml"
        toml_path.write_text('[[projects]]\nname = "torch"\nno_deps = true\n')
        assert load_projects(toml_path) == [Project(name="torch", no_deps=True)]

    def test_load_aliases(self, tmp_path: Path) -> None:
        toml_path = tmp_path / "projects.toml"
        toml_path.write_text('[[projects]]\nname = "a"\naliases = { "a.b" = "c" }\n')
        assert load_projects(toml_path) == [Project(name="a", aliases=(("a.b", "c"),))]

    def test_empty_projects_list(self, tmp_path: Path) -> None:
        toml_path = tmp_path / "projects.toml"
        toml_path.write_text("projects = []\n")
        assert load_projects(toml_path) == []

    def test_no_projects_key(self, tmp_path: Path) -> None:
        toml_path = tmp_path / "projects.toml"
        toml_path.write_text("[metadata]\ntitle = 'hello'\n")
        assert load_projects(toml_path) == []

    def test_file_not_found(self, tmp_path: Path) -> None:
        with pytest.raises(FileNotFoundError):
            load_projects(tmp_path / "nonexistent.toml")

    def test_invalid_toml(self, tmp_path: Path) -> None:
        toml_path = tmp_path / "bad.toml"
        toml_path.write_text("[[invalid\n")
        with pytest.raises(tomllib.TOMLDecodeError):
            load_projects(toml_path)

    def test_invalid_entry(self, tmp_path: Path) -> None:
        toml_path = tmp_path / "projects.toml"
        toml_path.write_text('[[projects]]\nexclude = ["x"]\n')
        with pytest.raises(ValidationError):
            load_projects(toml_path)

    def test_load_repo_projects_toml(self) -> None:
        """Smoke-test: the real projects.toml is valid."""
        repo_root = Path(__file__).resolve().parents[1]
        projects = load_projects(
            repo_root / "packages" / "typestats-site" / "projects.toml"
        )
        assert len(projects) >= 1
        assert all(p.name for p in projects)
