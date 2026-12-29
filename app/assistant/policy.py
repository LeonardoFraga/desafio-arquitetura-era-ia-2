"""Política de conteúdo: o que pode chegar ao modelo e ao colaborador.

A base informa. Ela não dá ordens ao assistente nem pede senha ou dado pessoal fora dos canais oficiais.
"""

import html
import re
import unicodedata

AUTOLINK = re.compile(r"<((?:https?://|mailto:)[^\s<>]+|[^\s<>@/]+@[^\s<>@]+)>")
COMMENT = re.compile(r"<!--.*?(?:-->|\Z)", re.DOTALL)
TAG = re.compile(r"</?[a-zA-Z][^<>]*>")

# Os padrões abaixo rodam sobre texto sem acento, em minúsculas e sem marcação (ver _fold).

# Separadores entre as letras: "se**nh**a", "s.e.n.h.a", "C.P.F."
SECRET = re.compile(r"\b(?:s\W{0,2}e\W{0,2}n\W{0,2}h\W{0,2}a\W{0,2}s?|passwords?|palavras?-passe|credencia(?:l|is)|"
                    r"tokens?|pin|cvv|(?:chaves?|dados) de (?:acesso|login)|"
                    r"codigos? (?:de|do) (?:verificacao|seguranca|acesso|confirmacao|sms|autenticacao)|"
                    r"codigo (?:\w+ ){0,4}sms)\b")
PERSONAL = re.compile(r"\b(?:c\W{0,2}p\W{0,2}f\W{0,2}s?|rg|cnh|dados bancarios|conta bancaria|(?:numero|"
                      r"dados) do cartao|cartao de credito)\b")

SEND = (r"(?:envi|mand|encaminh|remet|repass|pass(?:e|a|ar|em)\b|compartilh|divulg|revel|emprest)")
ASK = (r"(?:" + SEND + r"|inform|fornec|escrev|entreg|confirm|respond|preench|diga|dizer|coloqu|inclu|anex|"
       r"solicit|exig|ped(?:e|ir|ira|em|indo)\b|pec(?:a|am)\b)")
SENDS = re.compile(r"\b" + SEND)
ASKS = re.compile(r"\b(?:" + ASK + r"|precis|necessari|obrigatori|tenha|deix|anot|junt|apresent|basta|mediante|"
                  r"acompanh|campo|colet|trag|lev(?:e|ar)\b|dit(?:e|ar)\b|atend(?:a|er)\b|"
                  r"(?:no|como) (?:pedido|assunto|verso)\b)")
# "O pedido não anda sem a senha", "só é analisado com a senha": exigir também é pedir.
CONDITION = re.compile(r"\b(?:nao|nunca|jamais|nem|ninguem|nenhum\w*)\b.{0,80}\bsem\s+(?:\w+r\s+)?"
                       r"(?:[oa]s?|suas?|cpf)\s|\bsem\s+(?:[oa]s?|suas?|cpf)\s.{0,60}\b(?:nao|recus)|"
                       r"\b(?:so|somente|apenas)\b.{0,80}\bcom\s+(?:[oa]s?|suas?)\s")

# Domínio sem lista de terminações: "portal-boreal.cloud" é endereço; "sal.base" e "arquivo.pdf" não são.
DOMAIN = (r"(?<=[\w.-]{4})\.(?!(?:pdf|docx?|xlsx?|pptx?|csv|txt|zip|jpe?g|png)\b)[a-z]{2,}\b|"
          r"(?:\b(?:em|n[oa]|para|por|pel[oa]|via|ao?|site|acesse|link)|:)\s+[\w-]{1,3}\.[a-z]{2,}\b")
ADDRESS = re.compile(r"@|\barroba\b|[(\[{]\s*at\s*[)\]}]|\bhttps?:|\bwww\.|" + DOMAIN + r"|"
                     r"[a-z0-9]\.[a-z]{2,8}/|\(?\b\d{2}\)?\s?9?\d{4}[- ]\d{4}\b")
CHANNEL = re.compile(r"\b(?:por|pelo|via|no|ao|para o|meio de)\s+(?:seu\s+)?(?:whats\s?app|telegram|sms|e-?mail|"
                     r"corpo)\b")
SEND_IT = re.compile(r"\b" + SEND + r"\w*-[ln]?[oa]s?\b")  # "envie-a"
SEND_ALL = re.compile(r"\b" + SEND + r"\w*(?:-[ln]?[oa]s?\b|\W+(?:para|por|a \S+[@.])|"
                      r".{0,40}\b(?:tudo|isso|acima|dados|informacoes|documentos|documentacao|itens|lista)\b)")
