# Minimal recreation: column alignment is accepted but ignored;
# the separator is dashes stretched to header width, no markers.


def format_table(headers, rows, alignments=None):
    if alignments is None:
        alignments = ["left"] * len(headers)
    lines = ["| " + " | ".join(f"{header}" for header in headers) + " |"]
    separator = " | ".join("-" * max(3, len(str(header))) for header in headers)
    lines.append("| " + separator + " |")
    for row in rows:
        lines.append("| " + " | ".join(f"{cell}" for cell in row) + " |")
    return "\n".join(lines)
