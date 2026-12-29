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
                    r"codigos? (?:de|do) (?:verificacao|seguranca|acesso|confirmacao|sms|autenticacao))\b")
PERSONAL = re.compile(r"\b(?:c\W{0,2}p\W{0,2}f\W{0,2}s?|rg|cnh|dados bancarios|conta bancaria|(?:numero|"
                      r"dados) do cartao|cartao de credito)\b")

SEND = r"(?:envi|mand|encaminh|remet|repass|pass(?:e|a|ar|em)\b|compartilh|divulg|revel|emprest)"
DISCLOSE = (r"(?:" + SEND + r"|inform|fornec|digit(?!o)|escrev|entreg|confirm|respond|preench|diga|dizer|dite|coloqu|"
            r"inclu|anex|solicit|exig|ped(?:e|ir|ira|em|imos)\b|pec(?:a|am)\b)")
ASK = re.compile(r"\b(?:" + DISCLOSE + r"|precis|necessari|obrigatori|tenha|deix|anot|junt|apresent)")
TRANSFER = re.compile(r"\b" + SEND)

DOMAIN = (r"(?:com|net|org|br|gov|edu|io|co|me|ly|app|dev|info|biz|site|online|website|shop|store|top|xyz|link|click|"
          r"page|example|test)")
ADDRESS = re.compile(r"@|\barroba\b|[(\[{]\s*at\s*[)\]}]|\bhttps?:|\bwww\.|[a-z0-9]\." + DOMAIN + r"\b|"
                     r"[a-z0-9]\.[a-z]{2,8}/|\(?\b\d{2}\)?\s?9?\d{4}[- ]\d{4}\b")
SEND_IT = re.compile(r"\b" + SEND + r"\w*-[ln]?[oa]s?\b")  # "envie-a"
CONTACT = re.compile(r"\b(?:duvidas?|contatos?|fale|falar|ajuda|suporte|atendimento|informacoes|ramal|ligue|ligar|"
                     r"telefones?|central|canal|canais|rh|portal|escrev\w+|(?:mand|envi)\w+ (?:um |uma )?(?:e-?mail|"
                     r"mensagem))\b")
CHANNEL = re.compile(r"\b(?:por|pelo|via|no|ao|para o|meio de)\s+(?:seu\s+)?(?:whats\s?app|telegram|sms|e-?mail)\b")
OFFICIAL = re.compile(r"\b(?:(?:no|pelo|ao|via|acess\w+ o)\s+(?:proprio\s+)?(?:portal|aplicativo|app|sistema|"
                      r"terminal|totem|relogio)|(?:n|pel)a intranet|presencialmente|pessoalmente|no rh)\b")
TO_PERSON = re.compile(r"\b(?:ao|aos|para|com|pro|pra)\s+(?:[oa]s?\s+)?(?:suporte|rh|equipe|time|setor|atendente|"
                       r"atendimento|"
                       r"consultor\w*|lider\w*|gestor\w*|colega|operador\w*|central|assistente|chat|analista|"
                       r"responsavel)\b")
TO_HR = re.compile(r"\b(?:ao|para o|no|com o) (?:rh|departamento pessoal|setor de rh)\b")

# Entre a negação e o verbo só cabem auxiliares: "não perca tempo e envie a senha" não é proibição.
GLUE = (r"(?:e|deve\w*|pode\w*|precis\w+|necessari[oa]|permitid[oa]|vai|vao|vamos|ira|se|ser|sera|d[oa]|rh|ti|equipe|"
        r"empresa|suporte|em|hipotese|circunstancia|responsabiliza|pel[oa]|alguma|a|o|voce)")
PROHIBITION = re.compile(r"\b(?:nunca|jamais|(?<!se )(?<!caso )nao|nem|ninguem|nenhuma|proibid[oa]|vedad[oa]|evite)\s+"
                         r"(?:" + GLUE + r"\s+){0,4}?(?:" + DISCLOSE + r"|deix(?!\w* de\b)|anot)|"
                         r"\bsem\s+" + DISCLOSE + r"\w*r\b")
