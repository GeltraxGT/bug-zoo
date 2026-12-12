# Minimal recreation: cells containing "|" break the table row.


def format_row(row):
    return "| " + " | ".join(str(cell) for cell in row) + " |"


def format_table(headers, rows):
    lines = [format_row(headers)]
    lines.append("| " + " | ".join("---" for _ in headers) + " |")
    for row in rows:
        lines.append(format_row(row))
    return "\n".join(lines)
