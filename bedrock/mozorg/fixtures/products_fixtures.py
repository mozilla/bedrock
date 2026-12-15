# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.


from bedrock.mozorg.fixtures.base_fixtures import get_placeholder_image, get_test_index_page
from bedrock.mozorg.fixtures.showcase_fixtures import get_showcase_variants
from bedrock.mozorg.models import HomePage


def get_products_variants() -> list[dict]:
    """Return list of ProductsBlock data variants for testing.

    ProductsBlock is a StaticBlock with no editable fields (its copy comes from Fluent),
    so there is a single variant.

    Returns:
        List of block data dictionaries
    """
    return [
        {
            "type": "products_block",
            "value": None,
            "id": "products-variant-1",
        },
    ]


def get_products_test_page() -> HomePage:
    """Create a HomePage laid out like the live homepage: a showcase block placed
    above the products block, to verify content blocks can be positioned before it.

    Returns:
        HomePage instance with a showcase block followed by the products block
    """
    placeholder_image = get_placeholder_image()
    showcase = get_showcase_variants(placeholder_image.id)[0]

    index_page = get_test_index_page()

    test_page = HomePage.objects.filter(slug="products-block-test").first()
    if test_page:
        return test_page

    test_page = HomePage(
        title="Products Block Test Page",
        slug="products-block-test",
        content=[showcase, *get_products_variants()],
    )

    index_page.add_child(instance=test_page)
    test_page.save_revision().publish()

    return test_page
