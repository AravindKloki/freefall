"""Fixed, backwards-compatible native output sizes and temporal profiles."""

PROFILES = {
    "vertical": (720, 1280, 30),
    "landscape": (1280, 720, 30),
    "vertical-hd": (1080, 1920, 60),
    "landscape-hd": (1920, 1080, 60),
}


def get_profile(name):
    if not isinstance(name, str) or name not in PROFILES:
        raise ValueError("Unsupported media format")
    return PROFILES[name]
