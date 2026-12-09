# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Rendering tests for the donate, showcase and showcase gallery blocks, which only read their test pages."""

from django.test import RequestFactory, TestCase

from bs4 import BeautifulSoup

from bedrock.cms.tests.site_setup import create_minimal_site
from bedrock.mozorg.fixtures.base_fixtures import get_placeholder_image
from bedrock.mozorg.fixtures.donate_fixtures import get_donate_test_page, get_donate_variants
from bedrock.mozorg.fixtures.showcase_fixtures import get_showcase_test_page, get_showcase_variants
from bedrock.mozorg.fixtures.showcase_gallery_fixtures import get_showcase_gallery_test_page, get_showcase_gallery_variants
from bedrock.mozorg.tests.test_blocks import (
    assert_donate_block_attributes,
    assert_donate_block_content,
    assert_donate_block_structure,
    assert_showcase_block_attributes,
    assert_showcase_block_content,
    assert_showcase_block_structure,
    assert_showcase_gallery_block_attributes,
    assert_showcase_gallery_block_content,
    assert_showcase_gallery_block_structure,
)

SERVING_METHODS = ("serve", "serve_preview")


def assert_new_window_cta(soup, variants):
    new_window_variant = next(v for v in variants if v["value"]["cta_link"].get("new_window"))
    expected_cta_text = new_window_variant["value"]["cta_text"]

    # Find the link by its CTA text (href may have UTM parameters appended)
    cta_links = soup.find_all("a", class_="m24-c-cta")
    cta_link = next((link for link in cta_links if expected_cta_text in link.get_text()), None)
    assert cta_link is not None, f"CTA link with text '{expected_cta_text}' not found"

    assert cta_link.get("target") == "_blank", "Expected target='_blank'"
    assert "noopener" in cta_link.get("rel", []), "Expected 'noopener' in rel"
    assert "external" in cta_link.get("rel", []), "Expected 'external' in rel"


