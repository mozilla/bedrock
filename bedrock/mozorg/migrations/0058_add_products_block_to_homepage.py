# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

import json
import sys
import uuid

from django.db import migrations

from bedrock.base.config_manager import config

PRODUCTS_BLOCK_TYPE = "products_block"


def _should_skip():
    return "pytest" in sys.modules or config("SQLITE_EXPORT_MODE", parser=bool, default="false")


def _with_products_block(stream_data):
    """Return stream_data with a products block prepended, or None if it already has one."""
    stream_data = list(stream_data or [])
    if any(block.get("type") == PRODUCTS_BLOCK_TYPE for block in stream_data):
        return None
    return [{"type": PRODUCTS_BLOCK_TYPE, "value": None, "id": str(uuid.uuid4())}, *stream_data]


def _without_products_block(stream_data):
    """Return stream_data with all products blocks removed, or None if it had none."""
    stream_data = list(stream_data or [])
    filtered = [block for block in stream_data if block.get("type") != PRODUCTS_BLOCK_TYPE]
    if len(filtered) == len(stream_data):
        return None
    return filtered


def _update_revision(revision, transform):
    """Apply transform to the serialized `content` StreamField stored in a revision."""
    raw = revision.content.get("content")
    is_string = isinstance(raw, str)
    stream_data = json.loads(raw) if is_string and raw else raw
    updated = transform(stream_data)
    if updated is None:
        return
    revision.content["content"] = json.dumps(updated) if is_string else updated
    revision.save(update_fields=["content"])


def _transform_homepages(apps, transform):
    HomePage = apps.get_model("mozorg", "HomePage")
    Revision = apps.get_model("wagtailcore", "Revision")

    for page in HomePage.objects.all():
        updated = transform(page.content.raw_data if page.content else [])
        if updated is not None:
            HomePage.objects.filter(pk=page.pk).update(content=updated)

        # Update the latest (draft) and live revisions too, so the next edit/publish
        # in the admin doesn't silently drop (or restore) the products block.
        revision_ids = {page.latest_revision_id, page.live_revision_id} - {None}
        for revision in Revision.objects.filter(pk__in=revision_ids):
            _update_revision(revision, transform)


def add_products_block_to_homepages(apps):
    """
    The products section used to be hard-coded in the homepage template, rendered
    before the CMS content blocks. It is now a `products_block` in HomePage.content,
    so prepend one to every existing HomePage to keep the rendered page unchanged.

    Affects: HomePage.content (all locales) and each page's latest and live revisions.
    """
    _transform_homepages(apps, _with_products_block)


def remove_products_block_from_homepages(apps):
    _transform_homepages(apps, _without_products_block)


def forwards(apps, schema_editor):
    if _should_skip():
        return
    add_products_block_to_homepages(apps)


def backwards(apps, schema_editor):
    if _should_skip():
        return
    remove_products_block_from_homepages(apps)


class Migration(migrations.Migration):
    atomic = False

    dependencies = [
        ("mozorg", "0057_alter_homepage_content_products_block"),
        ("wagtailcore", "0097_baselogentry_uuid_action_timestamp_indexes"),
    ]

    operations = [
        migrations.RunPython(forwards, backwards),
    ]
