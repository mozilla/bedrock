# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

import sys

from django.db import migrations

from bedrock.base.config_manager import config


def do_nothing(apps, schema_editor):
    # The alias root pages are created by 0006, once the search index is ready: copying a page
    # indexes it, and on a fresh database this migration runs before wagtailsearch.0010.
    pass


def remove_alias_locales(apps, schema_editor):
    if "pytest" in sys.modules or config("SQLITE_EXPORT_MODE", parser=bool, default="false"):
        return

    from wagtail.models import Locale, Page

    alias_locales = ["es-AR", "es-CL", "es-MX", "pt-PT", "en-GB", "en-CA"]

    en_us_locale_root = Page.objects.filter(
        depth=2,
        locale__language_code="en-US",
    ).first()
    if not en_us_locale_root:
        return

    for code in alias_locales:
        locale = Locale.objects.filter(language_code=code).first()
        if not locale:
            continue

        # Delete the locale root page only if it has no child pages
        # (i.e. the alias locale was never promoted to a full locale with its own content).
        alias_root = en_us_locale_root.get_translation_or_none(locale)
        if alias_root is not None and not alias_root.get_children().exists():
            alias_root.delete()

        # Delete the Locale record if no pages remain under it.
        if not Page.objects.filter(locale=locale).exists():
            locale.delete()


class Migration(migrations.Migration):
    dependencies = [
        ("cms", "0004_bedrocklocale"),
        ("wagtailsearch", "0009_remove_ngram_autocomplete"),
    ]

    operations = [
        migrations.RunPython(do_nothing, remove_alias_locales),
    ]
