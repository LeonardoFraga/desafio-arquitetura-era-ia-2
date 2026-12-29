"""Leitura, divisão em trechos e avaliação de um documento, sem banco nem rede."""

from typing import NamedTuple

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


def read(title: str, content: str) -> tuple[list[str], list[str], list[str]]:
    """Os trechos do documento, já sem as frases que a política retém, essas frases e os motivos de recusa."""
    sections: list[tuple[str, list[str]]] = [(f"# {title}", [])]
    for line in policy.visible_text(content).splitlines():
        if line.startswith("## "):
            sections.append((f"# {title} | {line[3:].strip()}", []))
        elif not line.startswith("# "):
            sections[-1][1].append(line)

    chunks, withheld, reasons = [], [], []
    for header, lines in sections:
        body = "\n".join(lines).strip()
        if not body:
            continue
        screened = policy.screen(f"{header}\n{body}")
        withheld += screened.withheld
        reasons += screened.reasons
        # O cabeçalho inteiro pode ter sido retido.
        header, _, body = screened.text.partition("\n") if screened.text.startswith("# ") else ("", "", screened.text)
        current = ""
        for paragraph in body.split("\n\n"):
            if current and len(current) + len(paragraph) > config.CHUNK_MAX_CHARS:
                chunks.append(f"{header}\n{current.strip()}")
                current = ""
            current += paragraph + "\n\n"
        if current.strip():
            chunks.append(f"{header}\n{current.strip()}")
    return chunks, withheld, reasons


class Review(NamedTuple):
    title: str
    withheld: list[str]
    reasons: list[str]


def review(doc_id: str, title: str, content: str) -> Review:
    """O que a publicação aceita: avalia o que foi enviado, com o que está escondido, e o que será indexado."""
    shown = " ".join(policy.visible_text(title).split())
    held_title = policy.screen(f"# {shown}").withheld
    if held_title or not shown:
        shown = doc_id
    chunks, withheld, reasons = read(shown, content)
    for text in (title, content, *chunks):
        reasons += policy.screen(text).reasons
    return Review(shown, held_title + withheld, list(dict.fromkeys(reasons)))
