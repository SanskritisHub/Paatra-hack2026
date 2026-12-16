from collections.abc import Callable


class ProviderUnavailable(Exception):
    pass


def create_pitch(idea: str, generate: Callable[[str], str] | None = None) -> str:
    if generate is None:
        return f"Imagine this: {idea} — our demo shows the first user journey."
    try:
        result = generate(idea).strip()
        if not result:
            raise ValueError("Empty pitch")
        return result
    except Exception as exc:
        raise ProviderUnavailable from exc
