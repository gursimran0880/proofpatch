from settings.defaults import DEFAULTS


def merge(base: dict, extra: dict) -> dict:
    """Return base updated with extra. Nested dictionaries are merged too."""
    for key, value in extra.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            merge(base[key], value)
        else:
            base[key] = value
    return base


def load(user: dict) -> dict:
    return merge(DEFAULTS, user)
