"""The description of a plugin as `GET /api/v2/plugins/<id>/describe` gives it."""

from __future__ import annotations

from typing import Any

from ..plugins.manifest import Manifest
from ..plugins.setting_specs import SettingSpec
from ..plugins.values import default_value


def described_setting(spec: SettingSpec, revealed: tuple[str, ...] = ()) -> dict[str, Any]:
    """Return one setting (or one field of a list) in the form of `describe`."""
    counted = spec.type in ("search", "list")
    return {
        "key": spec.key,
        "type": spec.type,
        "label": spec.label,
        "hint": spec.hint,
        "default": None if spec.type == "secret" else default_value(spec),
        "options": list(spec.options) if spec.type == "choice" else None,
        "min": spec.minimum,
        "max": spec.max_items if counted else spec.maximum,
        "pattern": spec.pattern,
        "display_only": spec.display_only,
        "reveals": spec.key in revealed,
        "year": spec.year if spec.type == "date" else None,
        "fields": [described_setting(field) for field in spec.fields] or None,
        "item": spec.item,
        "browse": spec.browse,
        "show_value": spec.show_value,
        "check": spec.check,
        "secret": spec.secret,
        "follows_language": spec.follows_language,
    }


def described(manifest: Manifest) -> dict[str, Any]:
    """Return the checked description of a plugin with the schema of its settings."""
    settings = [described_setting(spec, manifest.reveals) for spec in manifest.settings]
    return {
        "id": manifest.id,
        "name": manifest.name,
        "summary": manifest.summary,
        "notice": manifest.notice,
        "icon": manifest.icon,
        "version": manifest.version,
        "has_source": manifest.has_source,
        "interval_s": manifest.interval_s,
        "live_interval_s": manifest.live_interval_s,
        "network_optional": manifest.network_optional,
        "area": list(manifest.area) if manifest.area else None,
        "regions": list(manifest.regions),
        "network": list(manifest.network),
        "uses": list(manifest.uses),
        "detail": manifest.detail,
        "settings": settings,
    }
