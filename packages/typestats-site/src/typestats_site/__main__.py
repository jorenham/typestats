# ruff: file-ignore[import-outside-top-level]

import contextlib
import dataclasses
import datetime as dt
from pathlib import Path
from typing import Annotated

import anyio
import tyro

from typestats_site import PROJECTS_PATH
from typestats_site._logging import setup_logging


def _relative_default(p: str) -> str:
    path = Path(p)
    with contextlib.suppress(ValueError):
        path = path.relative_to(Path.cwd())
    return f"(default: {path})"


def _parse_positive_int(s: str) -> int:
    n = int(s)
    if n < 1:
        msg = f"must be >= 1, got {n}"
        raise ValueError(msg)
    return n


type _PositiveInt = Annotated[
    int,
    tyro.constructors.PrimitiveConstructorSpec(
        nargs=1,
        metavar="N",
        instance_from_str=lambda args: _parse_positive_int(args[0]),
        is_instance=lambda v: isinstance(v, int) and v >= 1,
        str_from_instance=lambda v: [str(v)],
    ),
]

type _ProjectsArg = Annotated[Path, tyro.conf.arg(help_behavior_hint=_relative_default)]


@dataclasses.dataclass
class Collect:
    """Collect type-coverage report data for curated projects."""

    data_dir: Path
    """Directory to write `{package}/{version}.json.gz` files into."""

    projects: _ProjectsArg = Path(PROJECTS_PATH)
    """Path to projects TOML file.  Data of unlisted projects is only removed when this
    is the default projects file, so a subset can be recollected in place."""

    clean: bool = False
    """Remove all previously collected reports before collecting."""

    backfill_since: dt.date = dt.date(2025, 1, 1)
    """Collect versions uploaded on or after this date."""

    backfill_limit: _PositiveInt = 1
    """Maximum number of versions to backfill per project."""

    jobs: _PositiveInt | None = None
    """Maximum number of projects to collect concurrently.
    Defaults to the CPU count, capped at 8."""


@dataclasses.dataclass
class Dashboard:
    """Build the markdown dashboard pages from collected data."""

    data_dir: Path
    """Directory containing collected `{package}/{version}.json.gz` files."""

    site_dir: Path
    """Output directory for generated markdown pages."""

    projects: _ProjectsArg = Path(PROJECTS_PATH)
    """Path to projects TOML file."""


@dataclasses.dataclass
class Preview:
    """Preview the docs site locally."""

    clean: bool = False
    """Re-extract report data even if the data branch SHA is unchanged."""

    serve_args: tyro.conf.Positional[tuple[str, ...]] = ()
    """Extra arguments forwarded to `zensical serve`."""


async def _run(cmd: Collect | Dashboard | Preview) -> None:
    match cmd:
        case Collect():
            from typestats_site.collect import clean_data, collect_all

            if cmd.clean:
                await clean_data(anyio.Path(cmd.data_dir))

            # only the default projects file lists every project, so only then prune
            projects = anyio.Path(cmd.projects)
            prune = await projects.resolve() == await PROJECTS_PATH.resolve()
            await collect_all(
                anyio.Path(cmd.data_dir),
                cmd.projects,
                backfill_since=cmd.backfill_since,
                backfill_limit=cmd.backfill_limit,
                jobs=cmd.jobs,
                prune=prune,
            )

        case Dashboard():
            from typestats_site.dashboard import build_site

            await build_site(
                anyio.Path(cmd.data_dir),
                anyio.Path(cmd.site_dir),
                cmd.projects,
            )

        case Preview():
            from typestats_site.preview import preview

            await preview(clean=cmd.clean, serve_args=cmd.serve_args)


def app() -> None:
    setup_logging()

    prog = "typestats-site"
    desc = "Dashboard site generation and PyPI collection for typestats."

    cmd = tyro.cli(Collect | Dashboard | Preview, prog=prog, description=desc)

    anyio.run(_run, cmd)


if __name__ == "__main__":
    app()
