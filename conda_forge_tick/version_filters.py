"""Version filtering utilities for conda-forge bot.

This module provides centralized logic for filtering versions based on
various criteria configured in conda-forge.yml files.
"""

import fnmatch
import logging
import re
from collections.abc import Mapping
from typing import Any

from rattler_build_conda_compat.loader import load_yaml
from ruamel.yaml.error import YAMLError

from conda_forge_tick.utils import get_keys_default, get_recipe_schema_version

logger = logging.getLogger(__name__)


def is_tag_ignored(attrs: Mapping[str, Any], tag: str) -> bool:
    """Check if a repo tag is ignored.

    Parameters
    ----------
    attrs
        The node attributes containing conda-forge.yml configuration.
    tag
        The tag to check.

    Returns
    -------
    bool
        True if the tag should be ignored, False otherwise.
    """
    tag_ignored = False

    allowed_tag_globs = get_keys_default(
        attrs,
        ["conda-forge.yml", "bot", "version_updates", "allowed_tag_globs"],
        {},
        None,
    )
    if isinstance(allowed_tag_globs, str):
        allowed_tag_globs = [allowed_tag_globs]

    if allowed_tag_globs is not None:
        if not any(fnmatch.fnmatch(tag, glb) for glb in allowed_tag_globs):
            tag_ignored = True

    return tag_ignored


def is_version_ignored(attrs: Mapping[str, Any], version: str) -> bool:
    """Check if a version should be ignored based on the `conda-forge.yml` file.

    It handles both explicit version exclusions and odd/even version filtering.

    Parameters
    ----------
    attrs
        The node attributes containing conda-forge.yml configuration.
    version
        The version string to check.

    Returns
    -------
    bool
        True if the version should be ignored, False otherwise.
    """
    version_updates = get_keys_default(
        attrs,
        ["conda-forge.yml", "bot", "version_updates"],
        {},
        {},
    )

    normalized_version = version.replace("-", ".").replace("_", ".")

    versions_to_ignore = version_updates.get("exclude", [])
    if normalized_version in versions_to_ignore or version in versions_to_ignore:
        logger.debug("Version %s is explicitly excluded in conda-forge.yml", version)
        return True

    if version_updates.get("even_odd_versions", False):
        try:
            version_parts = normalized_version.split(".")
            if len(version_parts) >= 2 and int(version_parts[1]) % 2 == 1:
                logger.debug(
                    "Version %s has odd minor version (%s) and even_odd_versions is enabled",
                    version,
                    version_parts[1],
                )
                return True
        except (ValueError, IndexError):
            logger.debug("Could not parse version %s for odd/even filtering", version)
            pass

    return False


def filter_version(attrs: Mapping[str, Any], version) -> str | bool:
    """Filter a version, returning False if ignored, version otherwise.

    Parameters
    ----------
    attrs
        The node attributes containing conda-forge.yml configuration.
    version
        The version to check (can be string, False, or other types).

    Returns
    -------
    Union[str, bool]
        False if the version should be ignored, the original version otherwise.
    """
    if version and is_version_ignored(attrs, str(version)):
        return False
    else:
        return version


def get_recipe_version_epoch(attrs: Mapping[str, Any]) -> str | None:
    """Return the literal epoch applied by a v1 recipe to its upstream version."""
    current_version = str(attrs.get("version", ""))
    epoch, separator, _ = current_version.partition("!")
    if not separator or get_recipe_schema_version(attrs) != 1:
        return None

    raw_recipe = attrs.get("raw_meta_yaml")
    if not isinstance(raw_recipe, str):
        return None
    try:
        recipe = load_yaml(raw_recipe)
    except YAMLError:
        return None

    package = recipe.get("package") if isinstance(recipe, Mapping) else None
    package_version = package.get("version") if isinstance(package, Mapping) else None
    if isinstance(package_version, str):
        match = re.fullmatch(r"([0-9]+)!\$\{\{\s*version\s*\}\}", package_version)
        if match and match[1] == epoch:
            return epoch
    return None


def version_with_epoch(version: str, epoch: str | None) -> str:
    """Qualify an upstream version for comparison or PR bookkeeping."""
    if epoch is not None and "!" not in version:
        return f"{epoch}!{version}"
    return version
