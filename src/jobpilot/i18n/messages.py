"""UI message catalog and translation lookup (Requirement 10.3).

A minimal, dependency-free i18n layer. ``translate(key, locale)`` returns the
localized string, falling back to English and then to the key itself so the UI
never shows a blank. Production would back this with gettext/ICU; the lookup
contract stays the same.
"""

from __future__ import annotations

_CATALOG: dict[str, dict[str, str]] = {
    "en": {
        "search.title": "Find your next role",
        "search.no_results": "No jobs matched your search.",
        "job.apply": "Apply",
        "job.save": "Save",
        "match.score": "{score}% match",
        "apply.confirm": "Confirm application",
        "apply.submitted": "Application submitted.",
        "alerts.new_jobs": "{count} new jobs match your search",
    },
    "es": {
        "search.title": "Encuentra tu próximo empleo",
        "search.no_results": "Ningún empleo coincide con tu búsqueda.",
        "job.apply": "Postular",
        "job.save": "Guardar",
        "match.score": "{score}% de coincidencia",
        "apply.confirm": "Confirmar postulación",
        "apply.submitted": "Postulación enviada.",
        "alerts.new_jobs": "{count} nuevos empleos coinciden con tu búsqueda",
    },
    "de": {
        "search.title": "Finde deine nächste Stelle",
        "search.no_results": "Keine Jobs entsprachen deiner Suche.",
        "job.apply": "Bewerben",
        "job.save": "Speichern",
        "match.score": "{score}% Übereinstimmung",
        "apply.confirm": "Bewerbung bestätigen",
        "apply.submitted": "Bewerbung gesendet.",
        "alerts.new_jobs": "{count} neue Jobs passen zu deiner Suche",
    },
    "fr": {
        "search.title": "Trouvez votre prochain poste",
        "search.no_results": "Aucune offre ne correspond à votre recherche.",
        "job.apply": "Postuler",
        "job.save": "Enregistrer",
        "match.score": "{score}% de correspondance",
        "apply.confirm": "Confirmer la candidature",
        "apply.submitted": "Candidature envoyée.",
        "alerts.new_jobs": "{count} nouvelles offres correspondent à votre recherche",
    },
}

SUPPORTED_LOCALES = frozenset(_CATALOG)
_DEFAULT = "en"


def translate(key: str, locale: str = _DEFAULT, **params: object) -> str:
    """Return the localized string for ``key``, formatting any ``params``."""
    catalog = _CATALOG.get(locale, _CATALOG[_DEFAULT])
    template = catalog.get(key) or _CATALOG[_DEFAULT].get(key, key)
    try:
        return template.format(**params) if params else template
    except (KeyError, IndexError):
        return template
