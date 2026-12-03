# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

import sys
from importlib import import_module
from unittest import mock

from django.db import connection
from django.db.migrations.loader import MigrationLoader

import pytest
from wagtail.models import Locale, Page

create_migration = import_module("bedrock.cms.migrations.0005_create_alias_locale_records")
roots_migration = import_module("bedrock.cms.migrations.0006_create_missing_alias_locale_roots")

ALIAS_LOCALES = ["es-AR", "es-CL", "es-MX", "pt-PT", "en-GB", "en-CA"]


@pytest.fixture
def outside_pytest():
    # The migration deliberately does nothing when running under pytest
    modules = {k: v for k, v in sys.modules.items() if k != "pytest"}
    with mock.patch.dict(sys.modules, modules, clear=True):
        yield


def alias_roots():
    return Page.objects.filter(depth=2, locale__language_code__in=ALIAS_LOCALES)


@pytest.mark.django_db
def test_0005_no_longer_copies_pages(outside_pytest):
    create_migration.do_nothing(None, None)

    assert not alias_roots().exists()


@pytest.mark.django_db
def test_0006_creates_missing_alias_roots_on_a_fresh_database(outside_pytest):
    assert not alias_roots().exists()

    roots_migration.create_alias_locales(None, None)

    assert sorted(alias_roots().values_list("locale__language_code", flat=True)) == sorted(ALIAS_LOCALES)
    assert not alias_roots().filter(live=True).exists()

    en_us_root = Page.objects.get(depth=2, locale__language_code="en-US")
    for code in ALIAS_LOCALES:
        assert en_us_root.get_translation_or_none(Locale.objects.get(language_code=code)) is not None


@pytest.mark.django_db
def test_0006_is_a_no_op_when_the_alias_roots_already_exist(outside_pytest):
    # A database that already applied the original 0005 has the roots
    roots_migration.create_alias_locales(None, None)
    before = set(alias_roots().values_list("pk", flat=True))

    roots_migration.create_alias_locales(None, None)

    assert set(alias_roots().values_list("pk", flat=True)) == before


@pytest.mark.django_db
def test_0006_creates_only_the_missing_alias_roots(outside_pytest):
    roots_migration.create_alias_locales(None, None)
    kept = alias_roots().exclude(locale__language_code="en-CA")
    kept_pks = set(kept.values_list("pk", flat=True))
    alias_roots().get(locale__language_code="en-CA").delete()

    roots_migration.create_alias_locales(None, None)

    assert sorted(alias_roots().values_list("locale__language_code", flat=True)) == sorted(ALIAS_LOCALES)
    assert kept_pks <= set(alias_roots().values_list("pk", flat=True))


@pytest.mark.django_db
def test_0006_runs_after_the_search_index_migration():
    graph = MigrationLoader(connection).graph

    plan = graph.forwards_plan(("cms", "0006_create_missing_alias_locale_roots"))

    assert plan.index(("wagtailsearch", "0010_add_text_fields")) < plan.index(("cms", "0006_create_missing_alias_locale_roots"))