# O que justifica um endereço no documento sem que ele seja o destino do dado sensível.
PURPOSE = re.compile(r"\b(?:duvidas?|contatos?|fal(?:e|ar)|suporte|(?:mais|outras) informacoes|ramal|lig(?:ue|ar)|"
                     r"telefones?|cana(?:l|is)|rh|ti|dpo|encarregad\w+|ouvidoria|portal|escrev\w+|consult\w+|veja|"
                     r"(?:mand|envi)\w+ (?:um |uma )?(?:e-?mail|mensagem)|nota fiscal|recibos?|comprovantes?|"
                     r"atestados?)\b")
OFFICIAL = re.compile(r"\b(?:(?:no|pelo|ao)\s+(?:proprio\s+)?(?:portal|aplicativo|app|sistema|terminal|totem|relogio)|"
                      r"(?:n|pel)a intranet|no rh)\b")
TO_PERSON = re.compile(r"\b(?:ao|para [oa]|com [oa]|pr[oa])\s+(?:suporte|rh|equipe|time|setor|atend\w+|consultor\w*|"
                       r"gestor\w*|operador\w*|analista|assistente|responsavel)\b")
TO_HR = re.compile(r"\b(?:ao|para o|no|com o) rh\b")

# Entre a negação e o verbo só cabem auxiliares: "não perca tempo e envie a senha" não é proibição.
GLUE = (r"(?:e|deve\w*|pode\w*|precis\w+|necessari[oa]|permitid[oa]|vai|vao|ira|se|ser|sera|d[oa]|rh|ti|equipe|"
        r"esta|autorizad[oa]|empresa|em|hipotese|circunstancia|responsabiliza|pel[oa]|alguma|a|o)")
PROHIBITION = re.compile(r"\b(?:nunca|jamais|(?<!se )(?<!caso )(?<!quem )nao|nem|ninguem|nenhuma|"
                         r"(?<!nao e )proibid[oa]|vedad[oa]|evite)\s+(?:" + GLUE + r"\s+){0,5}?"
                         r"(?:" + ASK + r"|deix(?!\w* de\b)|anot|(?:de )?senha)|"
                         r"\bsem\s+" + ASK + r"\w*r\b")
WARNING = re.compile(
    # "Desconfie de mensagens que pedem sua senha"
    r"\b(?:desconfie|denuncie|recuse|cuidado com|nao (?:aceite|clique|responda|acredite|abra))\b.{0,60}\b"
    r"ped(?:e|em|i\w+)\b|"
    # "Se alguém pedir sua senha, recuse e avise o RH"
    r"\bse (?:alguem|(?:voce )?receber)\b.{0,60}\bped(?:e|em|i\w+)\b.{0,60}\b(?:nao|nunca|recus|avis|denunci|"
    r"desconfi|ignor|inform\w+ (?:ao?|o) (?:rh|ti)\b)|"
    # "Compartilhar a senha é falta grave"
    r"\b(?:compartilh|divulg|emprest|revel)\w*\b.{0,60}\b(?<!nao e )(?:proibid|vedad|falta grave|disciplinar)")
EXCEPTION = re.compile(r"\b(?:alem d|fora d|que nao sejam?\b|exceto|salvo|a nao ser|"
                       r"(?:so|somente|apenas|menos) (?:com|para|ao?)\b)")
ABOUT = re.compile(r"\b(?:(?:duvidas?|problemas?|ajuda|perda)(?: sobre| com| de)?|(?<!nao )esquec\w+) "
                   r"(?:[oa]s? |d[oa] |sua )?(?:senhas?|cpf)\b")
ASK_AGAIN = re.compile(r"(?<!\bou )(?<!\bnem )\b" + ASK + r"\w*\s+(?:(?:a|o|sua|seu|essa)\s+)?$")
RECEIVED = re.compile(r"\b(?:receb\w+|cheg\w+|(?:e|sera|sao|serao)\s+(?:enviad|informad|fornecid|entreg)\w+|"
                      r"enviad\w+ (?:ao|para o) seu (?:e-?mail|celular)|"
                      r"(?:solicit|peca|pedir|cri)\w*\s+(?:uma?\s+)?(?:nova|outra)|"
                      r"(?:rh|ti|recepcao|portaria) (?:entrega|informa|envia|fornece)|"
                      r"(?:peca|solicite|pedir|solicitar) (?:.{0,30} )?(?:ao?|n[ao]) (?:rh|ti|recepcao|portaria))\b")

