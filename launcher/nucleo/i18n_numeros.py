"""T-1001: decimal comma and the minutes unit per language.

Part of the launcher core that runs INSIDE the port's i18n module (nucleo.carregar_em(globals(), ...)): names it
does not define here come from i18n.py, and test patches on i18n.X keep working. Do not import this file."""

def decimal(text):
    """T-954: virgula decimal em pt, es e ru ('1.5' -> '1,5'); ponto em ingles."""
    return text.replace(".", ",") if _lang in ("pt", "es", "ru", "fr") else text


def unit_min():   # T-954: "~10 min"; em russo "мин"
    return "мин" if _lang == "ru" else "min"
