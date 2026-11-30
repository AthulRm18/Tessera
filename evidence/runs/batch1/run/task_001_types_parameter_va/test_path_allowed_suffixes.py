# TEST_CODE
from __future__ import annotations

import inspect
import os
import pathlib
import typing

import click
import pytest
from click.testing import CliRunner


# AC1
def test_valid_configuration_and_positional_compatibility():
    class Suffix(str):
        pass

    class Suffixes(tuple):
        pass

    suffixes = Suffixes((Suffix(".txt"), ".txt"))
    path = click.Path(False, True, True, False, True, False, False, None, False,
                      allowed_suffixes=suffixes)
    assert path.allowed_suffixes is suffixes
    assert click.Path().allowed_suffixes is None
    assert click.Path(allowed_suffixes=None).allowed_suffixes is None
    assert inspect.signature(click.Path).parameters["allowed_suffixes"].kind \
        is inspect.Parameter.KEYWORD_ONLY
    with pytest.raises(TypeError):
        click.Path(False, True, True, False, True, False, False, None, False, (".txt",))


@pytest.mark.parametrize("value", [[], ".txt", 1, (1,), ("", 1), (None, "")])
# AC1
def test_invalid_configuration_types(value):
    with pytest.raises(TypeError) as exc:
        click.Path(allowed_suffixes=value)
    assert str(exc.value) == "allowed_suffixes must be a tuple of strings or None"


@pytest.mark.parametrize("value", [(), ("",), (".txt", "")])
# AC1
def test_invalid_configuration_empty_suffixes(value):
    with pytest.raises(ValueError) as exc:
        click.Path(allowed_suffixes=value)
    assert str(exc.value) == "allowed_suffixes must contain at least one non-empty string"


# AC2
def test_matching_is_case_sensitive_and_uses_complete_path(tmp_path):
    path = click.Path(allowed_suffixes=(".txt", "tail", os.sep + "leaf"))
    for value in ("report.txt", "longtail", str(tmp_path / "leaf")):
        assert path.convert(value, None, None) == value

    for value in ("report.TXT", "report.txt.bak", "TAIL", "leaf"):
        with pytest.raises(click.BadParameter) as exc:
            path.convert(value, None, None)
        assert exc.value.message == "Path has an invalid suffix."

    assert click.Path(allowed_suffixes=None).convert("anything", None, None) == "anything"


# AC3
def test_bytes_and_pathlike_inputs_and_output_types(tmp_path):
    class BytesPath:
        def __init__(self, value):
            self.value = value

        def __fspath__(self):
            return self.value

    text = str(tmp_path / "café.txt")
    raw = os.fsencode(text)
    pathlike = pathlib.Path(text)
    bytes_pathlike = BytesPath(raw)
    path = click.Path(allowed_suffixes=(".txt",))

    assert path.convert(raw, None, None) == raw
    assert path.convert(pathlike, None, None) is pathlike
    assert path.convert(bytes_pathlike, None, None) is bytes_pathlike
    assert click.Path(path_type=str, allowed_suffixes=(".txt",)).convert(
        bytes_pathlike, None, None
    ) == text
    assert click.Path(path_type=bytes, allowed_suffixes=(".txt",)).convert(
        pathlike, None, None
    ) == raw
    assert click.Path(path_type=pathlib.Path, allowed_suffixes=(".txt",)).convert(
        text, None, None
    ) == pathlike

    with pytest.raises(click.BadParameter) as exc:
        path.convert(BytesPath(os.fsencode(str(tmp_path / "bad.bin"))), None, None)
    assert exc.value.message == "Path has an invalid suffix."


@pytest.mark.skipif(os.name == "nt", reason="POSIX filesystem surrogate escapes")
# AC3
def test_bytes_use_filesystem_decoding(tmp_path):
    raw = os.fsencode(tmp_path) + b"/name-\xff"
    suffix = os.fsdecode(b"\xff")
    path = click.Path(allowed_suffixes=(suffix,))
    assert path.convert(raw, None, None) == raw
    assert click.Path(path_type=str, allowed_suffixes=(suffix,)).convert(
        raw, None, None
    ) == os.fsdecode(raw)


# AC3
def test_resolution_is_used_for_suffix_matching(tmp_path):
    target = tmp_path / "target.txt"
    target.write_text("content")
    link = tmp_path / "link.bin"
    try:
        link.symlink_to(target)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks are unavailable")

    resolved = click.Path(exists=True, resolve_path=True, allowed_suffixes=(".txt",))
    assert resolved.convert(str(link), None, None) == os.path.realpath(link)
    assert resolved.convert(os.fsencode(link), None, None) == os.path.realpath(
        os.fsencode(link)
    )
    with pytest.raises(click.BadParameter):
        click.Path(exists=True, allowed_suffixes=(".txt",)).convert(str(link), None, None)
    with pytest.raises(click.BadParameter):
        click.Path(exists=True, resolve_path=True, allowed_suffixes=(".bin",)).convert(
            str(link), None, None
        )

    missing = tmp_path / "folder" / ".." / "missing.txt"
    assert resolved.__class__(
        resolve_path=True, allowed_suffixes=(".txt",)
    ).convert(str(missing), None, None) == os.path.realpath(missing)


# AC4
def test_mismatch_retains_parameter_and_context():
    param = click.Option(["--path"])
    ctx = click.Context(click.Command("cli"))
    path = click.Path(allowed_suffixes=(".txt",))
    with pytest.raises(click.BadParameter) as exc:
        path.convert("bad.bin", param, ctx)
    assert exc.value.message == "Path has an invalid suffix."
    assert exc.value.param is param
    assert exc.value.ctx is ctx


