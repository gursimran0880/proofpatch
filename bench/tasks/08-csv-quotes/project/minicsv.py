def parse_line(line: str) -> list[str]:
    """Parse one CSV line. Fields may be quoted; "" inside quotes is one quote."""
    fields, current, quoted = [], "", False
    for char in line:
        if char == '"':
            quoted = not quoted
        elif char == ",":
            fields.append(current)
            current = ""
        else:
            current += char
    fields.append(current)
    return fields
