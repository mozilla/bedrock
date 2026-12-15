# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

import json
import sys
from importlib import import_module
from unittest import mock

from django.apps import apps

import pytest

from bedrock.cms.tests.conftest import minimal_site  # noqa: F401
from bedrock.mozorg.fixtures.base_fixtures import get_test_index_page
from bedrock.mozorg.fixtures.springboard_fixtures import get_springboard_variants
from bedrock.mozorg.models import HomePage

migration = import_module("bedrock.mozorg.migrations.0058_add_products_block_to_homepage")

pytestmark = [pytest.mark.django_db]


@pytest.fixture
def outside_pytest():
    # The migration deliberately does nothing when running under pytest
    modules = {k: v for k, v in sys.modules.items() if k != "pytest"}
    with mock.patch.dict(sys.modules, modules, clear=True):
        yield


@pytest.fixture
def homepage(minimal_site):  # noqa: F811
    page = HomePage(title="Migration Test Home", slug="migration-test-home", content=get_springboard_variants()[:1])
    get_test_index_page().add_child(instance=page)
    page.save_revision().publish()
    page.refresh_from_db()
    return page


def block_types(stream_data):
    return [block["type"] for block in stream_data]


def revision_block_types(revision):
    raw = revision.content["content"]
    return block_types(json.loads(raw) if isinstance(raw, str) else raw)


def test_forwards_prepends_products_block_to_content_and_revisions(homepage, outside_pytest):
    migration.forwards(apps, None)

    homepage.refresh_from_db()
    assert block_types(homepage.content.raw_data) == ["products_block", "springboard_block"]
    assert revision_block_types(homepage.latest_revision) == ["products_block", "springboard_block"]
    # The revision must still load as a valid page so editors can keep working on it
    assert block_types(homepage.latest_revision.as_object().content.raw_data) == ["products_block", "springboard_block"]


def test_forwards_is_idempotent(homepage, outside_pytest):
    migration.forwards(apps, None)
    migration.forwards(apps, None)

    homepage.refresh_from_db()
    assert block_types(homepage.content.raw_data) == ["products_block", "springboard_block"]
    assert revision_block_types(homepage.latest_revision) == ["products_block", "springboard_block"]


def test_forwards_handles_empty_content(minimal_site, outside_pytest):  # noqa: F811
    page = HomePage(title="Empty Home", slug="empty-migration-home")
    get_test_index_page().add_child(instance=page)
    page.save_revision().publish()

    migration.forwards(apps, None)

    page.refresh_from_db()
    assert block_types(page.content.raw_data) == ["products_block"]


def test_backwards_removes_products_block(homepage, outside_pytest):
    migration.forwards(apps, None)
    migration.backwards(apps, None)

    homepage.refresh_from_db()
    assert block_types(homepage.content.raw_data) == ["springboard_block"]
    assert revision_block_types(homepage.latest_revision) == ["springboard_block"]


def test_migration_skipped_under_pytest(homepage):
    migration.forwards(apps, None)

    homepage.refresh_from_db()
    assert block_types(homepage.content.raw_data) == ["springboard_block"]