# The image, the three test pages and their image renditions are built once for the class, and
# each test only renders and reads them.
class SharedBlockPageTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.site = create_minimal_site(hostname="testserver")
        cls.placeholder_image = get_placeholder_image()
        cls.donate_page = get_donate_test_page()
        cls.showcase_page = get_showcase_test_page()
        cls.showcase_gallery_page = get_showcase_gallery_test_page()

        for page in (cls.donate_page, cls.showcase_page, cls.showcase_gallery_page):
            page.serve(RequestFactory().get(page.relative_url(cls.site)))

    def render(self, page, serving_method):
        request = RequestFactory().get(page.relative_url(self.site))
        return getattr(page, serving_method)(request)

    def soup(self, page, serving_method):
        return BeautifulSoup(self.render(page, serving_method).content, "html.parser")

    # DonateBlock

    def test_donate_block_renders(self):
        variants = get_donate_variants(self.placeholder_image.id)
        for serving_method in SERVING_METHODS:
            with self.subTest(serving_method=serving_method):
                response = self.render(self.donate_page, serving_method)
                assert response.status_code == 200

                soup = BeautifulSoup(response.content, "html.parser")
                donate_divs = soup.find_all("div", class_="m24-c-donate")
                assert len(donate_divs) == len(variants), f"Expected {len(variants)} donate blocks, found {len(donate_divs)}"

                for donate_div in donate_divs:
                    assert_donate_block_structure(donate_div)

    def test_donate_block_content(self):
        variants = get_donate_variants(self.placeholder_image.id)
        for serving_method in SERVING_METHODS:
            with self.subTest(serving_method=serving_method):
                donate_divs = self.soup(self.donate_page, serving_method).find_all("div", class_="m24-c-donate")
                for index, variant in enumerate(variants):
                    assert_donate_block_content(donate_divs[index], variant)

    def test_donate_block_wrapper_attributes(self):
        variants = get_donate_variants(self.placeholder_image.id)
        for serving_method in SERVING_METHODS:
            with self.subTest(serving_method=serving_method):
                soup = self.soup(self.donate_page, serving_method)
                for index, variant in enumerate(variants):
                    wrapper_class = variant["value"]["settings"]["background_color"] or "m24-t-gray"
                    wrapper = soup.find("div", class_=wrapper_class)
                    assert wrapper is not None, f"Wrapper with class '{wrapper_class}' not found for variant {index}"

                    assert_donate_block_attributes(wrapper, variant)

    def test_donate_block_new_window(self):
        variants = get_donate_variants(self.placeholder_image.id)
        for serving_method in SERVING_METHODS:
            with self.subTest(serving_method=serving_method):
                assert_new_window_cta(self.soup(self.donate_page, serving_method), variants)

    # ShowcaseBlock

    def test_showcase_block_renders(self):
        variants = get_showcase_variants(self.placeholder_image.id)
        for serving_method in SERVING_METHODS:
            with self.subTest(serving_method=serving_method):
                response = self.render(self.showcase_page, serving_method)
                assert response.status_code == 200

                soup = BeautifulSoup(response.content, "html.parser")
                # m24-c-content wrappers are unique to showcase blocks in the template
                content_wrappers = soup.find_all("div", class_="m24-c-content")
                showcase_blocks = [wrapper.parent for wrapper in content_wrappers]
                assert len(showcase_blocks) == len(variants), f"Expected {len(variants)} showcase blocks, found {len(showcase_blocks)}"

                for showcase_block, variant in zip(showcase_blocks, variants):
                    assert_showcase_block_structure(showcase_block, variant)

    def test_showcase_block_content(self):
        variants = get_showcase_variants(self.placeholder_image.id)
        for serving_method in SERVING_METHODS:
            with self.subTest(serving_method=serving_method):
                titles = self.soup(self.showcase_page, serving_method).find_all(class_="m24-c-showcase-heading")
                assert len(titles) == len(variants), f"Expected {len(variants)} showcase titles, found {len(titles)}"

                for index, variant in enumerate(variants):
                    showcase_block = titles[index].find_parent(class_="m24-c-content").parent
                    assert_showcase_block_content(showcase_block, variant)

    def test_showcase_block_wrapper_attributes(self):
        variants = get_showcase_variants(self.placeholder_image.id)
        for serving_method in SERVING_METHODS:
            with self.subTest(serving_method=serving_method):
                titles = self.soup(self.showcase_page, serving_method).find_all(class_="m24-c-showcase-heading")
                for index, variant in enumerate(variants):
                    wrapper = titles[index].find_parent(class_="m24-c-content").parent
                    assert_showcase_block_attributes(wrapper, variant)

    def test_showcase_block_new_window(self):
        variants = get_showcase_variants(self.placeholder_image.id)
        for serving_method in SERVING_METHODS:
            with self.subTest(serving_method=serving_method):
                assert_new_window_cta(self.soup(self.showcase_page, serving_method), variants)

    # ShowcaseGalleryBlock

    def test_showcase_gallery_block_renders(self):
        variants = get_showcase_gallery_variants(self.placeholder_image.id)
        for serving_method in SERVING_METHODS:
            with self.subTest(serving_method=serving_method):
                response = self.render(self.showcase_gallery_page, serving_method)
                assert response.status_code == 200

                soup = BeautifulSoup(response.content, "html.parser")
                careers_divs = soup.find_all("div", class_="m24-c-careers")
                assert len(careers_divs) == len(variants), f"Expected {len(variants)} showcase gallery blocks, found {len(careers_divs)}"

                for careers_div in careers_divs:
                    assert_showcase_gallery_block_structure(careers_div)

    def test_showcase_gallery_block_content(self):
        variants = get_showcase_gallery_variants(self.placeholder_image.id)
        for serving_method in SERVING_METHODS:
            with self.subTest(serving_method=serving_method):
                careers_divs = self.soup(self.showcase_gallery_page, serving_method).find_all("div", class_="m24-c-careers")
                for index, variant in enumerate(variants):
                    assert_showcase_gallery_block_content(careers_divs[index], variant)

    def test_showcase_gallery_block_attributes(self):
        variants = get_showcase_gallery_variants(self.placeholder_image.id)
        for serving_method in SERVING_METHODS:
            with self.subTest(serving_method=serving_method):
                careers_divs = self.soup(self.showcase_gallery_page, serving_method).find_all("div", class_="m24-c-careers")
                for index, variant in enumerate(variants):
                    assert_showcase_gallery_block_attributes(careers_divs[index], variant)

    def test_showcase_gallery_block_new_window(self):
        variants = get_showcase_gallery_variants(self.placeholder_image.id)
        for serving_method in SERVING_METHODS:
            with self.subTest(serving_method=serving_method):
                assert_new_window_cta(self.soup(self.showcase_gallery_page, serving_method), variants)
