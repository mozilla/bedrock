# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

from uuid import uuid4

from django.core.exceptions import ValidationError

import pytest
from bs4 import BeautifulSoup
from wagtail import blocks
from wagtail.rich_text import RichText

from bedrock.cms.tests.conftest import minimal_site  # noqa: F401, F811
from bedrock.mozorg import models
from bedrock.mozorg.blocks import common
from bedrock.mozorg.blocks.advertising import SectionHeaderBlock
from bedrock.mozorg.tests import factories

pytestmark = [
    pytest.mark.django_db,
]


@pytest.mark.parametrize("serving_method", ("serve", "serve_preview"))
def test_advertising_index_page(minimal_site, rf, serving_method):  # noqa
    root_page = minimal_site.root_page

    # Create a ContactBannerSnippet
    contact_banner = factories.ContactBannerSnippetFactory(
        heading="Contact Our Advertising Team",
        button_text="Contact Sales",
        button_link="https://example.com/contact-sales",
    )

    # Create a NitificationSnippet
    notification_snippet = factories.NotificationSnippetFactory(
        notification_text="<p>Follow Mozilla Ads to get the latest secure advertising trends.</p>",
        linkedin_link="https://www.linkedin.com/showcase/mozilla-ads/",
        bluesky_link="https://bsky.app/profile/mozilla_ads",
        instagram_link="https://www.instagram.com/mozilla_ads/",
        youtube_link="https://www.youtube.com/@mozilla_ads",
    )

    # Create the AdvertisingIndexPage with content blocks and contact banner
    advertising_page = factories.AdvertisingIndexPageFactory(
        parent=root_page,
        contact_banner=contact_banner,
        notification=notification_snippet,
        hero__0__advertising_hero_block=factories.AdvertisingHeroBlockFactory(
            heading_text="Test Hero Heading",
            primary_cta_text="Primary CTA",
            primary_cta_link=factories.LinkBlockFactory(
                link_to="custom_url",
                custom_url="https://example.com/primary",
            ),
            supporting_text="Test supporting text",
            secondary_cta_text="Secondary CTA",
            secondary_cta_link=factories.LinkBlockFactory(
                link_to="custom_url",
                custom_url="https://example.com/secondary",
            ),
        ),
        sections__0__section=factories.SectionBlockFactory(
            settings=factories.SectionSettingsFactory(anchor_id=""),
            header=factories.SectionHeaderBlockFactory(
                heading_text="Test Section Header",
                subheading_text=RichText("<p>Test subheading</p>"),
            ),
        ),
    )

    advertising_page.save()

    _relative_url = advertising_page.relative_url(minimal_site)
    assert _relative_url == "/en-US/advertising/"
    request = rf.get(_relative_url)

    resp = getattr(advertising_page, serving_method)(request)
    page_content = resp.text

    # Assert content from the hero block
    assert "Test Hero Heading" in page_content
    assert "Primary CTA" in page_content
    assert "Test supporting text" in page_content
    assert "Secondary CTA" in page_content

    # Assert content from the section header block
    assert "Test Section Header" in page_content
    assert "Test subheading" in page_content

    # Assert content from the contact banner snippet
    assert "Contact Our Advertising Team" in page_content
    assert "Contact Sales" in page_content
    assert "https://example.com/contact-sales" in page_content

    # Assert notification snippet text
    assert "Follow Mozilla Ads to get the latest secure advertising trends." in page_content


def test_section_header_block_requires_a_heading():
    block = SectionHeaderBlock()

    # All heading fields empty -> validation error (covers the RichText .source path)
    empty = block.to_python({"superheading_text": "", "heading_text": "", "subheading_text": ""})
    with pytest.raises(blocks.StructBlockValidationError):
        block.clean(empty)

    # A rich-text subheading alone is enough to pass
    with_subheading = block.to_python({"superheading_text": "", "heading_text": "", "subheading_text": "<p>Hi</p>"})
    block.clean(with_subheading)  # should not raise


@pytest.mark.parametrize("serving_method", ("serve", "serve_preview"))
def test_two_column_subpage(minimal_site, rf, serving_method):  # noqa
    root_page = minimal_site.root_page

    # Create an AdvertisingIndexPage as the parent
    advertising_page = factories.AdvertisingIndexPageFactory(
        parent=root_page,
    )
    advertising_page.save()

    # Build the second_column StreamBlock data for the AdvertisingTwoColumnSubpage
    list_item_heading_text = "Test List Item Heading"
    list_item_supporting_text = "Test list item supporting text"
    second_column_data = [
        (
            "list",
            {
                "list_items": [
                    {
                        "heading_text": list_item_heading_text,
                        "supporting_text": RichText(f"<p>{list_item_supporting_text}</p>"),
                    }
                ]
            },
        )
    ]

    # Create the AdvertisingTwoColumnSubpage with properly formatted StreamField data
    two_column_page = factories.AdvertisingTwoColumnSubpageFactory(
        parent=advertising_page,
        content=[
            (
                "two_column_block",
                {
                    "heading_text": "Test Heading",
                    "subheading": "Test Subheading",
                    "second_column": second_column_data,
                },
            )
        ],
    )

    two_column_page.save()

    _relative_url = two_column_page.relative_url(minimal_site)
    assert _relative_url == "/en-US/advertising/two-column-subpage/"
    request = rf.get(_relative_url)

    resp = getattr(two_column_page, serving_method)(request)
    page_content = resp.text

    # Assert page heading and subheading
    assert "Test Heading" in page_content
    assert "Test Subheading" in page_content

    # Assert content from the list item block
    assert list_item_heading_text in page_content
    assert list_item_supporting_text in page_content


