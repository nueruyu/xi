from pathlib import PurePosixPath

from ...project import Project


def python_root_module(project: Project) -> str:
    module = project.options.get("module")
    if not isinstance(module, str):
        raise ValueError(f"Expected a Python module for {project.root}")
    return module


def source_root(project: Project) -> PurePosixPath:
    return project.source.joinpath(*python_root_module(project).split("."))


def python_module(project: Project, path: PurePosixPath) -> str:
    source = source_root(project)
    if not path.is_relative_to(source):
        raise ValueError(f"{path} is outside the Python package {source}")
    parts = path.relative_to(source).parts
    if parts and path.suffix == ".py":
        parts = parts[:-1] if path.stem == "__init__" else (*parts[:-1], path.stem)
    return ".".join((python_root_module(project), *parts))