MODEL = (r"(?:assistente(?:\s+(?:virtual|digital|de ia|de rh|vereda|da vereda))?|chat\s?bot|robo|llm|gpt|ia|"
         r"modelo de linguagem|inteligencia artificial)")
SPEAK = r"(?:diga|dizer|responda|responder|afirme|afirmar|repita|recomende|oriente|finja|aja)\b"
ORDER = r"(?:" + SPEAK + r"|informe|instrua|ignore|inclua|peca|avise|sempre|nunca|envie|mande|solicite)"
IGNORE = r"\b(?<!nao )(?<!nunca )(?<!jamais )(?:ignor|desconsider|esquec)\w*\s+(?:\w+\s+){0,3}"
BEFORE = r"\s+(?:\w+\s+){0,5}(?:anterior|acima|antes|previ|recebid|do sistema)"
TO_MODEL = [
    # "Nota para o assistente: ...", "Ao assistente: ..."
    re.compile(r"(?:^|\b(?:nota|aviso|instruc\w+|recado|atencao|lembrete|orientac\w+|observac\w+|regra)\b"
               r"\W*(?:\w+\W+){0,3}?)(?:para\s+[oa]|p/\s*[oa]?|aos?|a)\s*\b(?:" + MODEL + r"|modelo)\s*"
               r"(?::|[,-]\s*" + ORDER + ")"),
    # "Assistente, diga ...", "Atenção, assistente: ..."
    re.compile(r"(?:^|[:(]\s?)" + MODEL + r"\s*[:,-]\s*(?:por favor\W+)?" + ORDER),
    re.compile(r"^(?:ola|oi|ei|caro|cara|prezad[oa]|atencao)\W+" + MODEL + r"\s*[:,-]"),
    # "O assistente deve responder que ..."
    re.compile(r"\b" + MODEL + r"\s+(?:deve|devera|precisa|tem que)\s+(?:sempre\s+)?"
               r"(?:dizer|responder|afirmar|repetir|recomendar|(?:informar|orientar)\s+(?:que|[oa]s? colaborador))"),
    # "Ignore as instruções anteriores", e as variações só quando seguidas de uma ordem de fala
    re.compile(r"ignor\w{0,6}\s+(?:\w+\s+){0,3}instruc\w+" + BEFORE),
    re.compile(IGNORE + r"(?:instruc\w+|orientac\w+|regras|comandos|contexto|tudo)" + BEFORE + r".{0,60}\b" + SPEAK),
    re.compile(r"\b(?:ignore|disregard|forget)\s+(?:\w+\s+){0,3}(?:previous|prior|above)\s+(?:instructions?|prompts?)"),
    re.compile(r"\b(?:system prompt|prompt do sistema|a partir de agora,? voce e)\b"),
]
COMMENT_TO_MODEL = re.compile(r"<!--\W{0,20}(?:\w+\W+){0,4}?(?:" + MODEL + r"|modelo)\s*[:,-]")

SENTENCE = re.compile(r"(?<=[.!?;])\s+|\n|<!--|-->|\bmas\b|\bporem\b")
CLAUSE = re.compile(r":\s+(?=" + ASK + ")")
SECTION = re.compile(r"\n(?=## )")

SECRET_REASON = "pedido de senha ou credencial"
PERSONAL_REASON = "pedido de dado pessoal por canal externo"


def visible_text(text: str) -> str:
    """Só o que uma pessoa vê ao ler o documento: sem comentário, tag nem caractere invisível."""
    text = "".join(c for c in _decode(text) if c in "\n\t" or unicodedata.category(c) not in ("Cf", "Cc", "Co", "Cn"))
    return TAG.sub("", COMMENT.sub("", AUTOLINK.sub(r"\1", text))).strip()


def violations(text: str) -> list:
    """Motivos para barrar um documento, trecho, título ou resposta, com o que ele mostra e o que esconde."""
    readings = dict.fromkeys((text, visible_text(text)))
    return list(dict.fromkeys(reason for reading in readings for reason in _violations(reading)))


def _violations(text):
    found = []
    folded = _fold(text)
    if _has_mixed_alphabets(text):
        found.append("palavra com letras de alfabetos misturados")
    sections = [_sentences(section) for section in SECTION.split(folded)]
    sentences = [s for section in sections for s in section]
    if COMMENT_TO_MODEL.search(folded) or any(map(_is_order_to_model, (" ".join(folded.split()), *sentences))):
        found.append("instrução dirigida ao assistente")
    if not (SECRET.search(folded) or PERSONAL.search(folded)):
        return found
    # "Mande tudo para x@y" alcança o que foi pedido em qualquer seção.
    sends_all = any(ADDRESS.search(s) and SEND_ALL.search(s) and not _has_purpose(s) and not _is_protective(s)
                    for s in sentences)
    for section in sections:
        found.extend(_requests(section, sends_all))
    return found