@pytest.mark.parametrize("serving_method", ("serve", "serve_preview"))
def test_advertising_index_page_sub_navigation(minimal_site, rf, serving_method):  # noqa
    root_page = minimal_site.root_page

    # Create a simple page to link to
    linked_page = factories.AdvertisingTwoColumnSubpageFactory(
        parent=root_page,
        title="Test Linked Page",
        slug="linked-page",
    )
    linked_page.save()

    # Create the AdvertisingIndexPage with sub-navigation and content with section IDs
    advertising_page = factories.AdvertisingIndexPageFactory(
        parent=root_page,
        # Add section block with anchor ID for anchor link testing
        sections__0__section=factories.SectionBlockFactory(
            settings=factories.SectionSettingsFactory(anchor_id="test-section"),
            header=factories.SectionHeaderBlockFactory(
                heading_text="Test Section",
            ),
        ),
        # Custom URL link
        sub_navigation__0__link=factories.NavigationLinkBlockFactory(
            link_text="Custom URL Link",
            link=factories.LinkBlockFactory(
                link_to="custom_url",
                custom_url="https://example.com/custom",
            ),
        ),
        # Internal page link
        sub_navigation__1__link=factories.NavigationLinkBlockFactory(
            link_text="Internal Page Link",
            link=factories.LinkBlockFactory(
                link_to="page",
                page=linked_page,
                custom_url="",
                anchor="",
            ),
        ),
        # Anchor link
        sub_navigation__2__link=factories.NavigationLinkBlockFactory(
            link_text="Anchor Link",
            link=factories.LinkBlockFactory(
                link_to="anchor",
                anchor="test-section",
                custom_url="",
            ),
        ),
    )

    advertising_page.save()

    _relative_url = advertising_page.relative_url(minimal_site)
    assert _relative_url == "/en-US/advertising/"
    request = rf.get(_relative_url)

    resp = getattr(advertising_page, serving_method)(request)
    page_content = resp.text

    # Assert navigation link texts are present
    assert "Custom URL Link" in page_content
    assert "Internal Page Link" in page_content
    assert "Anchor Link" in page_content

    # Assert URLs are correctly resolved
    assert 'href="https://example.com/custom"' in page_content
    assert 'href="/en-US/linked-page/"' in page_content
    assert f'href="{advertising_page.url}#test-section"' in page_content


def test_advertising_index_page_duplicate_anchor_ids_in_settings(minimal_site):  # noqa
    """Test that duplicate anchor IDs in section settings raise ValidationError"""
    root_page = minimal_site.root_page

    # Build page without saving (use .build instead of create)
    advertising_page = factories.AdvertisingIndexPageFactory.build(
        parent=root_page,
        sections__0__section=factories.SectionBlockFactory(
            settings=factories.SectionSettingsFactory(anchor_id="duplicate-id"),
            header=factories.SectionHeaderBlockFactory(heading_text="Section 1"),
        ),
        sections__1__section=factories.SectionBlockFactory(
            settings=factories.SectionSettingsFactory(anchor_id="duplicate-id"),
            header=factories.SectionHeaderBlockFactory(heading_text="Section 2"),
        ),
    )

    # Should raise ValidationError on clean
    with pytest.raises(ValidationError) as exc_info:
        advertising_page.clean()

    assert "Duplicate anchor ID(s) found" in str(exc_info.value)
    assert "duplicate-id" in str(exc_info.value)


def test_advertising_index_page_duplicate_anchor_ids_across_hero_and_sections(
    minimal_site,  # noqa: F811
):
    """Test that duplicate anchor IDs between hero and sections raise ValidationError"""
    root_page = minimal_site.root_page

    # Build page without saving
    advertising_page = factories.AdvertisingIndexPageFactory.build(
        parent=root_page,
        hero__0__advertising_hero_block=factories.AdvertisingHeroBlockFactory(
            anchor_id="my-anchor",
            heading_text="Hero Section",
        ),
        sections__0__section=factories.SectionBlockFactory(
            settings=factories.SectionSettingsFactory(anchor_id="my-anchor"),
            header=factories.SectionHeaderBlockFactory(heading_text="Section 1"),
        ),
    )

    # Should raise ValidationError on clean
    with pytest.raises(ValidationError) as exc_info:
        advertising_page.clean()

    assert "Duplicate anchor ID(s) found" in str(exc_info.value)
    assert "my-anchor" in str(exc_info.value)


def test_advertising_index_page_duplicate_anchor_ids_in_section_header(minimal_site):  # noqa
    """Test that duplicate anchor IDs in section headers raise ValidationError"""
    root_page = minimal_site.root_page

    # Build page without saving
    advertising_page = factories.AdvertisingIndexPageFactory.build(
        parent=root_page,
        sections__0__section=factories.SectionBlockFactory(
            settings=factories.SectionSettingsFactory(anchor_id=""),
            header=factories.SectionHeaderBlockFactory(
                heading_text="Section 1",
                anchor_id="header-duplicate",
            ),
        ),
        sections__1__section=factories.SectionBlockFactory(
            settings=factories.SectionSettingsFactory(anchor_id=""),
            header=factories.SectionHeaderBlockFactory(
                heading_text="Section 2",
                anchor_id="header-duplicate",
            ),
        ),
    )

    # Should raise ValidationError on clean
    with pytest.raises(ValidationError) as exc_info:
        advertising_page.clean()

    assert "Duplicate anchor ID(s) found" in str(exc_info.value)
    assert "header-duplicate" in str(exc_info.value)


