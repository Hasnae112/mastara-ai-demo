import unicodedata


def key(value: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def unique(values):
    seen = set()
    for value in values:
        token = key(value)
        if token in seen:
            raise ValueError(f"Doublon : {value}")
        seen.add(token)
