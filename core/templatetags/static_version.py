from pathlib import Path

from django import template
from django.contrib.staticfiles import finders

register = template.Library()


@register.simple_tag
def static_version(path):
    """Return the source asset's mtime for predictable browser cache busting."""
    try:
        resolved = finders.find(path)
        if isinstance(resolved, (list, tuple)):
            resolved = resolved[0] if resolved else None
        return str(Path(resolved).stat().st_mtime_ns) if resolved else '0'
    except (OSError, TypeError, ValueError):
        return '0'