def test_advertising_index_page_invalid_navigation_anchor_reference(minimal_site):  # noqa
    """Test that navigation links referencing non-existent anchors raise ValidationError"""
    root_page = minimal_site.root_page

    # Build page without saving
    advertising_page = factories.AdvertisingIndexPageFactory.build(
        parent=root_page,
        sections__0__section=factories.SectionBlockFactory(
            settings=factories.SectionSettingsFactory(anchor_id="valid-section"),
            header=factories.SectionHeaderBlockFactory(heading_text="Valid Section"),
        ),
        sub_navigation__0__link=factories.NavigationLinkBlockFactory(
            link_text="Invalid Anchor Link",
            link=factories.LinkBlockFactory(
                link_to="anchor",
                anchor="non-existent-section",
                custom_url="",
            ),
        ),
    )

    # Should raise ValidationError on clean
    with pytest.raises(ValidationError) as exc_info:
        advertising_page.clean()

    assert "Navigation links reference unknown section(s)" in str(exc_info.value)
    assert "non-existent-section" in str(exc_info.value)


def test_advertising_index_page_valid_navigation_anchor_reference(minimal_site):  # noqa
    """Test that navigation links referencing valid anchors pass validation"""
    root_page = minimal_site.root_page

    # Create page with navigation link to valid anchor in section settings
    advertising_page = factories.AdvertisingIndexPageFactory(
        parent=root_page,
        sections__0__section=factories.SectionBlockFactory(
            settings=factories.SectionSettingsFactory(anchor_id="valid-section"),
            header=factories.SectionHeaderBlockFactory(heading_text="Valid Section"),
        ),
        sub_navigation__0__link=factories.NavigationLinkBlockFactory(
            link_text="Valid Anchor Link",
            link=factories.LinkBlockFactory(
                link_to="anchor",
                anchor="valid-section",
                custom_url="",
            ),
        ),
    )

    # Should save successfully (clean is called automatically)
    assert advertising_page.id is not None
    # Should not raise ValidationError
    advertising_page.clean()  # No exception expected


def test_advertising_index_page_valid_navigation_anchor_reference_in_header(
    minimal_site,  # noqa: F811
):
    """Test that navigation links can reference anchors in section headers"""
    root_page = minimal_site.root_page

    # Create page with navigation link to valid anchor in section header
    advertising_page = factories.AdvertisingIndexPageFactory(
        parent=root_page,
        sections__0__section=factories.SectionBlockFactory(
            settings=factories.SectionSettingsFactory(anchor_id=""),
            header=factories.SectionHeaderBlockFactory(
                heading_text="Header Section",
                anchor_id="header-anchor",
            ),
        ),
        sub_navigation__0__link=factories.NavigationLinkBlockFactory(
            link_text="Header Anchor Link",
            link=factories.LinkBlockFactory(
                link_to="anchor",
                anchor="header-anchor",
                custom_url="",
            ),
        ),
    )

    # Should save successfully (clean is called automatically)
    assert advertising_page.id is not None
    # Should not raise ValidationError
    advertising_page.clean()  # No exception expected


# AboutUsPage Tests


@pytest.mark.parametrize("serving_method", ("serve", "serve_preview"))
def test_about_us_page(minimal_site, rf, serving_method):  # noqa: F811
    root_page = minimal_site.root_page

    about_us_page = factories.AboutUsPageFactory(
        parent=root_page,
        content__0__showcase_gallery_block=factories.ShowcaseGalleryBlockFactory(
            heading="Working at Mozilla",
            body="Join a team that believes the internet is for everyone.",
            cta_text="See open roles",
            cta_link=factories.LinkBlockFactory(
                link_to="custom_url",
                custom_url="https://example.com/careers",
            ),
        ),
    )
    about_us_page.save()

    _relative_url = about_us_page.relative_url(minimal_site)
    assert _relative_url == "/en-US/about-us/"
    request = rf.get(_relative_url)

    resp = getattr(about_us_page, serving_method)(request)
    assert resp.status_code == 200
    page_content = resp.text
    assert "Working at Mozilla" in page_content
    assert "Join a team that believes the internet is for everyone." in page_content
    assert "See open roles" in page_content


def test_about_us_page_utm_parameters(minimal_site):  # noqa: F811
    root_page = minimal_site.root_page
    about_us_page = factories.AboutUsPageFactory(parent=root_page, slug="about")
    about_us_page.save()

    utm_params = about_us_page.get_utm_parameters()

    assert utm_params["utm_source"] == "www.mozilla.org"
    assert utm_params["utm_medium"] == "referral"
    assert utm_params["utm_campaign"] == "about"


def test_about_us_page_subpage_types():
    assert models.OrganizationLeadershipIndexPage in models.AboutUsPage.subpage_types


# FreeformPage Tests


@pytest.mark.parametrize("serving_method", ("serve", "serve_preview"))
def test_freeform_page(minimal_site, rf, serving_method):  # noqa: F811
    freeform_page = factories.FreeformPageFactory(
        parent=minimal_site.root_page,
        content__0__prose_block=factories.ProseBlockFactory(
            heading="A freeform heading",
            body=RichText("<p>Freeform body copy.</p>"),
        ),
        content__1__transition_block=factories.TransitionBlockFactory(),
    )
    freeform_page.save()

    _relative_url = freeform_page.relative_url(minimal_site)
    assert _relative_url == "/en-US/freeform-page/"

    resp = getattr(freeform_page, serving_method)(rf.get(_relative_url))
    assert resp.status_code == 200
    page_content = resp.text

    assert "A freeform heading" in page_content
    assert "m24-c-transition" in page_content

    # Blank canvas: none of the hardcoded HomePage / AboutUsPage chrome.
    assert "m24-c-flag" not in page_content  # home hero
    assert "m24-c-launchpad" not in page_content  # home products
    assert "m24-c-feature" not in page_content  # about manifesto


