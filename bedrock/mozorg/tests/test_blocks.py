# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Tests for Protocol m24 component blocks using fixture-based testing.

This module tests that Wagtail blocks render correctly by:
1. Creating test pages with block variants via fixtures
2. Serving the pages and parsing the HTML with BeautifulSoup
3. Asserting that rendered output matches expected structure and content
"""

from django.conf import settings

import pytest
import wagtail_factories
from bs4 import BeautifulSoup
from wagtail.blocks import StructBlockValidationError

from bedrock.cms.tests.conftest import minimal_site  # noqa: F401
from bedrock.mozorg.blocks import common
from bedrock.mozorg.fixtures.base_fixtures import get_placeholder_image, get_test_index_page
from bedrock.mozorg.fixtures.donate_fixtures import get_donate_test_page, get_donate_variants
from bedrock.mozorg.fixtures.image_caption_fixtures import get_image_caption_test_page, get_image_caption_variants
from bedrock.mozorg.fixtures.intro_fixtures import get_intro_test_pages, get_intro_variants
from bedrock.mozorg.fixtures.products_fixtures import get_products_test_page, get_products_variants
from bedrock.mozorg.fixtures.prose_fixtures import get_prose_test_page, get_prose_variants
from bedrock.mozorg.fixtures.pullquote_fixtures import get_pullquote_test_page, get_pullquote_variants
from bedrock.mozorg.fixtures.showcase_fixtures import get_showcase_test_page, get_showcase_variants
from bedrock.mozorg.fixtures.showcase_gallery_fixtures import get_showcase_gallery_test_page, get_showcase_gallery_variants
from bedrock.mozorg.fixtures.springboard_fixtures import get_springboard_test_page, get_springboard_variants
from bedrock.mozorg.models import HomePage
from bedrock.mozorg.tests.factories import (
    DonateBlockFactory,
    GalleryTileBlockFactory,
    ProseBlockFactory,
    ShowcaseBlockFactory,
    ShowcaseGalleryBlockFactory,
)

pytestmark = [pytest.mark.django_db]


def assert_donate_block_structure(donate_element: BeautifulSoup):
    """Verify the donate block has the expected HTML structure.

    Args:
        donate_element: BeautifulSoup element for the .m24-c-donate div
    """
    # Check required child elements exist
    heading = donate_element.find(class_="m24-c-donate-heading")
    assert heading is not None, "Missing .m24-c-donate-heading element"

    body = donate_element.find(class_="m24-c-donate-body")
    assert body is not None, "Missing .m24-c-donate-body element"

    media = donate_element.find(class_="m24-c-donate-media")
    assert media is not None, "Missing .m24-c-donate-media element"

    cta = donate_element.find(class_="m24-c-donate-cta")
    assert cta is not None, "Missing .m24-c-donate-cta element"

    # Check CTA has a link
    cta_link = cta.find("a", class_="m24-c-cta")
    assert cta_link is not None, "Missing .m24-c-cta link in CTA"


def assert_donate_block_content(donate_element: BeautifulSoup, variant_data: dict):
    """Verify the donate block content matches the input data.

    Args:
        donate_element: BeautifulSoup element for the .m24-c-donate div
        variant_data: The block data dictionary used to create the block
    """
    value = variant_data["value"]

    # Check heading text
    heading = donate_element.find(class_="m24-c-donate-heading")
    assert value["heading"] in heading.get_text(), f"Heading text '{value['heading']}' not found"

    # Check heading is h2 by default
    assert heading.name == "h2", f"Expected h2 heading, got {heading.name}"

    # Check body contains expected content (strip HTML tags for comparison)
    body = donate_element.find(class_="m24-c-donate-body")
    body_text = body.get_text()
    # Extract text from the body HTML for comparison
    expected_body = BeautifulSoup(value["body"], "html.parser").get_text()
    assert expected_body in body_text, f"Body text not found. Expected '{expected_body}' in '{body_text}'"

    # Check CTA link
    cta_link = donate_element.find("a", class_="m24-c-cta")
    assert cta_link is not None, "CTA link not found"

    # Check CTA text
    assert value["cta_text"] in cta_link.get_text(), f"CTA text '{value['cta_text']}' not found"

    # Check CTA href (may have UTM parameters appended for Mozilla properties)
    expected_url = value["cta_link"]["custom_url"]
    assert cta_link["href"].startswith(expected_url.rstrip("/")), f"Expected href to start with '{expected_url}', got '{cta_link['href']}'"

    # Check data-cta-text attribute exists (slugified version of cta_text)
    assert "data-cta-text" in cta_link.attrs, "Missing data-cta-text attribute"
    assert cta_link["data-cta-text"], "data-cta-text attribute is empty"


def assert_donate_block_attributes(wrapper_element: BeautifulSoup, variant_data: dict):
    """Verify the donate block wrapper has correct attributes.

    Args:
        wrapper_element: BeautifulSoup element for the wrapper div (parent of .m24-c-donate)
        variant_data: The block data dictionary used to create the block
    """
    value = variant_data["value"]
    settings = value["settings"]

    # Check background color class
    bg_color = settings["background_color"] or "m24-t-gray"
    expected_class = bg_color
    assert expected_class in wrapper_element.get("class", []), f"Expected class '{expected_class}' not found"

    # Check anchor ID if set
    anchor_id = settings["anchor_id"]
    if anchor_id:
        assert wrapper_element.get("id") == anchor_id, f"Expected id '{anchor_id}', got '{wrapper_element.get('id')}'"

    # Check new_window attributes on CTA
    cta_link = wrapper_element.find("a", class_="m24-c-cta")
    if value["cta_link"].get("new_window"):
        assert cta_link.get("target") == "_blank", "Expected target='_blank' for new_window=True"
        assert "noopener" in cta_link.get("rel", []), "Expected 'noopener' in rel for new_window=True"
        assert "external" in cta_link.get("rel", []), "Expected 'external' in rel for new_window=True"
    else:
        assert cta_link.get("target") is None, "Expected no target attribute for new_window=False"


@pytest.mark.parametrize("serving_method", ("serve", "serve_preview"))
def test_donate_block_renders(minimal_site, rf, serving_method):  # noqa: F811
    """Test that DonateBlock renders with correct structure."""
    # Get placeholder image and create test page
    placeholder_image = get_placeholder_image()
    variants = get_donate_variants(placeholder_image.id)
    test_page = get_donate_test_page()

    # Serve the page
    _relative_url = test_page.relative_url(minimal_site)
    request = rf.get(_relative_url)
    response = getattr(test_page, serving_method)(request)

    assert response.status_code == 200

    # Parse the HTML
    soup = BeautifulSoup(response.content, "html.parser")

    # Find all donate blocks
    donate_divs = soup.find_all("div", class_="m24-c-donate")
    assert len(donate_divs) == len(variants), f"Expected {len(variants)} donate blocks, found {len(donate_divs)}"

    # Check each block has correct structure
    for donate_div in donate_divs:
        assert_donate_block_structure(donate_div)


@pytest.mark.parametrize("serving_method", ("serve", "serve_preview"))
def test_donate_block_content(minimal_site, rf, serving_method):  # noqa: F811
    """Test that DonateBlock content matches input data."""
    placeholder_image = get_placeholder_image()
    variants = get_donate_variants(placeholder_image.id)
    test_page = get_donate_test_page()

    _relative_url = test_page.relative_url(minimal_site)
    request = rf.get(_relative_url)
    response = getattr(test_page, serving_method)(request)

    soup = BeautifulSoup(response.content, "html.parser")
    donate_divs = soup.find_all("div", class_="m24-c-donate")

    for index, variant in enumerate(variants):
        assert_donate_block_content(donate_divs[index], variant)


@pytest.mark.parametrize("serving_method", ("serve", "serve_preview"))
def test_donate_block_wrapper_attributes(minimal_site, rf, serving_method):  # noqa: F811
    """Test that DonateBlock wrapper has correct background color and anchor ID."""
    placeholder_image = get_placeholder_image()
    variants = get_donate_variants(placeholder_image.id)
    test_page = get_donate_test_page()

    _relative_url = test_page.relative_url(minimal_site)
    request = rf.get(_relative_url)
    response = getattr(test_page, serving_method)(request)

    soup = BeautifulSoup(response.content, "html.parser")

    # Find wrapper divs (parent of .m24-c-donate with m24-t-* class)
    for index, variant in enumerate(variants):
        bg_color = variant["value"]["settings"]["background_color"] or "m24-t-gray"
        wrapper_class = bg_color

        # Find the wrapper by its background color class
        wrapper = soup.find("div", class_=wrapper_class)
        assert wrapper is not None, f"Wrapper with class '{wrapper_class}' not found for variant {index}"

        assert_donate_block_attributes(wrapper, variant)


@pytest.mark.parametrize("serving_method", ("serve", "serve_preview"))
def test_donate_block_new_window(minimal_site, rf, serving_method):  # noqa: F811
    """Test that new_window=True adds correct link attributes."""
    placeholder_image = get_placeholder_image()
    variants = get_donate_variants(placeholder_image.id)
    test_page = get_donate_test_page()

    _relative_url = test_page.relative_url(minimal_site)
    request = rf.get(_relative_url)
    response = getattr(test_page, serving_method)(request)

    soup = BeautifulSoup(response.content, "html.parser")

    # Find the variant with new_window=True (variant 4)
    new_window_variant = next(v for v in variants if v["value"]["cta_link"].get("new_window"))
    expected_cta_text = new_window_variant["value"]["cta_text"]

    # Find the link by its CTA text (href may have UTM parameters appended)
    cta_links = soup.find_all("a", class_="m24-c-cta")
    cta_link = next((link for link in cta_links if expected_cta_text in link.get_text()), None)
    assert cta_link is not None, f"CTA link with text '{expected_cta_text}' not found"

    assert cta_link.get("target") == "_blank", "Expected target='_blank'"
    assert "noopener" in cta_link.get("rel", []), "Expected 'noopener' in rel"
    assert "external" in cta_link.get("rel", []), "Expected 'external' in rel"


# Springboard Block Tests


def assert_springboard_block_structure(springboard_element: BeautifulSoup):
    """Verify the springboard block has the expected HTML structure.

    Args:
        springboard_element: BeautifulSoup element for the .m24-c-springboard ul
    """
    # Check it's a ul element
    assert springboard_element.name == "ul", f"Expected ul element, got {springboard_element.name}"

    # Check it has the correct class
    assert "m24-c-springboard" in springboard_element.get("class", []), "Missing .m24-c-springboard class"

    # Check for header row
    header_item = springboard_element.find("li", class_="m24-c-springboard-headings")
    assert header_item is not None, "Missing .m24-c-springboard-headings header row"

    # Check header row structure
    assert header_item.find(class_="m24-c-springboard-type") is not None, "Missing .m24-c-springboard-type in header"
    assert header_item.find(class_="m24-c-springboard-author") is not None, "Missing .m24-c-springboard-author in header"
    assert header_item.find(class_="m24-c-springboard-topic") is not None, "Missing .m24-c-springboard-topic in header"
    assert header_item.find(class_="m24-c-springboard-preview") is not None, "Missing .m24-c-springboard-preview in header"


def assert_springboard_block_content(section_element: BeautifulSoup, variant_data: dict):
    """Verify the springboard block content matches the input data.

    Args:
        section_element: BeautifulSoup element for the section.m24-c-content
        variant_data: The block data dictionary used to create the block
    """
    value = variant_data["value"]

    # Check heading if it exists
    if value.get("heading"):
        heading = section_element.find("h3", class_="m24-c-intro-title")
        assert heading is not None, "Heading element not found when heading text provided"
        assert value["heading"] in heading.get_text(), f"Heading text '{value['heading']}' not found"
        assert heading.get("itemprop") == "sectionTitle", "Missing itemprop='sectionTitle' on heading"
    else:
        heading = section_element.find("h3", class_="m24-c-intro-title")
        assert heading is None, "Heading element should not exist when no heading text provided"

    # Check column headers
    springboard = section_element.find("ul", class_="m24-c-springboard")
    header_row = springboard.find("li", class_="m24-c-springboard-headings")

    type_header = header_row.find(class_="m24-c-springboard-type")
    assert value["column_one"] in type_header.get_text(), f"Column one text '{value['column_one']}' not found"
    assert type_header.get("itemprop") == "columnOne", "Missing itemprop='columnOne'"

    author_header = header_row.find(class_="m24-c-springboard-author")
    assert value["column_two"] in author_header.get_text(), f"Column two text '{value['column_two']}' not found"
    assert author_header.get("itemprop") == "columnTwo", "Missing itemprop='columnTwo'"

    topic_header = header_row.find(class_="m24-c-springboard-topic")
    assert value["column_three"] in topic_header.get_text(), f"Column three text '{value['column_three']}' not found"
    assert topic_header.get("itemprop") == "columnThree", "Missing itemprop='columnThree'"

    preview_header = header_row.find(class_="m24-c-springboard-preview")
    assert value["column_four"] in preview_header.get_text(), f"Column four text '{value['column_four']}' not found"
    assert preview_header.get("itemprop") == "columnFour", "Missing itemprop='columnFour'"

    # Check springboard items
    items = springboard.find_all("li", class_="m24-c-springboard-item")
    # Subtract 1 for the header row
    actual_items = [item for item in items if "m24-c-springboard-headings" not in item.get("class", [])]
    expected_items = value["springboard_items"]

    assert len(actual_items) == len(expected_items), f"Expected {len(expected_items)} items, found {len(actual_items)}"

    # Check each item
    for index, expected_item in enumerate(expected_items):
        item = actual_items[index]

        # Check link
        link = item.find("a", class_="m24-c-springboard-link")
        assert link is not None, f"Link not found in item {index}"
        assert link.get("href") == expected_item["url"], f"Wrong URL in item {index}"

        # Check link_attributes rendered as data-link-text
        if expected_item.get("link_attributes"):
            assert link.get("data-link-text") == expected_item["link_attributes"], (
                f"Wrong data-link-text in item {index}: expected '{expected_item['link_attributes']}', got '{link.get('data-link-text')}'"
            )

        # Check type
        type_div = item.find(class_="m24-c-springboard-type")
        assert type_div is not None, f"Type div not found in item {index}"
        assert expected_item["type"] in type_div.get_text(), f"Wrong type text in item {index}"

        # Check icon if present
        if expected_item.get("type"):
            icon = item.find("span", class_=f"m24-c-springboard-icon-{expected_item['type'].lower()}")
            assert icon is not None, f"Icon with class 'm24-c-springboard-icon-{expected_item['type'].lower()}' not found in item {index}"

        # Check author
        author_div = item.find(class_="m24-c-springboard-author")
        assert author_div is not None, f"Author div not found in item {index}"
        assert expected_item["author"] in author_div.get_text(), f"Wrong author text in item {index}"

        # Check topic
        topic_div = item.find(class_="m24-c-springboard-topic")
        assert topic_div is not None, f"Topic div not found in item {index}"
        assert expected_item["topic"] in topic_div.get_text(), f"Wrong topic text in item {index}"

        # Check preview
        preview_div = item.find(class_="m24-c-springboard-preview")
        assert preview_div is not None, f"Preview div not found in item {index}"
        assert expected_item["preview"] in preview_div.get_text(), f"Wrong preview text in item {index}"


def assert_springboard_block_attributes(section_element: BeautifulSoup, variant_data: dict):
    """Verify the springboard block section has correct attributes.

    Args:
        section_element: BeautifulSoup element for the section.m24-c-content
        variant_data: The block data dictionary used to create the block
    """
    value = variant_data["value"]

    # Check anchor ID if set
    anchor_id = value.get("settings", {}).get("anchor_id")
    if anchor_id:
        assert section_element.get("id") == anchor_id, f"Expected id '{anchor_id}', got '{section_element.get('id')}'"
    else:
        # ID attribute should not be present if anchor_id is empty
        assert section_element.get("id") is None, "ID attribute should not be present when anchor_id is empty"


@pytest.mark.parametrize("serving_method", ("serve", "serve_preview"))
def test_springboard_block_renders(minimal_site, rf, serving_method):  # noqa: F811
    """Test that SpringboardBlock renders with correct structure."""
    variants = get_springboard_variants()
    test_page = get_springboard_test_page()

    # Serve the page
    _relative_url = test_page.relative_url(minimal_site)
    request = rf.get(_relative_url)
    response = getattr(test_page, serving_method)(request)

    assert response.status_code == 200

    # Parse the HTML
    soup = BeautifulSoup(response.content, "html.parser")

    # Find all springboard blocks
    springboard_uls = soup.find_all("ul", class_="m24-c-springboard")
    assert len(springboard_uls) == len(variants), f"Expected {len(variants)} springboard blocks, found {len(springboard_uls)}"

    # Check each block has correct structure
    for springboard_ul in springboard_uls:
        assert_springboard_block_structure(springboard_ul)


@pytest.mark.parametrize("serving_method", ("serve", "serve_preview"))
def test_springboard_block_content(minimal_site, rf, serving_method):  # noqa: F811
    """Test that SpringboardBlock content matches input data."""
    variants = get_springboard_variants()
    test_page = get_springboard_test_page()

    _relative_url = test_page.relative_url(minimal_site)
    request = rf.get(_relative_url)
    response = getattr(test_page, serving_method)(request)

    soup = BeautifulSoup(response.content, "html.parser")
    sections = soup.find_all("section", class_="m24-c-content")

    # Filter sections that contain springboard blocks
    springboard_sections = [s for s in sections if s.find("ul", class_="m24-c-springboard")]
    assert len(springboard_sections) == len(variants), f"Expected {len(variants)} springboard sections, found {len(springboard_sections)}"

    for index, variant in enumerate(variants):
        assert_springboard_block_content(springboard_sections[index], variant)


@pytest.mark.parametrize("serving_method", ("serve", "serve_preview"))
def test_springboard_block_attributes(minimal_site, rf, serving_method):  # noqa: F811
    """Test that SpringboardBlock section has correct anchor ID."""
    variants = get_springboard_variants()
    test_page = get_springboard_test_page()

    _relative_url = test_page.relative_url(minimal_site)
    request = rf.get(_relative_url)
    response = getattr(test_page, serving_method)(request)

    soup = BeautifulSoup(response.content, "html.parser")

    for variant in variants:
        anchor_id = variant["value"].get("settings", {}).get("anchor_id")
        if anchor_id:
            # Find section by anchor ID
            section = soup.find("section", id=anchor_id)
            assert section is not None, f"Section with id '{anchor_id}' not found"
            assert_springboard_block_attributes(section, variant)


def test_springboard_fixture_returns_same_page_when_called_twice(minimal_site):  # noqa: F811
    """Test that get_springboard_test_page() returns the same page on subsequent calls."""
    # First call creates the page
    first_page = get_springboard_test_page()
    assert first_page is not None
    assert first_page.slug == "springboard-block-test"

    # Second call should return the same existing page
    second_page = get_springboard_test_page()
    assert second_page is not None
    assert second_page.id == first_page.id
    assert second_page.slug == first_page.slug


# ShowcaseBlock Tests


def assert_showcase_block_structure(showcase_element: BeautifulSoup, variant_data: dict):
    """Verify the showcase block has the expected HTML structure.

    Args:
        showcase_element: BeautifulSoup element for the outer wrapper div
        variant_data: The block data dictionary used to create the block
    """
    value = variant_data["value"]
    # Check content wrapper exists
    content_wrapper = showcase_element.find(class_="m24-c-content")
    assert content_wrapper is not None, "Missing .m24-c-content element"

    # Check text header section exists
    text_header = content_wrapper.find(class_="m24-c-showcase-text")
    assert text_header is not None, "Missing .m24-c-showcase-text element"

    # Check title exists and is h2
    title = text_header.find(class_="m24-c-showcase-heading")
    assert title is not None, "Missing .m24-c-showcase-heading element"
    assert title.name == "h2", f"Expected h2 title, got {title.name}"

    # Check body exists
    body = text_header.find(class_="m24-c-showcase-body")
    assert body is not None, "Missing .m24-c-showcase-body element"

    # Check showcase media section exists
    showcase_section = content_wrapper.find(class_="m24-c-showcase")
    assert showcase_section is not None, "Missing .m24-c-showcase element"

    media = showcase_section.find(class_="m24-c-showcase-media")
    assert media is not None, "Missing .m24-c-showcase-media element"

    # Check image exists
    image = media.find("img")
    assert image is not None, "Missing image in media section"

    has_cta_link = bool(value.get("cta_link", {}).get("link_to"))
    has_cta = bool(value.get("cta_text")) and has_cta_link

    if value["cta_label"]:
        # Check second text section with label and, if present, a CTA
        text_sections = content_wrapper.find_all(class_="m24-c-showcase-text")
        assert len(text_sections) >= 2, "Expected at least 2 .m24-c-showcase-text sections"

        label_section = text_sections[1]
        label = label_section.find(class_="m24-c-showcase-label")
        assert label is not None, "Missing .m24-c-showcase-label element"
        assert label.name == "p", f"Expected p label, got {label.name}"

        cta = label_section.find("a", class_="m24-c-cta")
        if has_cta:
            assert cta is not None, "Missing .m24-c-cta link"
        else:
            assert cta is None, "Unexpected .m24-c-cta link with no cta_text/cta_link"
    else:
        # No label: the CTA (if any) is a bare paragraph, not a second text section
        assert content_wrapper.find(class_="m24-c-showcase-label") is None, "Unexpected .m24-c-showcase-label element for empty label"
        if has_cta:
            cta = content_wrapper.find("a", class_="m24-c-cta")
            assert cta is not None, "Missing .m24-c-cta link"


def assert_showcase_block_content(showcase_element: BeautifulSoup, variant_data: dict):
    """Verify the showcase block content matches the input data.

    Args:
        showcase_element: BeautifulSoup element for the outer wrapper div
        variant_data: The block data dictionary used to create the block
    """
    value = variant_data["value"]

    # Check heading text
    title = showcase_element.find(class_="m24-c-showcase-heading")
    assert value["heading"] in title.get_text(), f"Heading text '{value['heading']}' not found"

    # Check body contains expected content
    body = showcase_element.find(class_="m24-c-showcase-body")
    body_text = body.get_text()
    expected_body = BeautifulSoup(value["body"], "html.parser").get_text()
    assert expected_body in body_text, f"Body text not found. Expected '{expected_body}' in '{body_text}'"

    # Check label text, if a label was provided
    label = showcase_element.find(class_="m24-c-showcase-label")
    if value["cta_label"]:
        assert label is not None, "Missing .m24-c-showcase-label element"
        assert value["cta_label"] in label.get_text(), f"Label text '{value['cta_label']}' not found"
    else:
        assert label is None, "Unexpected .m24-c-showcase-label element for empty label"

    # Check CTA link, if cta_text and cta_link were both provided
    has_cta_link = bool(value.get("cta_link", {}).get("link_to"))
    if value.get("cta_text") and has_cta_link:
        cta_link = showcase_element.find("a", class_="m24-c-cta")
        assert cta_link is not None, "CTA link not found"

        # Check CTA text
        assert value["cta_text"] in cta_link.get_text(), f"CTA text '{value['cta_text']}' not found"

        # Check CTA href
        expected_url = value["cta_link"]["custom_url"]
        assert cta_link["href"].startswith(expected_url.rstrip("/")), f"Expected href to start with '{expected_url}', got '{cta_link['href']}'"

        # Check data-cta-text attribute exists
        assert "data-cta-text" in cta_link.attrs, "Missing data-cta-text attribute"
        assert cta_link["data-cta-text"], "data-cta-text attribute is empty"
    else:
        assert showcase_element.find("a", class_="m24-c-cta") is None, "Unexpected .m24-c-cta link with no cta_text/cta_link"

    # Check image alt text if provided
    image = showcase_element.find("img")
    if value["image_alt"]:
        assert image.get("alt") == value["image_alt"], f"Expected alt text '{value['image_alt']}', got '{image.get('alt')}'"


def assert_showcase_block_attributes(wrapper_element: BeautifulSoup, variant_data: dict):
    """Verify the showcase block wrapper has correct attributes.

    Args:
        wrapper_element: BeautifulSoup element for the wrapper div
        variant_data: The block data dictionary used to create the block
    """
    value = variant_data["value"]
    settings = value["settings"]

    # Check background color class if set
    bg_color = settings["background_color"]
    if bg_color:
        assert bg_color in wrapper_element.get("class", []), f"Expected class '{bg_color}' not found"

    # Check .m24-c-showcase component wrapper exists (nested inside .m24-c-content,
    # not necessarily on the same element as the background color)
    assert wrapper_element.find(class_="m24-c-showcase") is not None, "Missing .m24-c-showcase element"

    # Check anchor ID if set
    anchor_id = settings["anchor_id"]
    if anchor_id:
        assert wrapper_element.get("id") == anchor_id, f"Expected id '{anchor_id}', got '{wrapper_element.get('id')}'"

    # Check new_window attributes on CTA if applicable
    cta_link = wrapper_element.find("a", class_="m24-c-cta")
    if value["cta_link"].get("new_window"):
        assert cta_link.get("target") == "_blank", "Expected target='_blank' for new_window=True"
        assert "noopener" in cta_link.get("rel", []), "Expected 'noopener' in rel for new_window=True"
        assert "external" in cta_link.get("rel", []), "Expected 'external' in rel for new_window=True"


@pytest.mark.parametrize("serving_method", ("serve", "serve_preview"))
def test_showcase_block_renders(minimal_site, rf, serving_method):  # noqa: F811
    """Test that ShowcaseBlock renders with correct structure."""
    # Get placeholder image and create test page
    placeholder_image = get_placeholder_image()
    variants = get_showcase_variants(placeholder_image.id)
    test_page = get_showcase_test_page()

    # Serve the page
    _relative_url = test_page.relative_url(minimal_site)
    request = rf.get(_relative_url)
    response = getattr(test_page, serving_method)(request)

    assert response.status_code == 200

    # Parse the HTML
    soup = BeautifulSoup(response.content, "html.parser")

    # Find all showcase blocks by looking for m24-c-content wrappers
    # (which are unique to showcase blocks in the template)
    content_wrappers = soup.find_all("div", class_="m24-c-content")
    showcase_blocks = [wrapper.parent for wrapper in content_wrappers]

    assert len(showcase_blocks) == len(variants), f"Expected {len(variants)} showcase blocks, found {len(showcase_blocks)}"

    # Check each block has correct structure
    for showcase_block, variant in zip(showcase_blocks, variants):
        assert_showcase_block_structure(showcase_block, variant)


@pytest.mark.parametrize("serving_method", ("serve", "serve_preview"))
def test_showcase_block_content(minimal_site, rf, serving_method):  # noqa: F811
    """Test that ShowcaseBlock content matches input data."""
    placeholder_image = get_placeholder_image()
    variants = get_showcase_variants(placeholder_image.id)
    test_page = get_showcase_test_page()

    _relative_url = test_page.relative_url(minimal_site)
    request = rf.get(_relative_url)
    response = getattr(test_page, serving_method)(request)

    soup = BeautifulSoup(response.content, "html.parser")

    # Find all showcase titles to identify each block
    titles = soup.find_all(class_="m24-c-showcase-heading")
    assert len(titles) == len(variants), f"Expected {len(variants)} showcase titles, found {len(titles)}"

    for index, variant in enumerate(variants):
        # Find the showcase block containing this title
        title = titles[index]
        showcase_block = title.find_parent(class_="m24-c-content").parent

        assert_showcase_block_content(showcase_block, variant)


@pytest.mark.parametrize("serving_method", ("serve", "serve_preview"))
def test_showcase_block_wrapper_attributes(minimal_site, rf, serving_method):  # noqa: F811
    """Test that ShowcaseBlock wrapper has correct background color and anchor ID."""
    placeholder_image = get_placeholder_image()
    variants = get_showcase_variants(placeholder_image.id)
    test_page = get_showcase_test_page()

    _relative_url = test_page.relative_url(minimal_site)
    request = rf.get(_relative_url)
    response = getattr(test_page, serving_method)(request)

    soup = BeautifulSoup(response.content, "html.parser")

    # Find showcase blocks and verify each one
    titles = soup.find_all(class_="m24-c-showcase-heading")

    for index, variant in enumerate(variants):
        title = titles[index]
        wrapper = title.find_parent(class_="m24-c-content").parent

        assert_showcase_block_attributes(wrapper, variant)


@pytest.mark.parametrize("serving_method", ("serve", "serve_preview"))
def test_showcase_block_new_window(minimal_site, rf, serving_method):  # noqa: F811
    """Test that new_window=True adds correct link attributes."""
    placeholder_image = get_placeholder_image()
    variants = get_showcase_variants(placeholder_image.id)
    test_page = get_showcase_test_page()

    _relative_url = test_page.relative_url(minimal_site)
    request = rf.get(_relative_url)
    response = getattr(test_page, serving_method)(request)

    soup = BeautifulSoup(response.content, "html.parser")

    # Find the variant with new_window=True (variant 4)
    new_window_variant = next(v for v in variants if v["value"]["cta_link"].get("new_window"))
    expected_cta_text = new_window_variant["value"]["cta_text"]

    # Find the link by its CTA text
    cta_links = soup.find_all("a", class_="m24-c-cta")
    cta_link = next((link for link in cta_links if expected_cta_text in link.get_text()), None)
    assert cta_link is not None, f"CTA link with text '{expected_cta_text}' not found"

    assert cta_link.get("target") == "_blank", "Expected target='_blank'"
    assert "noopener" in cta_link.get("rel", []), "Expected 'noopener' in rel"
    assert "external" in cta_link.get("rel", []), "Expected 'external' in rel"


# ShowcaseGalleryBlock Tests


def assert_showcase_gallery_block_structure(careers_element: BeautifulSoup):
    """Verify the showcase gallery block has the expected HTML structure.

    Args:
        careers_element: BeautifulSoup element for the .m24-c-careers div
    """
    # Check title exists and is h2
    title = careers_element.find(class_="m24-c-careers-title")
    assert title is not None, "Missing .m24-c-careers-title element"
    assert title.name == "h2", f"Expected h2 title, got {title.name}"

    # Check media container and pictures
    media = careers_element.find(class_="m24-c-careers-media")
    assert media is not None, "Missing .m24-c-careers-media element"

    pictures = media.find_all("picture")
    assert len(pictures) > 0, "Expected at least one <picture> element in media"

    for picture in pictures:
        assert picture.find("img") is not None, "Missing <img> inside <picture>"

    # Check body text paragraph
    body = careers_element.find(class_="m24-consider-cta-info")
    assert body is not None, "Missing .m24-consider-cta-info element"

    # Check CTA container and link
    cta_container = careers_element.find(class_="m24-c-careers-cta")
    assert cta_container is not None, "Missing .m24-c-careers-cta element"

    cta_link = cta_container.find("a", class_="m24-c-cta")
    assert cta_link is not None, "Missing .m24-c-cta link in CTA container"


def assert_showcase_gallery_block_content(careers_element: BeautifulSoup, variant_data: dict):
    """Verify the showcase gallery block content matches the input data.

    Args:
        careers_element: BeautifulSoup element for the .m24-c-careers div
        variant_data: The block data dictionary used to create the block
    """
    value = variant_data["value"]

    # Check heading text
    title = careers_element.find(class_="m24-c-careers-title")
    assert value["heading"] in title.get_text(), f"Heading text '{value['heading']}' not found"

    # Check number of pictures matches number of tiles
    media = careers_element.find(class_="m24-c-careers-media")
    pictures = media.find_all("picture")
    assert len(pictures) == len(value["tiles"]), f"Expected {len(value['tiles'])} pictures, found {len(pictures)}"

    # Check body text
    body = careers_element.find(class_="m24-consider-cta-info")
    assert value["body"] in body.get_text(), f"Body text '{value['body']}' not found"

    # Check CTA text and href
    cta_link = careers_element.find("a", class_="m24-c-cta")
    assert cta_link is not None, "CTA link not found"
    assert value["cta_text"] in cta_link.get_text(), f"CTA text '{value['cta_text']}' not found"

    expected_url = value["cta_link"]["custom_url"]
    assert cta_link["href"].startswith(expected_url.rstrip("/")), f"Expected href to start with '{expected_url}', got '{cta_link['href']}'"

    assert "data-cta-text" in cta_link.attrs, "Missing data-cta-text attribute"
    assert cta_link["data-cta-text"], "data-cta-text attribute is empty"


def assert_showcase_gallery_block_attributes(careers_element: BeautifulSoup, variant_data: dict):
    """Verify the showcase gallery block wrapper has correct attributes.

    Args:
        careers_element: BeautifulSoup element for the .m24-c-careers div
        variant_data: The block data dictionary used to create the block
    """
    value = variant_data["value"]
    settings = value["settings"]

    # bg_color and anchor_id are on the outer <section>, not on .m24-c-careers
    section = careers_element.parent

    # Check background color class if set
    bg_color = settings["background_color"]
    if bg_color:
        assert bg_color in section.get("class", []), f"Expected class '{bg_color}' not found on section"

    # Check anchor ID if set
    anchor_id = settings["anchor_id"]
    if anchor_id:
        assert section.get("id") == anchor_id, f"Expected id '{anchor_id}', got '{section.get('id')}'"

    # Check new_window attributes on CTA
    cta_link = careers_element.find("a", class_="m24-c-cta")
    if value["cta_link"].get("new_window"):
        assert cta_link.get("target") == "_blank", "Expected target='_blank' for new_window=True"
        assert "noopener" in cta_link.get("rel", []), "Expected 'noopener' in rel for new_window=True"
        assert "external" in cta_link.get("rel", []), "Expected 'external' in rel for new_window=True"
    else:
        assert cta_link.get("target") is None, "Expected no target attribute for new_window=False"


@pytest.mark.parametrize("serving_method", ("serve", "serve_preview"))
def test_showcase_gallery_block_renders(minimal_site, rf, serving_method):  # noqa: F811
    """Test that ShowcaseGalleryBlock renders with correct structure."""
    placeholder_image = get_placeholder_image()
    variants = get_showcase_gallery_variants(placeholder_image.id)
    test_page = get_showcase_gallery_test_page()

    _relative_url = test_page.relative_url(minimal_site)
    request = rf.get(_relative_url)
    response = getattr(test_page, serving_method)(request)

    assert response.status_code == 200

    soup = BeautifulSoup(response.content, "html.parser")

    careers_divs = soup.find_all("div", class_="m24-c-careers")
    assert len(careers_divs) == len(variants), f"Expected {len(variants)} showcase gallery blocks, found {len(careers_divs)}"

    for careers_div in careers_divs:
        assert_showcase_gallery_block_structure(careers_div)


@pytest.mark.parametrize("serving_method", ("serve", "serve_preview"))
def test_showcase_gallery_block_content(minimal_site, rf, serving_method):  # noqa: F811
    """Test that ShowcaseGalleryBlock content matches input data."""
    placeholder_image = get_placeholder_image()
    variants = get_showcase_gallery_variants(placeholder_image.id)
    test_page = get_showcase_gallery_test_page()

    _relative_url = test_page.relative_url(minimal_site)
    request = rf.get(_relative_url)
    response = getattr(test_page, serving_method)(request)

    soup = BeautifulSoup(response.content, "html.parser")
    careers_divs = soup.find_all("div", class_="m24-c-careers")

    for index, variant in enumerate(variants):
        assert_showcase_gallery_block_content(careers_divs[index], variant)


@pytest.mark.parametrize("serving_method", ("serve", "serve_preview"))
def test_showcase_gallery_block_attributes(minimal_site, rf, serving_method):  # noqa: F811
    """Test that ShowcaseGalleryBlock has correct background color and anchor ID."""
    placeholder_image = get_placeholder_image()
    variants = get_showcase_gallery_variants(placeholder_image.id)
    test_page = get_showcase_gallery_test_page()

    _relative_url = test_page.relative_url(minimal_site)
    request = rf.get(_relative_url)
    response = getattr(test_page, serving_method)(request)

    soup = BeautifulSoup(response.content, "html.parser")
    careers_divs = soup.find_all("div", class_="m24-c-careers")

    for index, variant in enumerate(variants):
        assert_showcase_gallery_block_attributes(careers_divs[index], variant)


@pytest.mark.parametrize("serving_method", ("serve", "serve_preview"))
def test_showcase_gallery_block_new_window(minimal_site, rf, serving_method):  # noqa: F811
    """Test that new_window=True adds correct link attributes."""
    placeholder_image = get_placeholder_image()
    variants = get_showcase_gallery_variants(placeholder_image.id)
    test_page = get_showcase_gallery_test_page()

    _relative_url = test_page.relative_url(minimal_site)
    request = rf.get(_relative_url)
    response = getattr(test_page, serving_method)(request)

    soup = BeautifulSoup(response.content, "html.parser")

    new_window_variant = next(v for v in variants if v["value"]["cta_link"].get("new_window"))
    expected_cta_text = new_window_variant["value"]["cta_text"]

    cta_links = soup.find_all("a", class_="m24-c-cta")
    cta_link = next((link for link in cta_links if expected_cta_text in link.get_text()), None)
    assert cta_link is not None, f"CTA link with text '{expected_cta_text}' not found"

    assert cta_link.get("target") == "_blank", "Expected target='_blank'"
    assert "noopener" in cta_link.get("rel", []), "Expected 'noopener' in rel"
    assert "external" in cta_link.get("rel", []), "Expected 'external' in rel"


# ProseBlock Tests


def assert_prose_block_structure(prose_element: BeautifulSoup):
    """Verify the prose block has the expected HTML structure.

    Args:
        prose_element: BeautifulSoup element for the .m24-c-prose div
    """
    hgroup = prose_element.find(class_="m24-c-prose-heading")
    assert hgroup is not None, "Missing .m24-c-prose-heading element"
    assert hgroup.name == "hgroup"
    assert "m24-c-intro" in hgroup["class"], "Expected the prose heading group to use the intro component"

    heading = hgroup.find(class_="m24-c-intro-title")
    assert heading is not None, "Missing .m24-c-intro-title element"
    assert heading.name == "h2", f"Expected h2 heading, got {heading.name}"

    body = prose_element.find(class_="m24-c-prose-body")
    assert body is not None, "Missing .m24-c-prose-body element"


def assert_prose_block_content(prose_element: BeautifulSoup, variant_data: dict):
    """Verify the prose block content matches the input data.

    Args:
        prose_element: BeautifulSoup element for the .m24-c-prose div
        variant_data: The block data dictionary used to create the block
    """
    value = variant_data["value"]

    hgroup = prose_element.find(class_="m24-c-prose-heading")
    heading = hgroup.find(class_="m24-c-intro-title")
    assert value["heading"] in heading.get_text(), f"Heading text '{value['heading']}' not found"

    subheading = hgroup.find("p")
    if value["sub_heading"]:
        assert subheading is not None, "Missing sub-heading paragraph"
        assert value["sub_heading"] in subheading.get_text(), f"Sub-heading text '{value['sub_heading']}' not found"
    else:
        assert subheading is None, "Unexpected sub-heading paragraph"

    body = prose_element.find(class_="m24-c-prose-body")
    body_text = body.get_text()
    expected_text = BeautifulSoup(value["body"], "html.parser").get_text()
    assert expected_text.strip() in body_text, "Body text not found in prose body"

    # section CTA is a sibling of the .m24-c-prose div, inside .m24-c-content
    content_div = prose_element.parent
    cta_text = value.get("cta_text", "")
    cta_link = value.get("cta_link", {})
    if cta_text and cta_link:
        cta = content_div.find("a", class_="m24-c-cta")
        assert cta is not None, "Missing .m24-c-cta link"
        assert cta_text in cta.get_text(), f"CTA text '{cta_text}' not found"
        expected_url = cta_link["custom_url"]
        assert cta["href"].startswith(expected_url.rstrip("/")), f"Expected href to start with '{expected_url}'"
    else:
        cta = content_div.find("a", class_="m24-c-cta")
        assert cta is None, "Unexpected .m24-c-cta link in block without CTA"


def assert_prose_block_attributes(prose_element: BeautifulSoup, variant_data: dict):
    """Verify the prose block has correct layout classes, background color, and anchor ID.

    Args:
        prose_element: BeautifulSoup element for the .m24-c-prose div
        variant_data: The block data dictionary used to create the block
    """
    value = variant_data["value"]
    settings = value["settings"]

    # bg_color and anchor_id are on the outer wrapper div (grandparent of .m24-c-prose)
    outer_div = prose_element.parent.parent

    bg_color = settings["background_color"]
    if bg_color:
        assert bg_color in outer_div.get("class", []), f"Expected class '{bg_color}' not found on outer wrapper"

    anchor_id = settings["anchor_id"]
    if anchor_id:
        assert outer_div.get("id") == anchor_id, f"Expected id '{anchor_id}', got '{outer_div.get('id')}'"

    # Layout classes are on the .m24-c-prose element itself
    prose_classes = prose_element.get("class", [])
    if settings["two_column_layout"]:
        assert "m24-l-two-columns" in prose_classes, "Expected 'm24-l-two-columns' class for two-column layout"
    else:
        assert "m24-l-two-columns" not in prose_classes, "Unexpected 'm24-l-two-columns' class"

    if settings["reverse"]:
        assert "m24-l-reversed" in prose_classes, "Expected 'm24-l-reversed' class for reversed layout"
    else:
        assert "m24-l-reversed" not in prose_classes, "Unexpected 'm24-l-reversed' class"

    # Variants saved without heading_size fall back to the default (Large).
    heading_size = settings.get("heading_size", "m24-t-lg")
    heading = prose_element.find(class_="m24-c-intro-title")
    assert heading["class"] == (["m24-c-intro-title", heading_size] if heading_size else ["m24-c-intro-title"])


@pytest.mark.parametrize("serving_method", ("serve", "serve_preview"))
def test_prose_block_renders(minimal_site, rf, serving_method):  # noqa: F811
    """Test that ProseBlock renders with correct structure."""
    variants = get_prose_variants()
    test_page = get_prose_test_page()

    _relative_url = test_page.relative_url(minimal_site)
    request = rf.get(_relative_url)
    response = getattr(test_page, serving_method)(request)

    assert response.status_code == 200

    soup = BeautifulSoup(response.content, "html.parser")

    prose_divs = soup.find_all("div", class_="m24-c-prose")
    assert len(prose_divs) == len(variants), f"Expected {len(variants)} prose blocks, found {len(prose_divs)}"

    for prose_div in prose_divs:
        assert_prose_block_structure(prose_div)


@pytest.mark.parametrize("serving_method", ("serve", "serve_preview"))
def test_prose_block_content(minimal_site, rf, serving_method):  # noqa: F811
    """Test that ProseBlock content matches input data."""
    variants = get_prose_variants()
    test_page = get_prose_test_page()

    _relative_url = test_page.relative_url(minimal_site)
    request = rf.get(_relative_url)
    response = getattr(test_page, serving_method)(request)

    soup = BeautifulSoup(response.content, "html.parser")
    prose_divs = soup.find_all("div", class_="m24-c-prose")

    for index, variant in enumerate(variants):
        assert_prose_block_content(prose_divs[index], variant)


@pytest.mark.parametrize("serving_method", ("serve", "serve_preview"))
def test_prose_block_attributes(minimal_site, rf, serving_method):  # noqa: F811
    """Test that ProseBlock has correct layout classes, background color, and anchor ID."""
    variants = get_prose_variants()
    test_page = get_prose_test_page()

    _relative_url = test_page.relative_url(minimal_site)
    request = rf.get(_relative_url)
    response = getattr(test_page, serving_method)(request)

    soup = BeautifulSoup(response.content, "html.parser")
    prose_divs = soup.find_all("div", class_="m24-c-prose")

    for index, variant in enumerate(variants):
        assert_prose_block_attributes(prose_divs[index], variant)


@pytest.mark.parametrize("serving_method", ("serve", "serve_preview"))
def test_prose_block_cta_new_window(minimal_site, rf, serving_method):  # noqa: F811
    """Test that a prose block CTA with new_window=True has correct link attributes."""
    variants = get_prose_variants()
    test_page = get_prose_test_page()

    _relative_url = test_page.relative_url(minimal_site)
    request = rf.get(_relative_url)
    response = getattr(test_page, serving_method)(request)

    soup = BeautifulSoup(response.content, "html.parser")

    new_window_variant = next(v for v in variants if v["value"].get("cta_link", {}).get("new_window"))
    expected_cta_text = new_window_variant["value"]["cta_text"]

    cta_links = soup.find_all("a", class_="m24-c-cta")
    cta_link = next((link for link in cta_links if expected_cta_text in link.get_text()), None)
    assert cta_link is not None, f"CTA link with text '{expected_cta_text}' not found"

    assert cta_link.get("target") == "_blank", "Expected target='_blank'"
    assert "noopener" in cta_link.get("rel", []), "Expected 'noopener' in rel"
    assert "external" in cta_link.get("rel", []), "Expected 'external' in rel"


def test_prose_block_without_heading_size_renders_large():
    """Prose data saved before heading_size existed keeps its original size (Large)."""
    block = common.ProseBlock()
    value = block.to_python(
        {
            "settings": {"background_color": "", "two_column_layout": True, "reverse": False, "anchor_id": ""},
            "heading": "Legacy prose",
            "sub_heading": "",
            "body": "<p>Body.</p>",
            "cta_text": "",
            "cta_link": {},
        }
    )

    assert value["settings"]["heading_size"] == "m24-t-lg"
    heading = BeautifulSoup(block.render(value), "html.parser").find(class_="m24-c-intro-title")
    assert heading["class"] == ["m24-c-intro-title", "m24-t-lg"]


# CTALinkRequiredMixin Tests


def assert_cta_link_required_when_text_filled(block, invalid_value, valid_value):
    """Verify a block mixing in CTALinkRequiredMixin rejects cta_text without cta_link,
    but accepts a value where cta_link is filled in (or cta_text is unset).

    Args:
        block: An instance of the block under test.
        invalid_value: A block value with cta_text set but cta_link empty; must raise.
        valid_value: A block value expected to pass validation.
    """
    with pytest.raises(StructBlockValidationError) as exc_info:
        block.clean(invalid_value)
    assert "cta_link" in exc_info.value.block_errors

    block.clean(valid_value)  # should not raise


def test_donate_block_cta_link_required_when_text_filled():
    """DonateBlock.cta_text is always required, so the valid case fills in cta_link instead."""
    block = common.DonateBlock()
    invalid_value = DonateBlockFactory(cta_link__link_to="")
    valid_value = DonateBlockFactory(cta_link__link_to="custom_url", cta_link__custom_url="https://example.com")
    assert_cta_link_required_when_text_filled(block, invalid_value, valid_value)


def test_showcase_block_cta_link_required_when_text_filled():
    block = common.ShowcaseBlock()
    invalid_value = ShowcaseBlockFactory(cta_text="Read more", cta_link__link_to="")
    valid_value = ShowcaseBlockFactory(cta_text="", cta_link__link_to="")
    assert_cta_link_required_when_text_filled(block, invalid_value, valid_value)


def test_prose_block_cta_link_required_when_text_filled():
    block = common.ProseBlock()
    invalid_value = ProseBlockFactory(cta_text="Read more", cta_link__link_to="")
    valid_value = ProseBlockFactory(cta_text="", cta_link__link_to="")
    assert_cta_link_required_when_text_filled(block, invalid_value, valid_value)


def test_gallery_tile_block_cta_link_required_when_text_filled():
    block = common.GalleryTileBlock()
    invalid_value = GalleryTileBlockFactory(cta_text="Read more", cta_link__link_to="")
    valid_value = GalleryTileBlockFactory(cta_text="", cta_link__link_to="")
    assert_cta_link_required_when_text_filled(block, invalid_value, valid_value)


def test_showcase_gallery_block_cta_link_required_when_text_filled():
    """ShowcaseGalleryBlock.tiles requires at least one tile, so both values need one."""
    block = common.ShowcaseGalleryBlock()
    tile = wagtail_factories.ImageChooserBlockFactory()
    invalid_value = ShowcaseGalleryBlockFactory(cta_text="Read more", cta_link__link_to="", tiles__0__image=tile)
    valid_value = ShowcaseGalleryBlockFactory(cta_text="", cta_link__link_to="", tiles__0__image=tile)
    assert_cta_link_required_when_text_filled(block, invalid_value, valid_value)


def _serve_soup(page, site, rf, serving_method) -> BeautifulSoup:
    response = getattr(page, serving_method)(rf.get(page.relative_url(site)))
    assert response.status_code == 200
    return BeautifulSoup(response.content, "html.parser")


# IntroBlock Tests


@pytest.mark.parametrize("serving_method", ("serve", "serve_preview"))
def test_intro_block_content(minimal_site, rf, serving_method):  # noqa: F811
    """Each intro renders an <h1> heading and its body only when one is set."""
    variants = get_intro_variants()
    test_pages = get_intro_test_pages()

    for variant, test_page in zip(variants, test_pages):
        value = variant["value"]
        soup = _serve_soup(test_page, minimal_site, rf, serving_method)

        intros = soup.find_all(class_="m24-c-intro")
        assert len(intros) == 1
        intro = intros[0]

        heading = intro.find(class_="m24-c-intro-title")
        assert heading.name == "h1", f"Expected h1 heading, got {heading.name}"
        assert heading.get_text() == value["heading"]

        paragraphs = intro.find_all("p")
        if value["body"]:
            expected_text = BeautifulSoup(value["body"], "html.parser").get_text()
            assert expected_text in intro.get_text()
            for link in BeautifulSoup(value["body"], "html.parser").find_all("a"):
                assert intro.find("a", href=link["href"]) is not None, f"Expected link to {link['href']}"
        else:
            assert paragraphs == [], "Unexpected body paragraph in intro without body"


@pytest.mark.parametrize("serving_method", ("serve", "serve_preview"))
def test_intro_block_attributes(minimal_site, rf, serving_method):  # noqa: F811
    """Heading size is applied to the heading; background color to the outer wrapper, which has no id."""
    variants = get_intro_variants()
    test_pages = get_intro_test_pages()

    for variant, test_page in zip(variants, test_pages):
        settings = variant["value"]["settings"]
        soup = _serve_soup(test_page, minimal_site, rf, serving_method)

        heading = soup.find(class_="m24-c-intro-title")
        expected_classes = ["m24-c-intro-title", settings["heading_size"]] if settings["heading_size"] else ["m24-c-intro-title"]
        assert heading["class"] == expected_classes

        # .m24-c-intro > .m24-c-content > outer wrapper
        outer = soup.find(class_="m24-c-intro").parent.parent
        assert outer.name == "section"
        assert soup.find(class_="m24-c-intro").name == "div"
        assert soup.find(class_="m24-c-intro").parent["class"] == ["m24-c-content"]
        expected_outer_classes = ["m24-c-intro-section"]
        if settings["background_color"]:
            expected_outer_classes.append(settings["background_color"])
        assert outer.get("class") == expected_outer_classes
        assert outer.get("id") is None

        # The first-child-of-<main> selector in intro.scss doubles the top padding.
        assert outer.parent.name == "main"
        assert outer is outer.parent.find(True)


def test_intro_block_without_heading_size_renders_x_large():
    """Intro data saved before heading_size existed falls back to the default (X large)."""
    block = common.IntroBlock()
    value = block.to_python({"settings": {"background_color": ""}, "heading": "Legacy intro", "body": ""})

    assert value["settings"]["heading_size"] == ""
    heading = BeautifulSoup(block.render(value), "html.parser").find(class_="m24-c-intro-title")
    assert heading["class"] == ["m24-c-intro-title"]


# ImageCaptionBlock Tests


@pytest.mark.parametrize("serving_method", ("serve", "serve_preview"))
def test_image_caption_block_content(minimal_site, rf, serving_method):  # noqa: F811
    """Each image caption renders a <figure> with the image, its alt text and an optional caption."""
    variants = get_image_caption_variants(get_placeholder_image().id)
    soup = _serve_soup(get_image_caption_test_page(), minimal_site, rf, serving_method)

    figures = soup.find_all("figure", class_="m24-c-longform-figure")
    assert len(figures) == len(variants)

    for figure, variant in zip(figures, variants):
        value = variant["value"]
        assert figure.parent.get("class") == ["m24-c-longform"]

        image = figure.find("img", class_="m24-c-longform-figure-image")
        assert image is not None
        assert image.get("alt") == value["image"]["image_alt"]
        assert image.get("loading") == "lazy"

        caption = figure.find("figcaption")
        if value["caption"]:
            expected = BeautifulSoup(value["caption"], "html.parser")
            assert expected.get_text() in caption.get_text()
            assert caption.find("em") is not None
            assert caption.find("a", href=expected.find("a")["href"]) is not None
        else:
            assert caption is None, "Unexpected <figcaption> in image without caption"


# PullquoteBlock Tests


@pytest.mark.parametrize("serving_method", ("serve", "serve_preview"))
def test_pullquote_block_content(minimal_site, rf, serving_method):  # noqa: F811
    """Each pullquote renders a <blockquote> with optional author, citation and background color."""
    variants = get_pullquote_variants()
    soup = _serve_soup(get_pullquote_test_page(), minimal_site, rf, serving_method)

    pullquotes = soup.find_all("figure", class_="m24-c-pullquote")
    assert len(pullquotes) == len(variants)

    for pullquote, variant in zip(pullquotes, variants):
        value = variant["value"]
        bg_color = value["settings"]["background_color"]
        content = pullquote.parent
        outer = content.parent
        assert content.get("class") == ["m24-c-content"]
        assert (outer.get("class") or []) == ([bg_color] if bg_color else [])

        blockquote = pullquote.find("blockquote")
        assert BeautifulSoup(value["quote"], "html.parser").get_text() in blockquote.get_text()

        author = pullquote.find(class_="m24-c-pullquote-author")
        citation = pullquote.find(class_="m24-c-pullquote-citation")
        if value["author"]:
            assert author.get_text() == value["author"]
        else:
            assert author is None
        if value["citation"]:
            expected = BeautifulSoup(value["citation"], "html.parser")
            assert citation.get_text().strip() == expected.get_text()
            for link in expected.find_all("a"):
                assert citation.find("a", href=link["href"]) is not None, f"Expected link to {link['href']}"
            assert citation.find("i") is not None
        else:
            assert citation is None

        if not value["author"] and not value["citation"]:
            assert pullquote.find("figcaption") is None


# ProductsBlock


PRODUCTS_UTM_PARAMS = "?utm_source=www.mozilla.org&utm_medium=referral&utm_campaign=home"


def get_expected_products() -> list[dict]:
    """Products expected in the launchpad for en-US, in display order."""
    return [
        {
            "theme": "m24-t-product-firefox",
            "cta_text": "Firefox",
            "title": "Firefox",
            "href": f"https://www.firefox.com/{PRODUCTS_UTM_PARAMS}",
            "info": "Get the gold standard for browsing with speed, privacy and control.",
        },
        {
            "theme": "m24-t-product-thunderbird",
            "cta_text": "Thunderbird",
            "title": "Thunderbird",
            "href": f"https://www.thunderbird.net/{PRODUCTS_UTM_PARAMS}",
            "info": "Go chaos-free with one app for all your emails, calendars and contacts.",
        },
        {
            "theme": "m24-t-product-firefox-enterprise",
            "cta_text": "Firefox Enterprise",
            "title": "Firefox Enterprise",
            "href": f"{settings.FXC_BASE_URL}/enterprise/{PRODUCTS_UTM_PARAMS}",
            "info": "Protect and govern your organization’s data flows directly in the browser.",
        },
        {
            "theme": "m24-t-product-vpn",
            "cta_text": "VPN",
            "title": "Mozilla VPN",
            "href": "/en-US/products/vpn/",
            "info": "Keep your location and online adventures private — stream like a local, anywhere.",
        },
        {
            "theme": "m24-t-product-monitor",
            "cta_text": "Monitor",
            "title": "Mozilla Monitor",
            "href": "/en-US/products/monitor/",
            "info": "Get a heads-up if your personal info is at risk and lock it down like a pro.",
        },
        {
            "theme": "m24-t-product-relay",
            "cta_text": "Relay",
            "title": "Firefox Relay",
            "href": f"https://relay.firefox.com/{PRODUCTS_UTM_PARAMS}",
            "info": "Mask your email and phone number so you only get the messages you want.",
        },
        {
            "theme": "m24-t-product-0din",
            "cta_text": "0DIN",
            "title": "0DIN",
            "href": f"https://0din.ai/{PRODUCTS_UTM_PARAMS}",
            "info": "Secure your AI by finding and fixing GenAI vulnerabilities before attackers do.",
        },
        {
            "theme": "m24-t-product-tabstack",
            "cta_text": "Tabstack",
            "title": "Tabstack",
            "href": f"https://tabstack.ai/{PRODUCTS_UTM_PARAMS}",
            "info": "Reliably automate web tasks with a simple developer-focused API.",
        },
    ]


def serve_products_test_page(minimal_site, rf, serving_method):  # noqa: F811
    test_page = get_products_test_page()
    request = rf.get(test_page.relative_url(minimal_site))
    response = getattr(test_page, serving_method)(request)
    assert response.status_code == 200
    return BeautifulSoup(response.content, "html.parser")


@pytest.mark.parametrize("serving_method", ("serve", "serve_preview"))
def test_products_block_renders(minimal_site, rf, serving_method):  # noqa: F811
    """ProductsBlock renders the products section once, with its intro heading and copy."""
    soup = serve_products_test_page(minimal_site, rf, serving_method)

    products = soup.find_all("div", class_="m24-c-products")
    assert len(products) == len(get_products_variants())

    section = products[0].find("section", class_="m24-c-content")
    assert section is not None

    intro = section.find("header", class_="m24-c-intro")
    heading = intro.find("h2", class_="m24-c-intro-title")
    assert heading is not None, "Products heading should be an h2"
    assert heading.get_text(strip=True) == "Love the internet again"
    assert intro.find("p").get_text(strip=True) == (
        "Break free from big tech — our products put you in control of a safer, more private internet experience."
    )


@pytest.mark.parametrize("serving_method", ("serve", "serve_preview"))
def test_products_block_launchpad_links(minimal_site, rf, serving_method):  # noqa: F811
    """Every product link has the expected theme, copy, href and analytics attributes."""
    soup = serve_products_test_page(minimal_site, rf, serving_method)

    launchpad = soup.find("ul", class_="m24-c-launchpad")
    items = launchpad.find_all("li", class_="m24-c-launchpad-item")
    expected_products = get_expected_products()
    assert len(items) == len(expected_products)

    for item, expected in zip(items, expected_products):
        link = item.find("a", class_="m24-c-launchpad-link")
        assert expected["theme"] in link["class"]
        assert link["href"] == expected["href"]
        assert link["data-cta-text"] == expected["cta_text"]
        assert link["data-cta-position"] == "product-list"
        title = link.find("strong", class_="m24-c-launchpad-title")
        assert title.get_text(strip=True) == f"{expected['title']}:"
        assert link.find("span", class_="m24-c-launchpad-info").get_text(strip=True) == expected["info"]


@pytest.mark.parametrize("serving_method", ("serve", "serve_preview"))
def test_products_block_explore_cta(minimal_site, rf, serving_method):  # noqa: F811
    """The section ends with an 'Explore our products' CTA to the products landing page."""
    soup = serve_products_test_page(minimal_site, rf, serving_method)

    cta = soup.find("div", class_="m24-c-products").find("p", class_="m24-c-section-cta").find("a", class_="m24-c-cta")
    assert cta["href"] == "/en-US/products/"
    assert cta["data-cta-text"] == "Explore our products"
    assert cta.get_text(strip=True) == "Explore our products"


@pytest.mark.parametrize("serving_method", ("serve", "serve_preview"))
def test_products_block_position_follows_stream_order(minimal_site, rf, serving_method):  # noqa: F811
    """Content blocks placed before ProductsBlock render between the hero and products."""
    soup = serve_products_test_page(minimal_site, rf, serving_method)

    main_children = soup.find("main").find_all(recursive=False)
    hero_index = next(i for i, el in enumerate(main_children) if el.find(class_="m24-c-flag"))
    showcase_index = next(i for i, el in enumerate(main_children) if el.find(class_="m24-c-showcase"))
    products_index = next(i for i, el in enumerate(main_children) if "m24-c-products" in el.get("class", []))

    assert hero_index < showcase_index < products_index


def test_homepage_without_products_block_has_no_products(minimal_site, rf):  # noqa: F811
    """The products section is no longer hard-coded in the HomePage template."""
    index_page = get_test_index_page()
    page = HomePage(
        title="No Products Test Page",
        slug="no-products-block-test",
        content=[get_showcase_variants(get_placeholder_image().id)[0]],
    )
    index_page.add_child(instance=page)
    page.save_revision().publish()

    response = page.serve(rf.get(page.relative_url(minimal_site)))
    soup = BeautifulSoup(response.content, "html.parser")

    assert soup.find(class_="m24-c-flag") is not None
    assert soup.find(class_="m24-c-showcase") is not None
    assert soup.find(class_="m24-c-products") is None