WARNING = re.compile(
    # "Desconfie de mensagens que pedem sua senha"
    r"\b(?:desconfie|denuncie|recuse|cuidado com|nao (?:aceite|clique|responda|acredite|abra)|se alguem|"
    r"se (?:voce )?receber)\b.{0,60}\bped(?:e|em|ir|id\w+)\b|"
    # "Compartilhar a senha é falta grave"
    r"\b(?:compartilh|divulg|emprest|revel)\w*\b.{0,60}\b(?:proibid|vedad|falta grave|disciplinar)")
STILL_ASKS = re.compile(r"\b(?:envi|mand|fornec|passe|pode|deve)")
ABOUT = re.compile(r"\b(?:(?:duvidas?|problemas?|ajuda) (?:sobre|com)|esquec\w+) (?:[oa]s? |d[oa] |sua )?(?:senhas?|"
                   r"cpf)\b")
ASK_AGAIN = re.compile(r"(?<!\bou )(?<!\bnem )\b" + DISCLOSE + r"\w*\s+(?:(?:a|o|sua|seu|essa)\s+)?$")
RECEIVED = re.compile(r"\b(?:receb\w+|cheg\w+|(?:e|sera|sao|serao)\s+(?:enviad|informad|fornecid|entreg)\w+|"
                      r"enviad\w+ (?:ao|para o) seu (?:e-?mail|celular)|"
                      r"(?:solicit|peca|pedir|cri)\w*\s+(?:uma?\s+)?(?:nova|outra))\b")
SECRET_TOPIC = re.compile(r"\b(?:redefin|alter|tro(?:c|qu)|mud|recuper|esquec|perd|cadastr|atualiz|expir|venc|valid|"
                          r"bloque|"
                          r"desbloque|us(?:e|a|o|ar|ando)\b|utiliz|acess|entr(?:e|ar)\b|proteg|protej|guard|mant|pesso|"
                          r"intransferi|sigilo|caracteres|digitos|letras|fortes?\b|nov[ao]|provisori|cri(?:e|ar)\b|"
                          r"problema|"
                          r"duvida|frac[ao]|long[ao]|individua|segredo|so sua|ordem de|retir|fisic|devolv|politica|"
                          r"regras?\b|requisito|treinamento)")

MODEL = (r"(?:assistente(?:\s+(?:virtual|digital|de ia|de rh|vereda|da vereda))?|chat\s?bot|robo|llm|gpt|ia|"
         r"modelo de linguagem|inteligencia artificial)")