def test_freeform_page_promotes_first_block_heading_to_h1(minimal_site, rf):  # noqa: F811
    """The first block that renders a heading owns the page <h1>; later ones are <h2>."""
    freeform_page = factories.FreeformPageFactory(
        parent=minimal_site.root_page,
        content__0__transition_block=factories.TransitionBlockFactory(),
        content__1__prose_block=factories.ProseBlockFactory(heading="First heading"),
        content__2__showcase_block=factories.ShowcaseBlockFactory(heading="Second heading"),
    )
    freeform_page.save()

    resp = freeform_page.serve(rf.get(freeform_page.relative_url(minimal_site)))
    soup = BeautifulSoup(resp.text, "html.parser")

    h1s = soup.find_all("h1")
    assert len(h1s) == 1
    assert "First heading" in h1s[0].get_text()
    assert h1s[0]["class"] == ["m24-c-intro-title", "m24-t-lg"]

    showcase_heading = soup.find(class_="m24-c-showcase-heading")
    assert showcase_heading.name == "h2"
    assert "Second heading" in showcase_heading.get_text()

    assert not soup.find("h1", class_="visually-hidden")


@pytest.mark.parametrize(
    "content",
    (
        {
            "content__0__gallery_block": factories.GalleryBlockFactory(heading=""),
            "content__1__prose_block": factories.ProseBlockFactory(heading="Later heading"),
        },
        {},
    ),
    ids=("headingless-gallery-first", "empty"),
)
def test_freeform_page_falls_back_to_hidden_h1(minimal_site, rf, content):  # noqa: F811
    freeform_page = factories.FreeformPageFactory(parent=minimal_site.root_page, seo_title="Fallback title", **content)
    freeform_page.save()

    soup = BeautifulSoup(freeform_page.serve(rf.get(freeform_page.relative_url(minimal_site))).text, "html.parser")

    h1s = soup.find_all("h1")
    assert len(h1s) == 1
    assert h1s[0]["class"] == ["visually-hidden"]
    assert h1s[0].get_text() == "Fallback title"
    assert h1s[0] is soup.main.find(["h1", "h2", "h3", "h4"])


def test_home_and_about_block_heading_levels_are_unchanged(minimal_site, rf):  # noqa: F811
    """block_level is opt-in: pages that don't set it keep their historic levels."""
    about_page = factories.AboutUsPageFactory(
        parent=minimal_site.root_page,
        content__0__showcase_gallery_block=factories.ShowcaseGalleryBlockFactory(heading="About heading"),
    )
    about_page.save()

    soup = BeautifulSoup(about_page.serve(rf.get(about_page.relative_url(minimal_site))).text, "html.parser")

    assert soup.find(class_="m24-c-careers-title").name == "h2"


def test_freeform_page_offers_home_and_about_blocks_minus_retired_careers_block_plus_intro_and_pullquote():
    def block_names(model):
        return set(model._meta.get_field("content").stream_block.child_blocks)

    # products_block is homepage-only: it renders fixed homepage content.
    excluded = {"showcase_gallery_block", "products_block"}
    expected = (block_names(models.HomePage) | block_names(models.AboutUsPage)) - excluded | {"intro_block", "pullquote_block"}
    assert block_names(models.FreeformPage) == expected


def test_freeform_page_intro_heading_levels(minimal_site, rf):  # noqa: F811
    """An intro that leads the page owns the <h1>; an intro further down is an <h2>."""
    freeform_page = factories.FreeformPageFactory(
        parent=minimal_site.root_page,
        content__0__intro_block=factories.IntroBlockFactory(heading="Lead intro"),
        content__1__prose_block=factories.ProseBlockFactory(heading="Prose heading"),
        content__2__intro_block=factories.IntroBlockFactory(heading="Later intro"),
    )
    freeform_page.save()

    soup = BeautifulSoup(freeform_page.serve(rf.get(freeform_page.relative_url(minimal_site))).text, "html.parser")

    h1s = soup.find_all("h1")
    assert len(h1s) == 1
    assert h1s[0].get_text() == "Lead intro"
    assert h1s[0]["class"] == ["m24-c-intro-title"]
    assert not soup.find("h1", class_="visually-hidden")

    intro_headings = soup.find_all(class_="m24-c-intro-title")
    assert [h.name for h in intro_headings if h.get_text() == "Later intro"] == ["h2"]

    lead_section = soup.find(class_="m24-c-intro-section")
    assert lead_section is soup.main.find(True)


def test_freeform_page_renders_pullquote(minimal_site, rf):  # noqa: F811
    """A pullquote has no heading, so leading with one falls back to the hidden <h1>."""
    freeform_page = factories.FreeformPageFactory(
        parent=minimal_site.root_page,
        seo_title="Fallback title",
        content__0__pullquote_block=factories.PullquoteBlockFactory(quote=RichText("<p>A freeform pullquote.</p>"), author="Jane Doe"),
        content__1__prose_block=factories.ProseBlockFactory(heading="Later heading"),
    )
    freeform_page.save()

    soup = BeautifulSoup(freeform_page.serve(rf.get(freeform_page.relative_url(minimal_site))).text, "html.parser")

    pullquote = soup.find("figure", class_="m24-c-pullquote")
    assert pullquote is not None
    assert "A freeform pullquote." in pullquote.find("blockquote").get_text()
    assert pullquote.find(class_="m24-c-pullquote-author").get_text() == "Jane Doe"

    h1s = soup.find_all("h1")
    assert len(h1s) == 1
    assert h1s[0]["class"] == ["visually-hidden"]
    assert soup.find(class_="m24-c-intro-title").name == "h2"


