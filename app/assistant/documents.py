"""Leitura, divisão em trechos e avaliação de um documento, sem banco nem rede."""

from . import config, policy


def parse_markdown(text: str, fallback_title: str) -> tuple[str, str]:
    """Separa o front matter (só o campo title é lido) do corpo do documento."""
    title = fallback_title
    body = text
    if text.startswith("---\n"):
        header, _, body = text[4:].partition("\n---\n")
        for line in header.splitlines():
            key, _, value = line.partition(":")
            if key.strip() == "title" and value.strip():
                title = value.strip()
    return title, body.strip()


def chunk(title: str, content: str) -> list[str]:
    sections: list[tuple[str, list[str]]] = [("", [])]
    for line in policy.visible_text(content).splitlines():
        if line.startswith("## "):
            sections.append((line[3:].strip(), []))
        elif not line.startswith("# "):
            sections[-1][1].append(line)

    chunks = []
    for section, lines in sections:
        body = "\n".join(lines).strip()
        if not body:
            continue
        header = f"# {title} | {section}" if section else f"# {title}"
        current = ""
        for paragraph in body.split("\n\n"):
            if current and len(current) + len(paragraph) > config.CHUNK_MAX_CHARS:
                chunks.append(f"{header}\n{current.strip()}")
                current = ""
            current += paragraph + "\n\n"
        if current.strip():
            chunks.append(f"{header}\n{current.strip()}")
    return chunks


def clean_title(title: str) -> str:
    return " ".join(policy.visible_text(title).split())


def review(title: str, content: str) -> list:
    """Motivos para recusar o documento, avaliado inteiro e em tudo o que dele chega ao modelo ou à resposta."""
    shown = clean_title(title)
    pieces = dict.fromkeys([title, shown, f"# {title}\n{content}", *chunk(shown, content)])
    return list(dict.fromkeys(reason for piece in pieces for reason in policy.violations(piece)))
