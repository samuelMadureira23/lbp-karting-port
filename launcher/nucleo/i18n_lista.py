"""T-1001: joining a list with the language's 'and'.

Part of the launcher core that runs INSIDE the port's i18n module (nucleo.carregar_em(globals(), ...)): names it
does not define here come from i18n.py, and test patches on i18n.X keep working. Do not import this file."""

def join_and(items):
    """T-954: 'a e b' / 'a and b' / 'a y b' / 'a и b'."""
    return {"pt": " e ", "es": " y ", "ru": " и ", "fr": " et "}.get(_lang, " and ").join(items)