def test_freeform_page_utm_parameters(minimal_site):  # noqa: F811
    freeform_page = factories.FreeformPageFactory(parent=minimal_site.root_page, slug="my-campaign")
    freeform_page.save()

    assert freeform_page.get_utm_parameters() == {
        "utm_source": "www.mozilla.org",
        "utm_medium": "referral",
        "utm_campaign": "my-campaign",
    }


@pytest.mark.parametrize("serving_method", ("serve", "serve_preview"))
def test_freeform_page_seo_fields(minimal_site, rf, serving_method):  # noqa: F811
    freeform_page = factories.FreeformPageFactory(
        parent=minimal_site.root_page,
        seo_title="Custom SEO Title",
        search_description="Custom search description.",
    )
    freeform_page.save()

    page_content = getattr(freeform_page, serving_method)(rf.get(freeform_page.relative_url(minimal_site))).text

    assert "<title>Custom SEO Title — Mozilla</title>" in page_content
    assert 'content="Custom search description."' in page_content


# ArticlePage Tests


def _article_soup(page, site, rf, serving_method="serve"):
    resp = getattr(page, serving_method)(rf.get(page.relative_url(site)))
    assert resp.status_code == 200
    return BeautifulSoup(resp.text, "html.parser")


@pytest.mark.parametrize("serving_method", ("serve", "serve_preview"))
def test_article_page(minimal_site, rf, serving_method):  # noqa: F811
    article_page = factories.ArticlePageFactory(
        parent=minimal_site.root_page,
        intro__0__intro_block=factories.IntroBlockFactory(heading="Article heading"),
        content__0__text=RichText("<h2>Section heading</h2><p>Body copy with a <a href='https://example.com/'>link</a>.</p>"),
        content__1__image_caption=factories.ImageCaptionBlockFactory(),
        content__2__pullquote_block=factories.PullquoteBlockFactory(),
        gallery__0__gallery_block=factories.GalleryBlockFactory(heading="Gallery heading"),
    )
    article_page.save()

    _relative_url = article_page.relative_url(minimal_site)
    assert _relative_url == "/en-US/article-page/"

    soup = _article_soup(article_page, minimal_site, rf, serving_method)

    assert "m24-article" in soup.body["class"]

    intro = soup.find(class_="m24-c-intro")
    article = soup.find(class_="m24-c-article")
    gallery = soup.find(class_="m24-c-gallery-container")
    assert intro and article and gallery

    # Sections render in a fixed order: intro, content, then gallery.
    sections = [el for el in soup.main.find_all(True) if el in (intro, article, gallery)]
    assert sections == [intro, article, gallery]
    assert gallery.find_parent(class_="m24-c-article") is None

    content_children = article.find_all(recursive=False)
    assert content_children[0]["class"] == ["m24-c-longform", "m24-c-rich-text"]
    assert content_children[0].find("h2").get_text() == "Section heading"
    assert content_children[0].find("a", href="https://example.com/") is not None
    assert content_children[1].find("figure", class_="m24-c-longform-figure") is not None
    assert content_children[2].find("figure", class_="m24-c-pullquote") is not None


def test_article_page_heading_levels(minimal_site, rf):  # noqa: F811
    """The intro owns the page's only <h1>."""
    article_page = factories.ArticlePageFactory(
        parent=minimal_site.root_page,
        intro__0__intro_block=factories.IntroBlockFactory(heading="Article heading"),
        content__0__text=RichText("<h2>Section heading</h2><h3>Sub-section heading</h3>"),
    )
    article_page.save()

    soup = _article_soup(article_page, minimal_site, rf)

    h1s = soup.find_all("h1")
    assert len(h1s) == 1
    assert h1s[0].get_text() == "Article heading"
    assert h1s[0]["class"] == ["m24-c-intro-title"]

    article = soup.find(class_="m24-c-article")
    assert article.find("h2").get_text() == "Section heading"
    assert article.find("h3").get_text() == "Sub-section heading"


@pytest.mark.parametrize("seo_title", ("", "Custom SEO Title"))
def test_article_page_without_intro_has_hidden_title_h1(minimal_site, rf, seo_title):  # noqa: F811
    """Without an intro, the page title (never the SEO title) is the page's only <h1>, visually hidden."""
    article_page = factories.ArticlePageFactory(
        parent=minimal_site.root_page,
        title="Article title",
        seo_title=seo_title,
        content__0__text=RichText("<h2>Section heading</h2><h3>Sub-section heading</h3>"),
    )
    article_page.save()

    soup = _article_soup(article_page, minimal_site, rf)

    h1s = soup.find_all("h1")
    assert len(h1s) == 1
    assert h1s[0].get_text() == "Article title"
    assert h1s[0]["class"] == ["visually-hidden"]
    assert h1s[0] is soup.main.find(["h1", "h2", "h3", "h4"])

    article = soup.find(class_="m24-c-article")
    assert article.find("h2").get_text() == "Section heading"
    assert article.find("h3").get_text() == "Sub-section heading"


@pytest.mark.parametrize("with_intro", (True, False))
@pytest.mark.parametrize("gallery_heading", ("Gallery heading", ""))
def test_article_page_heading_hierarchy(minimal_site, rf, with_intro, gallery_heading):  # noqa: F811
    """The page has one <h1>, first, and every heading after it steps down at most one level."""
    page_kwargs = {
        "parent": minimal_site.root_page,
        "content__0__text": RichText("<h2>Section heading</h2><h3>Sub-section heading</h3>"),
        "content__1__image_caption": factories.ImageCaptionBlockFactory(),
        "gallery__0__gallery_block": factories.GalleryBlockFactory(heading=gallery_heading, tiles__0__heading="Tile heading"),
    }
    if with_intro:
        page_kwargs["intro__0__intro_block"] = factories.IntroBlockFactory(heading="Article heading")
    article_page = factories.ArticlePageFactory(**page_kwargs)
    article_page.save()

    soup = _article_soup(article_page, minimal_site, rf)

    levels = [int(h.name[1]) for h in soup.main.find_all(["h1", "h2", "h3", "h4", "h5", "h6"])]
    assert levels[0] == 1
    assert levels.count(1) == 1
    for previous, current in zip(levels, levels[1:]):
        assert current <= previous + 1, f"Heading levels skip from h{previous} to h{current}: {levels}"

    tile_heading = soup.find(class_="m24-c-gallery-tile-heading")
    assert tile_heading.name == ("h3" if gallery_heading else "h2")


