# Minimal recreation: fixed-size slicing splits words mid-way.


def chunk_text(text, size):
    return [text[i : i + size] for i in range(0, len(text), size)]