# AC4
def test_existing_existence_and_kind_errors_take_precedence(tmp_path):
    missing = tmp_path / "missing.bin"
    with pytest.raises(click.BadParameter) as exc:
        click.Path(exists=True, allowed_suffixes=(".txt",)).convert(missing, None, None)
    assert exc.value.message == f"Path {str(missing)!r} does not exist."

    file = tmp_path / "file.bin"
    file.write_text("content")
    with pytest.raises(click.BadParameter) as exc:
        click.Path(file_okay=False, allowed_suffixes=(".txt",)).convert(file, None, None)
    assert exc.value.message == f"Directory {str(file)!r} is a file."

    directory = tmp_path / "dir.bin"
    directory.mkdir()
    with pytest.raises(click.BadParameter) as exc:
        click.Path(dir_okay=False, allowed_suffixes=(".txt",)).convert(
            directory, None, None
        )
    assert exc.value.message == f"File {str(directory)!r} is a directory."


@pytest.mark.parametrize(
    ("options", "denied_mode", "description"),
    [
        ({"readable": True}, os.R_OK, "readable"),
        ({"readable": False, "writable": True}, os.W_OK, "writable"),
        ({"readable": False, "executable": True}, os.X_OK, "executable"),
    ],
)
# AC4
def test_existing_permission_errors_take_precedence(
    tmp_path, monkeypatch, options, denied_mode, description
):
    file = tmp_path / "file.bin"
    file.write_text("content")
    monkeypatch.setattr(os, "access", lambda value, mode: mode != denied_mode)
    path = click.Path(allowed_suffixes=(".txt",), **options)
    with pytest.raises(click.BadParameter) as exc:
        path.convert(str(file), None, None)
    assert exc.value.message == f"Path {str(file)!r} is not {description}."


# AC4
def test_cli_uses_existing_bad_parameter_format():
    @click.command(name="cli")
    @click.option("--path", type=click.Path(allowed_suffixes=(".txt",)))
    def cli(path):
        click.echo(path)

    runner = CliRunner()
    result = runner.invoke(cli, ["--path", "bad.bin"])
    assert result.exit_code == 2
    assert result.output == (
        "Usage: cli [OPTIONS]\n"
        "Try 'cli --help' for help.\n"
        "\n"
        "Error: Invalid value for '--path': Path has an invalid suffix.\n"
    )
    result = runner.invoke(cli, ["--path", "good.txt"])
    assert result.exit_code == 0
    assert result.output == "good.txt\n"


# AC5
def test_dash_exemption_respects_existing_eligibility(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    path = click.Path(exists=True, allow_dash=True, allowed_suffixes=(".txt",))
    assert path.convert("-", None, None) == "-"
    assert path.convert(b"-", None, None) == b"-"
    assert click.Path(
        allow_dash=True, path_type=bytes, allowed_suffixes=(".txt",)
    ).convert("-", None, None) == b"-"

    for restricted in (
        click.Path(allow_dash=False, allowed_suffixes=(".txt",)),
        click.Path(allow_dash=True, file_okay=False, allowed_suffixes=(".txt",)),
    ):
        with pytest.raises(click.BadParameter) as exc:
            restricted.convert("-", None, None)
        assert exc.value.message == "Path has an invalid suffix."

    with pytest.raises(click.BadParameter):
        path.convert("other.bin", None, None)


# AC6
def test_metadata_preserves_existing_entries_and_original_tuple():
    suffixes = (".txt", ".log", ".txt")
    options = {"exists": True, "dir_okay": False, "allow_dash": True}
    original = click.Path(**options).to_info_dict()
    disabled = click.Path(**options, allowed_suffixes=None).to_info_dict()
    configured = click.Path(**options, allowed_suffixes=suffixes).to_info_dict()

    assert "allowed_suffixes" not in original
    assert disabled == original
    assert configured == {**original, "allowed_suffixes": suffixes}
    assert configured["allowed_suffixes"] is suffixes


# AC6
def test_path_info_dict_describes_optional_suffixes():
    from click.types import PathInfoDict

    hints = typing.get_type_hints(PathInfoDict)
    assert hints["allowed_suffixes"] == tuple[str, ...]
    assert "allowed_suffixes" in PathInfoDict.__optional_keys__
    assert "exists" in PathInfoDict.__required_keys__
    assert hints["exists"] is bool


# AC7
def test_cli_feature_integration_with_existing_validation():
    @click.command()
    @click.argument(
        "path",
        type=click.Path(exists=True, dir_okay=False, allowed_suffixes=(".txt",)),
    )
    def cli(path):
        click.echo(path)

    runner = CliRunner()
    with runner.isolated_filesystem():
        pathlib.Path("good.txt").write_text("content")
        pathlib.Path("bad.bin").write_text("content")
        pathlib.Path("folder.bin").mkdir()

        assert runner.invoke(cli, ["good.txt"]).output == "good.txt\n"
        mismatch = runner.invoke(cli, ["bad.bin"])
        assert mismatch.exit_code == 2
        assert "Invalid value for 'PATH': Path has an invalid suffix." in mismatch.output
        missing = runner.invoke(cli, ["missing.bin"])
        assert missing.exit_code == 2
        assert "does not exist." in missing.output
        directory = runner.invoke(cli, ["folder.bin"])
        assert directory.exit_code == 2
        assert "is a directory." in directory.output