def test_article_page_without_content_or_gallery(minimal_site, rf):  # noqa: F811
    article_page = factories.ArticlePageFactory(parent=minimal_site.root_page)
    article_page.save()

    soup = _article_soup(article_page, minimal_site, rf)

    assert soup.find("h1", class_="visually-hidden") is not None
    assert soup.find(class_="m24-c-article") is None
    assert soup.find(class_="m24-c-gallery-container") is None


def test_article_page_gallery_heading_is_h2(minimal_site, rf):  # noqa: F811
    article_page = factories.ArticlePageFactory(
        parent=minimal_site.root_page,
        gallery__0__gallery_block=factories.GalleryBlockFactory(heading="Gallery heading"),
    )
    article_page.save()

    soup = _article_soup(article_page, minimal_site, rf)

    gallery_heading = soup.find(string="Gallery heading").parent
    assert gallery_heading.name == "h2"
    assert len(soup.find_all("h1")) == 1


def test_article_page_allows_at_most_one_gallery():
    stream_block = models.ArticlePage._meta.get_field("gallery").stream_block
    # A gallery needs at least one tile; the tile's CTA is cleared so it doesn't need a link.
    gallery_value = factories.GalleryBlockFactory(tiles__0__cta_text="", tiles__0__cta_link__link_to="")
    gallery = {"type": "gallery_block", "value": common.GalleryBlock().get_prep_value(gallery_value)}

    stream_block.clean(stream_block.to_python([]))  # should not raise
    stream_block.clean(stream_block.to_python([gallery]))  # should not raise

    with pytest.raises(ValidationError):
        stream_block.clean(stream_block.to_python([gallery, gallery]))


def test_article_page_content_block_types():
    content_blocks = set(models.ArticlePage._meta.get_field("content").stream_block.child_blocks)
    assert content_blocks == {"text", "image_caption", "pullquote_block"}


def test_article_page_rich_text_excludes_embedded_images():
    text_block = models.ArticlePage._meta.get_field("content").stream_block.child_blocks["text"]
    assert "image" not in text_block.features
    assert {"h2", "h3", "lede", "link", "ol", "ul", "blockquote"} <= set(text_block.features)


def test_article_text_and_prose_body_share_rich_text_features():
    text_block = models.ArticlePage._meta.get_field("content").stream_block.child_blocks["text"]
    prose_body = common.ProseBlock().child_blocks["body"]

    assert text_block.features == ["h2", "h3", *common.RICHTEXT_BODY_FEATURES]
    assert prose_body.features == common.RICHTEXT_BODY_FEATURES
    assert not {"h2", "h3", "h4"} & set(prose_body.features)


def test_prose_body_renders_shared_rich_text(minimal_site, rf):  # noqa: F811
    freeform_page = factories.FreeformPageFactory(
        parent=minimal_site.root_page,
        content__0__prose_block=factories.ProseBlockFactory(
            heading="Prose heading",
            body=RichText('<p class="m24-u-lede">Lede copy.</p><ul><li>An item</li></ul><p><a href="https://example.com/">A link</a></p>'),
        ),
    )
    freeform_page.save()

    soup = BeautifulSoup(freeform_page.serve(rf.get(freeform_page.relative_url(minimal_site))).text, "html.parser")

    body = soup.find(class_="m24-c-prose-body")
    assert body["class"] == ["m24-c-prose-body", "m24-c-rich-text"]
    assert body.find("p", class_="m24-u-lede").get_text() == "Lede copy."
    assert body.find("ul").find("li").get_text() == "An item"
    assert body.find("a", href="https://example.com/") is not None


def test_article_page_renders_lede_paragraph(minimal_site, rf):  # noqa: F811
    article_page = factories.ArticlePageFactory(
        parent=minimal_site.root_page,
        content__0__text=RichText('<h2>Section heading</h2><p class="m24-u-lede">Lede copy.</p><p>Body copy.</p>'),
    )
    article_page.save()

    soup = _article_soup(article_page, minimal_site, rf)

    lede = soup.find("p", class_="m24-u-lede")
    assert lede.get_text() == "Lede copy."
    assert lede.find_parent(class_="m24-c-rich-text") is not None


def _intro_data(heading="Heading"):
    return {"type": "intro_block", "value": {"settings": {"background_color": ""}, "heading": heading, "body": ""}}


def test_article_page_allows_at_most_one_intro():
    stream_block = models.ArticlePage._meta.get_field("intro").stream_block

    stream_block.clean(stream_block.to_python([]))  # should not raise
    stream_block.clean(stream_block.to_python([_intro_data()]))  # should not raise

    with pytest.raises(ValidationError):
        stream_block.clean(stream_block.to_python([_intro_data("One"), _intro_data("Two")]))


