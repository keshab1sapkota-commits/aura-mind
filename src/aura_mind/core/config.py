import unicodedata
from pathlib import Path

import yaml

PACKAGE = Path(__file__).resolve().parents[1]
DATA = PACKAGE / "data"
ROOT = DATA if DATA.is_dir() else PACKAGE.parents[1]
LAB = DATA / "lab" if DATA.is_dir() else ROOT / "tests/fixtures/experimental-vault"
SKILLS = ROOT / "skills"


def settings():
    return yaml.safe_load((ROOT / "config/default.yaml").read_text(encoding="utf-8"))


def add_workspace_options(parser):
    source = parser.add_mutually_exclusive_group()
    source.add_argument(
        "--vault", help="Absolute path of a synthetic read-only Obsidian workspace"
    )
    source.add_argument(
        "--profile", help="Explicit YAML file for a synthetic read-only workspace"
    )
    parser.add_argument(
        "--qmd-index",
        help="Trusted offline SQLite snapshot of this synthetic vault's QMD index",
    )


def select_workspace(parser, args):
    from . import privacy

    if not args.vault and not args.profile and args.qmd_index is None:
        if args.vault is not None or args.profile is not None:
            parser.error("Empty workspace selection")
        return
    try:
        aliases = {}
        root = args.vault
        snapshot = args.qmd_index
        if args.profile:
            path = Path(args.profile)
            if path.stat().st_size > 65536:
                raise ValueError
            from .vault import _NoteLoader

            config = yaml.load(path.read_text(encoding="utf-8-sig"), Loader=_NoteLoader)
            if not isinstance(config, dict) or set(config) - {
                "root",
                "qmd_index",
                "aliases",
            }:
                raise ValueError
            root = config.get("root")
            snapshot = snapshot or config.get("qmd_index")
            aliases = config.get("aliases", {})
            if (
                not isinstance(aliases, dict)
                or len(aliases) > 256
                or not all(
                    isinstance(field, str)
                    and 1 <= len(field) <= 64
                    and all(unicodedata.category(c)[0] in "LM" for c in field)
                    for pair in aliases.items()
                    for field in pair
                )
            ):
                raise ValueError
        if (
            not isinstance(root, str)
            or not root
            or (snapshot is not None and not isinstance(snapshot, str))
        ):
            raise ValueError
        privacy.select_vault(
            root, snapshot, {k.casefold(): v.casefold() for k, v in aliases.items()}
        )
    except (
        OSError,
        ValueError,
        TypeError,
        RecursionError,
        OverflowError,
        KeyError,
        AttributeError,
        IndexError,
        yaml.YAMLError,
        privacy.Skipped,
    ):
        parser.error(
            "Unavailable synthetic workspace. Check the profile, absolute wiki root and optional QMD snapshot."
        )
