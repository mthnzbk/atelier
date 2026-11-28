"""Qt QTranslator + QLocale internationalization for Atelier (11 languages)."""
from PySide6.QtCore import QCoreApplication, QLibraryInfo, QLocale, QTranslator
from atelier.runtime.paths import translations_path


SUPPORTED_LANGUAGES = (
    ('auto', 'Sistem dili (Otomatik)'),
    ('tr', 'Türkçe'),
    ('en', 'English'),
    ('de', 'Deutsch'),
    ('fr', 'Français'),
    ('it', 'Italiano'),
    ('es', 'Español'),
    ('pt', 'Português'),
    ('ru', 'Русский'),
    ('zh', '中文 (简体)'),
    ('ja', '日本語'),
    ('ko', '한국어'),
)

LANGUAGE_CODES = ('tr', 'en', 'de', 'fr', 'it', 'es', 'pt', 'ru', 'zh', 'ja', 'ko')

QT_LOCALE_NAMES = {
    'tr': 'tr',
    'en': 'en',
    'de': 'de',
    'fr': 'fr',
    'it': 'it',
    'es': 'es',
    'pt': 'pt_BR',
    'ru': 'ru',
    'zh': 'zh_CN',
    'ja': 'ja',
    'ko': 'ko',
}


def resolve_language(preference='auto', locale_name=None):
    """Resolve user preference or OS locale (`QLocale.system()`) into a supported 2-letter code."""
    pref = (preference or 'auto').strip().lower()
    if pref in LANGUAGE_CODES:
        return pref
    raw = (locale_name if locale_name is not None else QLocale.system().name()) or ''
    code = raw.replace('-', '_').split('_')[0].lower()
    if code in LANGUAGE_CODES:
        return code
    return 'en'


def install_language(app, preference='auto', locale_name=None):
    """Install Qt base and Atelier `.qm` translators onto `app` and return active language code."""
    if app is None:
        return resolve_language(preference, locale_name)
    for existing in getattr(app, '_atelier_translators', ()):
        app.removeTranslator(existing)
    app._atelier_translators = []

    lang = resolve_language(preference, locale_name)
    app._atelier_language = lang

    qt_dir = QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
    qt_name = QT_LOCALE_NAMES.get(lang, lang)
    for candidate in (f'qtbase_{qt_name}', f'qtbase_{lang}'):
        qt_tr = QTranslator(app)
        if qt_tr.load(candidate, qt_dir):
            app.installTranslator(qt_tr)
            app._atelier_translators.append(qt_tr)
            break

    if lang != 'tr':
        qm_file = translations_path(f'atelier_{lang}.qm')
        if qm_file.is_file():
            at_tr = QTranslator(app)
            if at_tr.load(str(qm_file)):
                app.installTranslator(at_tr)
                app._atelier_translators.append(at_tr)
    return lang


def active_language(app=None):
    app = app or QCoreApplication.instance()
    return getattr(app, '_atelier_language', 'tr') if app is not None else 'tr'


def tr(text):
    """Translate a UI string using Qt's active QTranslator (`Atelier` context)."""
    return QCoreApplication.translate('Atelier', text)