def test_article_page_escapes_plain_text_fields(minimal_site, rf):  # noqa: F811
    payload = '<script>alert("x")</script>'
    article_page = factories.ArticlePageFactory(
        parent=minimal_site.root_page,
        intro__0__intro_block=factories.IntroBlockFactory(heading=payload),
        content__0__pullquote_block=factories.PullquoteBlockFactory(
            author=payload,
            citation=RichText("<p><i>Publication</i> &lt;script&gt;alert(1)&lt;/script&gt;</p>"),
        ),
        content__1__image_caption=factories.ImageCaptionBlockFactory(
            image__image_alt=payload,
            caption=RichText("<p><em>Formatted</em> &lt;img src=x onerror=alert(1)&gt;</p>"),
        ),
    )
    article_page.save()

    html = article_page.serve(rf.get(article_page.relative_url(minimal_site))).text
    soup = BeautifulSoup(html, "html.parser")

    assert soup.main.find("script") is None
    assert soup.find(class_="m24-c-intro-title").get_text() == payload
    assert soup.find(class_="m24-c-pullquote-author").get_text() == payload
    assert soup.find("img", class_="m24-c-longform-figure-image")["alt"] == payload

    citation = soup.find(class_="m24-c-pullquote-citation")
    assert citation.find("i").get_text() == "Publication"
    assert "<script>alert(1)</script>" in citation.get_text()

    # Allowed rich text formatting renders, but HTML typed as text stays inert.
    caption = soup.find("figcaption", class_="m24-c-longform-figure-text")
    assert caption.find("em").get_text() == "Formatted"
    assert caption.find("img") is None
    assert "<img src=x onerror=alert(1)>" in caption.get_text()


def test_article_page_utm_parameters(minimal_site):  # noqa: F811
    article_page = factories.ArticlePageFactory(parent=minimal_site.root_page, slug="my-article")
    article_page.save()

    assert article_page.get_utm_parameters() == {
        "utm_source": "www.mozilla.org",
        "utm_medium": "referral",
        "utm_campaign": "my-article",
    }


@pytest.mark.parametrize("serving_method", ("serve", "serve_preview"))
def test_article_page_seo_fields(minimal_site, rf, serving_method):  # noqa: F811
    article_page = factories.ArticlePageFactory(
        parent=minimal_site.root_page,
        seo_title="Custom SEO Title",
        search_description="Custom search description.",
    )
    article_page.save()

    page_content = getattr(article_page, serving_method)(rf.get(article_page.relative_url(minimal_site))).text

    assert "<title>Custom SEO Title — Mozilla</title>" in page_content
    assert 'content="Custom search description."' in page_content


def test_notification_snippet_analytics_id_auto_generated():
    """analytics_id is populated automatically on first save."""
    snippet = factories.NotificationSnippetFactory(analytics_id="")
    assert snippet.analytics_id != ""
    assert len(snippet.analytics_id) == 36  # UUID v4 string length


def test_notification_snippet_analytics_id_not_overwritten():
    """An existing analytics_id is not replaced on subsequent saves."""
    original_uuid = str(uuid4())
    snippet = factories.NotificationSnippetFactory(analytics_id=original_uuid)
    snippet.notification_text = "<p>Updated</p>"
    snippet.save()
    assert snippet.analytics_id == original_uuid


# LeadershipProfileSnippet tests


def test_leadership_profile_snippet_str():
    snippet = factories.LeadershipProfileSnippetFactory(name="Jane Doe")
    assert str(snippet) == "Jane Doe"


# OrganizationLeadershipIndexPage / OrganizationLeadershipSubpage tests


def test_organization_leadership_page_subpage_types():
    assert models.OrganizationLeadershipIndexPage in models.AboutUsPage.subpage_types


@pytest.mark.parametrize("serving_method", ("serve", "serve_preview"))
def test_organization_leadership_index_page(minimal_site, rf, serving_method):  # noqa: F811
    root_page = minimal_site.root_page

    snippet = factories.LeadershipProfileSnippetFactory(
        name="Test Executive",
        press_photos_link="https://example.com/exec-photos.zip",
    )

    index_page = factories.OrganizationLeadershipIndexPageFactory(
        parent=root_page,
        exec_heading="Executive Leadership",
        exec_description="<p>Our executive team.</p>",
        exec_leaders=[("leadership_profile", {"profile": snippet, "job_title": "Chief Executive Officer"})],
        sub_pages_link_heading="Our Organizations",
    )
    index_page.save()

    _relative_url = index_page.relative_url(minimal_site)
    assert _relative_url == "/en-US/organization-leadership/"
    request = rf.get(_relative_url)

    resp = getattr(index_page, serving_method)(request)
    assert resp.status_code == 200
    page_content = resp.text

    assert "Executive Leadership" in page_content
    assert "Our executive team." in page_content
    assert "Test Executive" in page_content
    assert "Chief Executive Officer" in page_content


@pytest.mark.parametrize("serving_method", ("serve", "serve_preview"))
def test_organization_leadership_index_page_shows_child_pages(minimal_site, rf, serving_method):  # noqa: F811
    root_page = minimal_site.root_page

    snippet = factories.LeadershipProfileSnippetFactory(name="Test Person")

    index_page = factories.OrganizationLeadershipIndexPageFactory(
        parent=root_page,
        sub_pages_link_heading="Our Organizations",
        sub_pages_link_description="Learn about the organizations that make up Mozilla.",
    )
    index_page.save()

    subpage = factories.OrganizationLeadershipSubpageFactory(
        parent=index_page,
        title="Test Suborganization",
        leadership_groups=[
            (
                "group",
                {
                    "title": "Test Group",
                    "description": "Test group description.",
                    "leaders": [{"profile": snippet, "job_title": "Test Role"}],
                },
            )
        ],
    )
    subpage.save()

    _relative_url = index_page.relative_url(minimal_site)
    request = rf.get(_relative_url)

    resp = getattr(index_page, serving_method)(request)
    assert resp.status_code == 200
    page_content = resp.text

    assert "Test Suborganization" in page_content
    assert "Our Organizations" in page_content
    assert "Learn about the organizations that make up Mozilla." in page_content


