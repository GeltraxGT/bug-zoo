# Minimal recreation: the overlap parameter is accepted but ignored.


def chunk_text(text, size, overlap=0):
    return [text[i : i + size] for i in range(0, len(text), size)]
