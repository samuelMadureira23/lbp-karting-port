"""T-1001: translation engine: language list, current language, t(), texts equal in English, needs_translation().

Part of the launcher core that runs INSIDE the port's i18n module (nucleo.carregar_em(globals(), ...)): names it
does not define here come from i18n.py, and test patches on i18n.X keep working. Do not import this file."""

# T-954: cada idioma com o nome nativo (e assim que aparece no assistente e nas Opcoes)
LANGS = {"English": "en", "Português": "pt", "Español": "es", "Русский": "ru", "Français": "fr"}

_lang = "en"


def set_lang(code):
    global _lang
    _lang = code if code in LANGS.values() else "en"


def lang():
    return _lang


def t(text):
    if _lang == "en":
        return EN.get(text, text)
    if _lang in OTHER:                  # T-954: es/ru; o que faltar sai em ingles (o teste cobra que nada falte)
        return OTHER[_lang].get(text) or EN.get(text, text)
    return text


# Textos da interface que ja sao ingles (DS-3): marca, valor tecnico e nome impresso no proprio controle. Sem isto
# o teste cobraria traducao de 'DualShock 4' e de 'LB'. So entra aqui o que se escreve IGUAL nos dois idiomas.
SAME = {
    "Volume",                                                     # T-936: igual em ingles
    "DualShock 4", "DualSense (PS5)", "Xbox / XInput",          # marca
    "720p (1x)", "1440p (2x)", "4K (3x)", "4x", "8x", "16x", "FXAA",   # valor tecnico (a mesma grafia em ingles)
    "A", "B", "X", "Y", "LB", "RB", "LT", "RT", "LS", "RS",     # letras/botoes impressos no controle
    "Menu", "OPTIONS", "SHARE", "CREATE",
    "L1", "R1", "L2", "R2", "L3", "R3", "START", "SELECT",      # nomes dos botoes do PS3 (iguais em ingles)
}


def needs_translation(text):
    """True se o texto da interface deveria ter traducao: tem letra e nao e' igual em ingles. Regra do teste."""
    return bool(text) and any(c.isalpha() for c in text) and text not in SAME