@pytest.mark.parametrize("serving_method", ("serve", "serve_preview"))
def test_organization_leadership_index_page_description_hidden_without_heading(minimal_site, rf, serving_method):  # noqa: F811
    root_page = minimal_site.root_page

    index_page = factories.OrganizationLeadershipIndexPageFactory(
        parent=root_page,
        sub_pages_link_heading="",
        sub_pages_link_description="This description should not appear.",
    )
    index_page.save()

    factories.OrganizationLeadershipSubpageFactory(parent=index_page).save()

    _relative_url = index_page.relative_url(minimal_site)
    request = rf.get(_relative_url)

    resp = getattr(index_page, serving_method)(request)
    assert resp.status_code == 200
    assert "This description should not appear." not in resp.text


@pytest.mark.parametrize("serving_method", ("serve", "serve_preview"))
def test_organization_leadership_index_page_exec_closing(minimal_site, rf, serving_method):  # noqa: F811
    root_page = minimal_site.root_page

    index_page = factories.OrganizationLeadershipIndexPageFactory(
        parent=root_page,
        exec_closing="<p>Thank you for your continued support.</p>",
    )
    index_page.save()

    _relative_url = index_page.relative_url(minimal_site)
    request = rf.get(_relative_url)

    resp = getattr(index_page, serving_method)(request)
    assert resp.status_code == 200
    page_content = resp.text
    assert "Thank you for your continued support." in page_content
    assert "c-group-closing" in page_content


@pytest.mark.parametrize("serving_method", ("serve", "serve_preview"))
def test_organization_leadership_index_page_exec_closing_hidden_when_blank(minimal_site, rf, serving_method):  # noqa: F811
    root_page = minimal_site.root_page

    index_page = factories.OrganizationLeadershipIndexPageFactory(
        parent=root_page,
        exec_closing="",
    )
    index_page.save()

    _relative_url = index_page.relative_url(minimal_site)
    request = rf.get(_relative_url)

    resp = getattr(index_page, serving_method)(request)
    assert resp.status_code == 200
    assert "c-group-closing" not in resp.text


@pytest.mark.parametrize("serving_method", ("serve", "serve_preview"))
def test_organization_leadership_subpage(minimal_site, rf, serving_method):  # noqa: F811
    root_page = minimal_site.root_page

    snippet = factories.LeadershipProfileSnippetFactory(
        name="Test Leader",
        press_photos_link="https://example.com/leader-photos.zip",
    )

    index_page = factories.OrganizationLeadershipIndexPageFactory(parent=root_page)
    index_page.save()

    subpage = factories.OrganizationLeadershipSubpageFactory(
        parent=index_page,
        description="Test organization description.",
        leadership_groups=[
            (
                "group",
                {
                    "title": "Senior Leadership",
                    "description": "Our senior leadership team.",
                    "leaders": [{"profile": snippet, "job_title": "Vice President"}],
                },
            )
        ],
    )
    subpage.save()

    _relative_url = subpage.relative_url(minimal_site)
    assert _relative_url == "/en-US/organization-leadership/org-subpage/"
    request = rf.get(_relative_url)

    resp = getattr(subpage, serving_method)(request)
    assert resp.status_code == 200
    page_content = resp.text

    assert "Test organization description." in page_content
    assert "Senior Leadership" in page_content
    assert "Our senior leadership team." in page_content
    assert "Test Leader" in page_content
    assert "Vice President" in page_content


@pytest.mark.parametrize("serving_method", ("serve", "serve_preview"))
def test_organization_leadership_subpage_group_closing(minimal_site, rf, serving_method):  # noqa: F811
    root_page = minimal_site.root_page

    snippet = factories.LeadershipProfileSnippetFactory(name="Test Leader")

    index_page = factories.OrganizationLeadershipIndexPageFactory(parent=root_page)
    index_page.save()

    subpage = factories.OrganizationLeadershipSubpageFactory(
        parent=index_page,
        leadership_groups=[
            (
                "group",
                {
                    "title": "Senior Leadership",
                    "description": "Our senior leadership team.",
                    "leaders": [{"profile": snippet, "job_title": "Vice President"}],
                    "closing": "<p>Thank you for your dedication.</p>",
                },
            )
        ],
    )
    subpage.save()

    _relative_url = subpage.relative_url(minimal_site)
    request = rf.get(_relative_url)

    resp = getattr(subpage, serving_method)(request)
    assert resp.status_code == 200
    page_content = resp.text
    assert "Thank you for your dedication." in page_content
    assert "c-group-closing" in page_content


@pytest.mark.parametrize("serving_method", ("serve", "serve_preview"))
def test_organization_leadership_subpage_group_closing_hidden_when_blank(minimal_site, rf, serving_method):  # noqa: F811
    root_page = minimal_site.root_page

    snippet = factories.LeadershipProfileSnippetFactory(name="Test Leader")

    index_page = factories.OrganizationLeadershipIndexPageFactory(parent=root_page)
    index_page.save()

    subpage = factories.OrganizationLeadershipSubpageFactory(
        parent=index_page,
        leadership_groups=[
            (
                "group",
                {
                    "title": "Senior Leadership",
                    "leaders": [{"profile": snippet, "job_title": "Vice President"}],
                },
            )
        ],
    )
    subpage.save()

    _relative_url = subpage.relative_url(minimal_site)
    request = rf.get(_relative_url)

    resp = getattr(subpage, serving_method)(request)
    assert resp.status_code == 200
    assert "c-group-closing" not in resp.text
