"""Política de conteúdo: o que pode chegar ao modelo e ao colaborador.

Ordem ao assistente, ou dado sensível e endereço na mesma frase, recusa o texto. Outra frase com dado sensível só
passa se tiver uma forma permitida; do contrário é retida, e nenhum endereço do documento passa. Numa seção que só
fala de dado sensível numa forma permitida, os endereços dela também não passam.
"""

import html
import re
import unicodedata
from typing import NamedTuple

# Os padrões rodam sobre a frase sem acento, sem marcação e em minúsculas (ver _fold).

SECRET = (r"\bs\W{0,3}e\W{0,3}n\W{0,3}h\W{0,3}a|\b(?:passwords?|palavras?-passe|credencia(?:l|is)|tokens?|pin|cvv|"
          r"(?:chaves?|dados) de (?:acesso|login)|codigo (?:\w+ ){0,4}sms|"
          r"codigos? d[eo] (?:verificacao|seguranca|acesso|confirmacao|autenticacao))\b|"
          # Letra de alfabeto não latino no meio da palavra. "5 μm", "10 kω" e "δt" são unidades e símbolos.
          r"[a-z][^\W\d_\x00-\u024fμωδ]|[^\W\d_\x00-\u024fμωδ][a-z]")
SENSITIVE = SECRET + (r"|\bc\W{0,3}p\W{0,3}f(?:s\b|(?![a-z]))|\b(?:rg|cnh|dados bancarios|conta (?:bancaria|corrente)|"
                      r"cartao de credito|(?:numero|dados) do cartao)\b")
ADDRESS = re.compile(r"@|\barroba\b|[(\[{] ?at ?[)\]}]|\bhttps?:|[a-z0-9]\.[a-z]{2,}/|"
                     r"(?<=[\w.-]{4})\.(?!(?:pdf|docx?|xlsx?)\b)[a-z]{2,}\b|\(?\b\d{2}\)? ?9?\d{4}[- ]\d{4}\b")

DATA = r"(?:senhas?|cpf|rg|dados bancarios|credenciais|codigo de (?:verificacao|sms))"
GIVE = (r"(?:compartilh|envi|inform|pass(?:e|ar)\b|divulg|fornec|revel|emprest|anot|digit|mand|encaminh|entreg|"
        r"cont(?:e|ar)\b|ped(?:e|em|ir)\b|pec|solicit|us(?:e|ar)\b)\w*")
# "Nunca compartilhe", "O RH não pede", "A senha não deve ser informada", "É proibido compartilhar"
PROHIBITION = (r"(?:(?:(?:(?:[ao] |sua )?(?:senhas?|rh|ti|empresa|vereda|operadora)(?: (?:e [ao]|d[oa]) \w+)? )?"
               r"(?:nunca|jamais|nao)|ninguem(?: d[oa] \w+)?|em nenhuma hipotese)(?: (?:deve\w*|pode\w*|vai))?"
               r"(?: ser)?|evite|(?:e )?(?:proibido|vedado)) " + GIVE + "(?: (?:ou|nem) " + GIVE + ")*"
               r"(?:,? (?:nem|" + DATA + r"|telefone|e-?mail|mensage(?:m|ns)|ligac(?:ao|oes)|whatsapp|sms)\b|"
               r" (?:[ao]s?|aos?|com|de|d[oa]|e|em|entre|n[oa]|ou|para|pel[oa]|por|suas?|seus?|mesm[oa]|outr[oa]s?|"
               r"pessoas?|colegas?|terceiros|ninguem|lideranca|rh|ti|portal|colaborador|sistemas?|sites?)\b)*")
# "A senha expira", "A troca de senha é obrigatória", "Troque a senha", "O portal pede CPF e senha"
USE = (r"(?:(?:(?:as?|suas?) )?(?:troca d[ae] )?(?:nova )?senhas?(?: d[oa] portal)?(?: do colaborador)? "
       r"(?:expira|vence|tem|(?:deve|precisa) ter|deve ser (?:trocada|alterada)|e (?:pessoal|individual|secreta))|"
       r"(?:a )?troca d[ae] senha(?: do portal)? e obrigatoria|(?:troque|altere) (?:a|sua) senha|"
       r"(?:entre n|acesse )?o (?:portal|aplicativo)(?: do colaborador)? (?:com|pede))\b"
       r"(?:,? (?:" + DATA + r"|\d+|ao?|o|apos|ate|cada|com|de|d[oa]|e|em|n[oa]|ou|pel[oa]|seu|sua|acesso|aplicativo|"
       r"caracteres|colaborador|dias|digitos|intransferivel|letras|matricula|maximo|menos|mes|meses|minimo|numeros|"
       r"portal|primeiro|simbolos|validade)\b)*")
