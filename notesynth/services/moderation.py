"""
Automatic hiding of inappropriate questions (20 Oct) - class questions and live questions.

A question that may be inappropriate is still delivered, but shown hidden: "May contain inappropriate words"
with an eye icon. Whoever looks (the lecturer or a classmate) confirms a warning before it is shown. The asker
always sees their own question as written. On the projector a hidden question stays hidden.

Two layers:
  1. Word list (instant, no API, used for everything): profanity, slurs and sexual terms in English, Malay, and
     romanised Hokkien/Cantonese, Hindi and Bangla - the languages Malaysian students actually swear in.
     It sees through common disguises: f*ck / fu.ck / f u c k / fuuuuck / sh1t / $hit / @ss.
     It matches whole words (or a few word stems), so "class", "assignment", "Scunthorpe", "cocktail",
     "Dickens", "shiitake" and "assess" are NOT flagged.
  2. DeepSeek check (class questions only - they aren't real-time): catches insults and harassment that use no
     swear word ("you are a useless teacher"). If the call fails, the word list alone decides. Live questions
     use the word list only, because they must appear at once.
Nothing here deletes anything or punishes anyone; the lecturer still decides (Hide, Restrict).
"""
import re
import unicodedata

USE_LLM = True        # tests switch this off (or give questions.LLM a stand-in)

# whole words (after the disguises are undone)
WORDS = {
    # English
    "fuck", "fucks", "fucker", "fuckers", "fucking", "fucked", "fuk", "fck", "fcking", "fuq", "wtf", "stfu", "fml",
    "shit", "shits", "shitty", "bullshit", "horseshit",
    "bitch", "bitches", "bitchy", "cunt", "cunts", "dick", "dicks", "dickhead", "cock", "cocks", "cocksucker",
    "prick", "pussy", "pussies", "asshole", "assholes", "arsehole", "ass", "arse", "dumbass", "jackass", "asshat",
    "bastard", "bastards", "slut", "sluts", "whore", "whores", "twat", "wanker", "wank", "bollocks",
    "motherfucker", "mofo", "piss", "pissed", "porn", "porno", "nude", "nudes", "boobs", "tits", "titties", "dildo",
    "blowjob", "handjob", "horny", "milf", "idiot", "idiots", "moron", "morons", "retard", "retards", "retarded",
    "nigger", "niggers", "nigga", "niggas", "faggot", "faggots", "fag", "fags", "tranny", "paki", "kys",
    # Malay
    "babi", "bodoh", "sial", "pukimak", "puki", "kimak", "lancau", "pantat", "butoh", "celaka", "bangang",
    "bengap", "sundal", "jubur", "pepek", "keparat", "bangsat", "haramjadah", "haram jadah", "anak haram", "pundek",
    "kepala bapak",
    # Hokkien / Cantonese (romanised)
    "cibai", "chibai", "ccb", "kanina", "kaninabu", "lanjiao", "lanjiau", "pukinabu", "puki mak",
    "diu lei", "tiu", "pok gai", "hamsup",
    # Hindi / Urdu (romanised)
    "chutiya", "chutia", "madarchod", "behenchod", "bhenchod", "bhosdike", "bhosdi", "gandu", "randi", "harami",
    "bsdk", "lodu",
    # Bangla (romanised)
    "khanki", "khankir", "chudi", "chudir", "magir", "shuorer bacha", "kuttar bacha", "bokachoda",
}
# word starts: any word beginning with these is flagged (fuckface, shithead, motherfuckers ...)
STEMS = ("fuck", "shit", "bitch", "cunt", "motherf", "wank", "nigg", "fagg", "pussy", "asshol", "dickhead",
         "cocksuck", "bullshit", "chutiy", "madarch", "behench", "bhench", "bokachod", "pukima", "cibai", "lanjia")

_LEET = str.maketrans({"0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "7": "t", "8": "b", "@": "a", "$": "s",
                       "!": "i", "|": "l", "+": "t", "€": "e", "£": "l"})


def _plain(text: str) -> str:
    t = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode().lower()
    return t.translate(_LEET)


def _tokens(text: str) -> list[str]:
    t = _plain(text)
    t = re.sub(r"(?<=[a-z])[*._\-'](?=[a-z])", "", t)          # f*ck, fu.ck, sh-it
    toks = re.findall(r"[a-z*]+", t)
    out, run = [], []
    for w in toks + [""]:                                          # f u c k -> fuck
        if len(w) == 1:
            run.append(w)
            continue
        if len(run) >= 3:
            out.append("".join(run))
        run = []
        if w:
            out.append(w)
    return out


def _forms(tok: str):
    yield tok
    if re.search(r"(.)\1\1", tok):                                 # fuuuuck -> fuck (only 3+ repeats)
        yield re.sub(r"(.)\1+", r"\1", tok)
    two = re.sub(r"(.)\1+", r"\1", tok)
    if two != tok:
        yield ("exact", two)                                       # fuuck -> fuck, but only as a whole word


def _hit(tok: str) -> bool:
    for f in _forms(tok):
        exact_only = isinstance(f, tuple)
        w = f[1] if exact_only else f
        if w in WORDS:
            return True
        if not exact_only and w.startswith(STEMS):
            return True
    return False


_SINGLE = sorted(w for w in WORDS if " " not in w)


def _masked(tok: str) -> bool:
    """f**k, s**t, b*tch: stars stand for letters."""
    if "*" not in tok or len(tok.strip("*")) < 2 or tok.count("*") > len(tok) - 1:
        return False
    rx = re.compile(re.escape(tok).replace(r"\*", "[a-z]"))
    return any(rx.fullmatch(w) for w in _SINGLE)


def has_bad_words(text: str) -> bool:
    if any(_masked(t) for t in re.findall(r"[a-z*]+", _plain(text))):
        return True
    raw = [t for t in _tokens(text) if t.strip("*")]
    toks = [t.replace("*", "") for t in raw]
    if any(_hit(t) for t in toks):
        return True
    for a, b in zip(toks, toks[1:]):                               # two-word phrases ("haram jadah")
        if f"{a} {b}" in WORDS or (a + b) in WORDS:
            return True
    return False


MODERATE_PROMPT = """A student wrote this question for their lecturer (it may be in English, Malay, Chinese or
Manglish). Is it inappropriate to show in class: profanity or swearing (even disguised), slurs, sexual content,
or insults/harassment aimed at the lecturer or a classmate? Criticism, frustration or a blunt question is fine.

Question:
{text}

Reply with JSON only: {{"inappropriate": true or false}}"""


def llm_says_inappropriate(text: str) -> bool:
    if not USE_LLM:
        return False
    try:
        from .questions import _llm
        d = _llm().json_obj(MODERATE_PROMPT.format(text=text.strip()[:1500]), max_tokens=50, effort="none")
        return bool(isinstance(d, dict) and d.get("inappropriate") is True)
    except Exception:                         # no API, no network: the word list alone decides
        return False


def flag_class_question(text: str) -> bool:
    return has_bad_words(text) or llm_says_inappropriate(text)


def flag_live_question(text: str) -> bool:
    return has_bad_words(text)
