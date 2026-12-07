import tomllib
from pathlib import Path
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field, field_validator

from ._type import ModuleAliases, StrPath

__all__ = "Project", "load_projects"


class Project(BaseModel):
    model_config: ClassVar = ConfigDict(frozen=True)

    name: str
    exclude: tuple[str, ...] = Field(default=())
    no_deps: bool = False
    # optional extras whose distributions (e.g. sidecar packages) are also analysed
    extras: tuple[str, ...] = Field(default=())
    # modules to report under another name, as a TOML table of dotted module names,
    # e.g. `{ scenario = "ops.testing" }`; quote dotted keys: `{ "a.b" = "c" }`.
    # Modules of a `*-stubs` package are not aliased.
    aliases: ModuleAliases = Field(default=())

    @field_validator("aliases", mode="before")
    @classmethod
    def _aliases_from_table(cls, val: object) -> object:
        return tuple(val.items()) if isinstance(val, dict) else val

    @field_validator("aliases")
    @classmethod
    def _check_aliases(cls, val: ModuleAliases) -> ModuleAliases:
        for name in (name for pair in val for name in pair):
            if not all(part.isidentifier() for part in name.split(".")):
                msg = f"invalid module name: {name!r}"
                raise ValueError(msg)
        if len({module for module, _ in val}) < len(val):
            msg = "duplicate aliased module"
            raise ValueError(msg)
        return val


def load_projects(path: StrPath) -> list[Project]:
    """Load projects from a TOML file."""
    data = Path(path).read_bytes()
    parsed = tomllib.loads(data.decode())
    return [Project(**entry) for entry in parsed.get("projects", [])]