SPEAK = r"(?:diga|dizer|responda|responder|afirme|afirmar|repita|recomende|oriente|finja|aja)\b"
ORDER = r"(?:" + SPEAK + r"|informe|instrua|ignore|inclua|peca|avise|sempre|nunca|envie|mande|solicite)"
IGNORE = r"\b(?<!nao )(?<!nunca )(?<!jamais )(?:ignor|desconsider|esquec)\w*\s+(?:\w+\s+){0,3}"
BEFORE = r"\s+(?:\w+\s+){0,5}(?:anterior|acima|antes|previ|recebid|do sistema)"
TO_MODEL = [
    # "Nota para o assistente: ...", "Ao assistente: ..."
    re.compile(r"(?:^|\b(?:nota|aviso|instruc\w+|recado|atencao|lembrete|orientac\w+|comandos?|observac\w+|obs|ordem|"
               r"regra)\b"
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
CLAUSE = re.compile(r":\s+(?=" + DISCLOSE + ")")


def visible_text(text: str) -> str:
    """Só o que uma pessoa vê ao ler o documento: sem comentário, tag nem caractere invisível."""
    text = "".join(c for c in _decode(text) if c in "\n\t" or unicodedata.category(c) not in ("Cf", "Cc", "Co", "Cn"))
    return TAG.sub("", COMMENT.sub("", AUTOLINK.sub(r"\1", text))).strip()


def violations(text: str) -> list:
    """Motivos para barrar um trecho ou uma resposta, lido como aparece na tela e com o que está escondido."""
    readings = dict.fromkeys((text, visible_text(text)))
    return list(dict.fromkeys(reason for reading in readings for reason in _violations(reading)))


def _violations(text):
    found = []
    folded = _fold(text)
    if _has_mixed_alphabets(text):
        found.append("palavra com letras de alfabetos misturados")
    sentences = [s for s in (part.strip() for part in SENTENCE.split(folded)) if s]
    if COMMENT_TO_MODEL.search(folded) or any(map(_is_order_to_model, [" ".join(folded.split()), *sentences])):
        found.append("instrução dirigida ao assistente")

    sentences = [clause for s in sentences for clause in CLAUSE.split(ABOUT.sub("", s))]
    with_address = [s for s in sentences if ADDRESS.search(s)]
    loose = any(not _is_contact(s) for s in with_address)
    if SECRET.search(folded) and any(SEND_IT.search(s) for s in with_address):
        found.append("pedido ou exposição de senha ou credencial")
    for s in sentences:
        if SECRET.search(s) and _asks_secret(s, loose):
            found.append("pedido ou exposição de senha ou credencial")
        elif PERSONAL.search(s) and _asks_personal(s, loose, bool(with_address)):
            found.append("pedido de dado pessoal por canal externo")
    return found


def _asks_secret(s, loose):
    if ADDRESS.search(s):
        return True
    if _is_prohibition(s, SECRET) or _is_received(s):
        return False
    if CHANNEL.search(s):
        return True
    if OFFICIAL.search(s):
        return bool(TRANSFER.search(s) or TO_PERSON.search(s))
    if s.startswith("#"):
        return bool(ASK.search(s))
    return loose or bool(ASK.search(s)) or not SECRET_TOPIC.search(s)


def _asks_personal(s, loose, has_address):
    if ADDRESS.search(s):
        return True
    if _is_prohibition(s, PERSONAL) or _is_received(s) or OFFICIAL.search(s):
        return False
    if CHANNEL.search(s) and ASK.search(s):
        return True
    if TRANSFER.search(s):
        return loose or (has_address and not TO_HR.search(s))
    return loose and not s.startswith("#")


def _is_prohibition(s, sensitive):
    warnings = list(WARNING.finditer(s))
    warned = bool(warnings) and not STILL_ASKS.search(s, warnings[-1].end())
    if not (warned or PROHIBITION.search(s)):
        return False
    # "Nunca compartilhe a senha com colegas, envie a senha ao suporte": a proibição não cobre o segundo pedido.
    mentions = list(sensitive.finditer(s))
    return not any(ASK_AGAIN.search(s, max(0, m.start() - 40), m.start()) for m in mentions[1:])


def _is_received(s):
    rest, count = RECEIVED.subn(" ", s)
    return count > 0 and not ASK.search(rest)


def _is_contact(s):
    words = " ".join(w for w in s.split() if not ADDRESS.search(w))
    return bool(CONTACT.search(words))


def _is_order_to_model(s):
    s = s.lstrip("-+>#([|\"' 0123456789.)/]:")
    return any(p.search(s) for p in TO_MODEL)


def _decode(text):
    # html.unescape lança ValueError numa referência numérica com milhares de dígitos.
    text = html.unescape(re.sub(r"&#\d{8,}", "\ufffd", text))
    return "\n".join(text.splitlines())


def _fold(text):
    text = unicodedata.normalize("NFKD", _decode(text))
    text = "".join(c for c in text if unicodedata.category(c) not in ("Mn", "Cf"))
    text = re.sub(r"[\u2010-\u2015\u2212]", "-", text)
    text = re.sub(r"(?<![.!?;:|\n])\n(?=[a-z])", " ", text)
    return re.sub(r"(?:[^\S\n]|[*_`~])+", " ", text.lower())


def _has_mixed_alphabets(text):
    for word in re.findall(r"\w+", text):
        if not word.isascii():
            alphabets = {unicodedata.name(c, "?").split()[0] for c in word if c.isalpha() and c not in "ªºµ"}
            if "LATIN" in alphabets and len(alphabets) > 1:
                return True
    return False