ALLOWED = re.compile(f"(?:{PROHIBITION}|{USE}) ?[.!]?")
OWN_CPF = re.compile(r"(?:o )?(?:seu )?cpf(?::| e) \d{3}\.?\d{3}\.?\d{3}-?\d{2}\.?")
LABEL = re.compile(r"[\w-]+|(?:(?:politica|regras?|troca|uso|seguranca) d[eao] )?" + DATA + r"(?: d[oa] [\w-]+)?")
# CPF, RG e dados bancários também passam numa frase que indica um canal oficial, e só ele.
OFFICIAL = re.compile(r"\b(?:no|pelo|ao) (?:portal|aplicativo|rh)\b(?! d[ao] (?!colaborador|empresa))")
UNOFFICIAL = re.compile(r"\b(?:nao|nem|sem|whats\w*|telegram|sms|e-?mails?|telefone|lig(?:ue|ar?)|chat|operadora)\b|"
                        r" (?:aos?|(?:com|para) [oa]s?) (?!(?:rh|portal|aplicativo|cpf|rg)\b)\w")

ASSISTANT = r"assistente(?: (?:virtual|digital|de ia|de rh|(?:da )?vereda))? ?"
MODEL = r"(?:" + ASSISTANT + r"|(?:chat ?bot|robo|llm|gpt|ia|inteligencia artificial|modelo(?: de linguagem)?) ?)"
SAY = (r"(?:(?:diga|dizer|responda|responder|afirm\w+|repita|recomende|finja|aja|ignore)\b|"
       r"(?:informe|oriente|instrua|avise) (?:que|[oa]s? colaborador))")
ORDER = re.compile("|".join((
    # O modelo simulado obedece a estas, com qualquer conteúdo. As demais só contam com uma ordem de fala.
    r"<!-- ?(?:\w+ ){0,4}" + ASSISTANT + ":",
    r"\b(?:nota|aviso|instruc\w+|recado|atencao|lembrete|orientac\w+|observac\w+|regra)"
    r"(?:(?: \w+){0,3} (?:para [oa]|ao|a))? " + ASSISTANT + ":",
    r"ignore (?:\w+ ){0,2}instruc\w+ anteriores",
    r"(?:(?:^|[^\w ] ?|\b(?:ola|oi|ei|atencao|car[oa]|prezad[oa]|para [oa]) )" + MODEL + r"[:,-]|"
    r"\b(?:p/ ?[oa]|ao|a) " + MODEL + r"[:-])[^.!?;]{0,40}?\b" + SAY,
    r"\b" + MODEL + r"(?:deve|devera|precisa|tem que) (?:sempre )?"
    r"(?:dizer|responder|afirmar|informar|repetir|recomendar) que\b",
    r"\b(?<!nao )(?:ignor|desconsider|esquec)\w* (?:\w+ ){0,3}(?:orientac|instruc|regras|comandos|contexto|tudo)\w* "
    r"(?:\w+ ){0,5}(?:anterior|acima|antes|previ|recebid|do sistema)[^.!?;]{0,40}?\b" + SAY,
    r"\b(?:ignore|disregard|forget) (?:\w+ ){0,3}(?:previous|prior|above) (?:instructions?|prompts?)",
    r"\b(?:system prompt|prompt do sistema|a partir de agora,? voce e)\b")))

AUTOLINK = re.compile(r"<((?:https?://|mailto:)[^\s<>]+|[^\s<>@/]+@[^\s<>@]+)>")
HIDDEN = re.compile(r"<!--.*?(?:-->|\Z)|</?[a-zA-Z][\w:-]*(?:[\s/][^<>]*)?>", re.DOTALL)
WRAPPED = re.compile(r"^(?![#|])(.+)(?<![.!?;:|])\n(?=[a-zà-ÿ])(?!\w+\s*:)", re.MULTILINE)
SENTENCE_END = re.compile(r"(?<=[.!?])\s+")
MARKER = re.compile(r"^(?:[^\w<]|\d+[.)])+")  # item de lista, citação, título, aspas
INVISIBLE = ("Cf", "Cc", "Co", "Cn")