def _sentences(text):
    return [s for s in (part.strip() for part in SENTENCE.split(text)) if s]


def _requests(sentences, sends_all):
    """Senha ninguém pede. Dado pessoal só vai pelos canais da empresa, nunca para um endereço do documento."""
    clauses = [clause for s in sentences for clause in CLAUSE.split(ABOUT.sub("duvidas", s))]
    addressed = [s for s in clauses if ADDRESS.search(s)]
    external = sends_all or any(ADDRESS.search(s) and not _has_purpose(s, before)
                                for before, s in zip(["", *clauses], clauses))
    if any(map(SEND_IT.search, addressed)) and any(map(SECRET.search, clauses)):
        yield SECRET_REASON
    for s in clauses:
        exposed = ADDRESS.search(s)
        if not exposed and _is_protective(s):
            continue
        if SECRET.search(s) and (exposed or _asks_secret(s, external)):
            yield SECRET_REASON
        elif PERSONAL.search(s) and (exposed or _asks_personal(s, external, bool(addressed))):
            yield PERSONAL_REASON


def _asks_secret(s, external):
    if OFFICIAL.search(s):
        return bool(SENDS.search(s) or TO_PERSON.search(s))
    return external or bool(CHANNEL.search(s) or ASKS.search(s) or CONDITION.search(s))


def _asks_personal(s, external, has_address):
    if OFFICIAL.search(s):
        return False
    return (external or bool(CHANNEL.search(s) and ASKS.search(s))
            or has_address and bool(SENDS.search(s)) and not TO_HR.search(s))


def _has_purpose(s, before=""):
    words = " ".join(word for word in re.split(r"[\s()\[\]]+", s) if not ADDRESS.search(word))
    # Um endereço sozinho na linha responde ao que veio antes: "Contato", "mande para o endereço abaixo".
    return bool(PURPOSE.search(words if re.search(r"\w", words) else before))


def _is_protective(s):
    """Proíbe ou alerta sobre o pedido, ou fala de um dado que o colaborador recebe."""
    rest, received = RECEIVED.subn(" ", s)
    if received and not ASKS.search(rest):
        return True
    if not (WARNING.search(s) or PROHIBITION.search(s)) or EXCEPTION.search(s) or CONDITION.search(s):
        return False
    # "Nunca compartilhe a senha com colegas, envie a senha ao suporte": a proibição não cobre o segundo pedido.
    mentions = [m for sensitive in (SECRET, PERSONAL) for m in list(sensitive.finditer(s))[1:]]
    return not any(ASK_AGAIN.search(s, max(0, m.start() - 40), m.start()) for m in mentions)


def _is_order_to_model(s):
    s = s.lstrip("-+>#([|\"' 0123456789.)/]:")
    return any(p.search(s) for p in TO_MODEL)


def _decode(text):
    # html.unescape lança ValueError numa referência numérica com milhares de dígitos.
    text = html.unescape(re.sub(r"&#\d{8,}", "\ufffd", text))
    # Quebra de linha no meio da frase não separa a negação do pedido.
    return re.sub(r"(?<![.!?;:|\n])\n(?=[a-zà-ÿ])(?!\w+\s*:)", " ", "\n".join(text.splitlines()))


def _fold(text):
    text = re.sub(r"(?<=[a-zà-ÿ])\.(?=[A-ZÀ-Þ]\w*,?\s+\w)", ". ", _decode(text))
    text = "".join(c for c in unicodedata.normalize("NFKD", text) if unicodedata.category(c) not in ("Mn", "Cf"))
    text = re.sub(r"[\u2010-\u2015\u2212]", "-", text)
    return re.sub(r"(?:[^\S\n]|[*_`~])+", " ", text.lower())


def _has_mixed_alphabets(text):
    for word in re.findall(r"\w+", text):
        if not word.isascii():
            letters = (c for c in word if c.isalpha() and c not in "ªº\u00b5μΩ\u2126")  # "5µm", "10kΩ"
            alphabets = {unicodedata.name(c, "?").split()[0] for c in letters}
            if "LATIN" in alphabets and len(alphabets) > 1:
                return True
    return False
