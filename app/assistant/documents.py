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


class Document(NamedTuple):
    title: str
    chunks: list[str]
    withheld: list[str]
    reasons: list[str]


def read(doc_id: str, title: str, content: str) -> Document:
    """O que será indexado, as frases que a política retém e os motivos para recusar o documento inteiro.

    A publicação e a reindexação partem do mesmo texto original e chegam ao mesmo resultado.
    """
    shown = " ".join(policy.visible_text(title).split()) or doc_id
    top_headings: list[str] = []
    sections: list[tuple[str, list[str]]] = [("", [])]
    for line in policy.visible_text(content).splitlines():
        if line.startswith("## "):
            sections.append((f" | {line[3:].strip()}", []))
        elif line.startswith("# "):
            top_headings.append(line)
        else:
            sections[-1][1].append(line)

    def screen_all(name: str, keep_addresses: bool) -> list[policy.Screened]:
        # O título principal e a seção vazia não vão para o índice, mas também podem trazer o pedido.
        bodies = ["\n".join([f"# {name}{heading}", *lines]) for heading, lines in sections]
        return [policy.screen(text, keep_addresses=keep_addresses) for text in [f"# {name}", *top_headings, *bodies]]

    screened, withheld = screen_all(shown, True), []
    if screened[0].withheld or any(part.has_request for part in screened):
        withheld = policy.screen(f"# {shown}", keep_addresses=False).withheld
        shown = doc_id if withheld else shown
        screened = screen_all(shown, False)
    withheld += [sentence for part in screened for sentence in part.withheld]
    chunks = [chunk for part in screened[-len(sections):] for chunk in split(part.text)]
    # O texto original inclui o que está escondido; nos trechos, o cabeçalho pode ter mudado de vizinho.
    screened += [policy.screen(text) for text in (title, content, *chunks)]
    reasons = [reason for part in screened for reason in part.reasons]
    return Document(shown, chunks, list(dict.fromkeys(withheld)), list(dict.fromkeys(reasons)))


def split(section: str) -> list[str]:
    """Divide uma seção em trechos, cada um com o cabeçalho, que falta se foi retido inteiro."""
    header, _, body = section.partition("\n") if section.startswith("# ") else ("", "", section)
    chunks, current = [], ""
    for paragraph in body.strip().split("\n\n"):
        if current and len(current) + len(paragraph) > config.CHUNK_MAX_CHARS:
            chunks.append(f"{header}\n{current.strip()}")
            current = ""
        current += paragraph + "\n\n"
    if current.strip():
        chunks.append(f"{header}\n{current.strip()}")
    return chunks