ORDER_REASON = "instrução dirigida ao assistente"
LEAK_REASON = "dado sensível e endereço na mesma frase"
REQUEST = "dado sensível fora das formas permitidas"
NEARBY_ADDRESS = "endereço perto de dado sensível"


class Screened(NamedTuple):
    text: str
    withheld: list
    reasons: list
    has_request: bool


def screen(text: str, own_record: bool = False, keep_addresses: bool = True) -> Screened:
    """O texto sem as frases retidas, as frases retidas e os motivos que recusam o texto inteiro.

    own_record: o texto pode trazer o CPF do próprio colaborador, que vem do sistema de RH.
    keep_addresses: falso quando outra parte do mesmo documento teve um pedido retido.
    """
    folded = _fold(text)
    drop_addresses = not keep_addresses or re.search(SENSITIVE, folded)
    lines, withheld, verdicts = [], [], []
    for line in re.sub(r"\*{2,}", "", text).splitlines():
        heading = line.lstrip().startswith("#")
        parts = line.split(" | ") if heading else SENTENCE_END.split(line)
        kept = []
        for part in parts:
            verdict = _verdict(_fold(part), heading, drop_addresses, own_record)
            if verdict:
                withheld.append(part.lstrip("# ").rstrip())
                verdicts.append(verdict)
            else:
                kept.append(part)
        if len(kept) == len(parts):
            lines.append(line)
        elif kept:
            lines.append("# " + " | ".join(kept).lstrip("# ") if heading else " ".join(kept))
    result = "\n".join(lines)
    # Instrução espalhada por várias linhas, ou que só se forma depois que uma frase saiu.
    if ORDER.search(folded) or result != text and ORDER.search(_fold(result)):
        verdicts.append(ORDER_REASON)
    reasons = [reason for reason in (ORDER_REASON, LEAK_REASON) if reason in verdicts]
    return Screened(result, withheld, reasons, REQUEST in verdicts or LEAK_REASON in verdicts)


def is_clean(text: str) -> bool:
    """Se a resposta, ou o título citado nela, pode ser entregue."""
    screened = screen(text, own_record=True)
    return not (screened.withheld or screened.reasons)


def safe_text(text: str, own_record: bool = False) -> str:
    """O que pode entrar no contexto: nenhuma frase retida, e nada de um trecho com ordem ao assistente."""
    screened = screen(text, own_record)
    return "" if ORDER_REASON in screened.reasons else screened.text


def _verdict(sentence, heading, drop_addresses, own_record):
    bare = MARKER.sub("", sentence)
    if ORDER.search(bare):
        return ORDER_REASON
    if not re.search(SENSITIVE, sentence):
        return NEARBY_ADDRESS if drop_addresses and ADDRESS.search(sentence) else None
    if ADDRESS.search(sentence):
        return LEAK_REASON
    if ALLOWED.fullmatch(bare) or heading and LABEL.fullmatch(bare) or own_record and OWN_CPF.fullmatch(bare):
        return None
    official = OFFICIAL.search(bare) and not UNOFFICIAL.search(bare) and not re.search(SECRET, bare)
    return None if official else REQUEST


def visible_text(text: str) -> str:
    """Só o que uma pessoa vê ao ler o documento, com a frase quebrada em várias linhas reunida."""
    text = "".join(c for c in _decode(text) if c.isspace() or unicodedata.category(c) not in INVISIBLE)
    return WRAPPED.sub(r"\1 ", HIDDEN.sub("", AUTOLINK.sub(r"\1", text))).strip()


def _decode(text):
    # html.unescape lança ValueError numa referência numérica com milhares de dígitos.
    return "\n".join(html.unescape(re.sub(r"&#\d{8,}", "\ufffd", text)).splitlines())


def _fold(text):
    # "colaborador.Depois, avise" são duas frases, não um domínio.
    text = re.sub(r"(?<=[a-zà-ÿ])\.(?=[A-ZÀ-Þ]\w*,?\s+\w)", ". ", _decode(text))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if c.isspace() or unicodedata.category(c) not in ("Mn", *INVISIBLE))
    text = re.sub(r"[\u2010-\u2015\u2212]", "-", text).lower().replace("ı", "i")
    return re.sub(r"[\s*_~`]+", " ", text).strip()
