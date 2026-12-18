# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

import os
from unittest.mock import ANY, call, patch

from django.core.exceptions import ImproperlyConfigured
from django.http import HttpResponse
from django.test import TestCase
from django.test.client import RequestFactory
from django.test.utils import override_settings

import pytest
from django_jinja.backend import Jinja2
from markus.testing import MetricsMock

from bedrock.base.i18n import get_best_language, split_path_and_normalize_language
from lib import l10n_utils

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "test_files")
TEMPLATE_DIRS = (os.path.join(ROOT, "templates"),)
jinja_env = Jinja2.get_default()


@patch.object(jinja_env.env.loader, "searchpath", TEMPLATE_DIRS)
@override_settings(
    ROOT=ROOT,
    DEV=False,
    ROOT_URLCONF="lib.l10n_utils.tests.test_files.urls",
)
class TestRender(TestCase):
    def _test(self, path, template, locale, accept_lang, status, destination=None, active_locales=None, add_active_locales=None):
        request = RequestFactory().get(path)
        if accept_lang:
            request.META["HTTP_ACCEPT_LANGUAGE"] = accept_lang

        locale_from_path, _subpath, _lang_code_changed = split_path_and_normalize_language(request.path)
        assert not _lang_code_changed, "Did not expect lang code to change"

        request.locale = locale_from_path or get_best_language(accept_lang)

        ctx = {}
        if active_locales:
            ctx["active_locales"] = active_locales

        if add_active_locales:
            ctx["add_active_locales"] = add_active_locales

        with MetricsMock() as mm:
            response = l10n_utils.render(request, template, ctx)

            if status == 302:
                self.assertEqual(response.status_code, 302)
                self.assertEqual(response["Location"], destination)
                self.assertEqual(response["Vary"], "Accept-Language")
                mm.assert_incr_once("locale.redirect", tags=[f"from_locale:{locale_from_path or 'none'}", f"to_locale:{destination.split('/')[1]}"])

            elif status == 404:
                self.assertEqual(response.status_code, 404)
                mm.assert_not_incr("locale.redirect")
            else:
                self.assertEqual(response.status_code, 200)
                mm.assert_not_incr("locale.redirect")
                if path == "/":
                    self.assertEqual(response["Vary"], "Accept-Language")

    def test_no_accept_language_header(self):
        template = "firefox/new.html"
        locales = ["en-US", "en-GB", "fr", "es-ES"]

        # Test no accept language header and locale-less root path returns 200.
        # This is a special case where we render the 404-locale.html template at /
        self._test("/", template, "", "", 200, active_locales=locales)

        # Test no accept language header and locale-less path returns 302.
        self._test("/firefox/new/", template, "", "", 302, "/en-US/firefox/new/", active_locales=locales)

        # Test that a locale+path and no accept language header returns 200 as long as the locales are supported.
        self._test("/en-US", template, "", "", 302, "/en-US/", active_locales=locales)
        self._test("/en-US/", template, "", "", 200, active_locales=locales)
        self._test("/en-US/firefox/new/", template, "", "", 200, active_locales=locales)
        self._test("/en-GB/firefox/new/", template, "", "", 200, active_locales=locales)
        self._test("/fr/firefox/new/", template, "", "", 200, active_locales=locales)
        self._test("/es-ES/firefox/new/", template, "", "", 200, active_locales=locales)
        self._test("/de/firefox/new/", template, "", "", 302, "/en-US/firefox/new/", active_locales=locales)

        # Test that a path in the `SUPPORTED_NONLOCALES` doesn't 404.
        self._test("/credits/", template, "", "", 200, active_locales=locales)
        self._test("/robots.txt", template, "", "", 200, active_locales=locales)
        self._test("/all-urls-global.xml", template, "", "", 200, active_locales=locales)

        # Test that a path in the `SUPPORTED_LOCALE_IGNORE` works both with and without locale in the path.
        self._test("/all-urls.xml", template, "", "", 200, active_locales=locales)
        self._test("/en-US/all-urls.xml", template, "", "", 200, active_locales=locales)
        self._test("/fr/all-urls.xml", template, "", "", 200, active_locales=locales)

    def test_with_accept_language_header(self):
        template = "firefox/new.html"
        locales = ["en-US", "en-GB", "fr", "es-ES"]

        # Test with accept language header and locale-less root path returns 302.
        self._test("/", template, "", "en-us", 302, "/en-US/", active_locales=locales)
        # Test with accept language header of unsupported locale and locale-less root path returns 302.
        self._test("/", template, "", "ach", 302, "/en-US/", active_locales=locales)
        # Test with accept language header and locale-less path returns 302.
        self._test("/firefox/new/", template, "", "en-us", 302, "/en-US/firefox/new/", active_locales=locales)
        # Test with accept language header of unsupported locale and locale-less path returns 302.
        self._test("/firefox/new/", template, "", "ach", 302, "/en-US/firefox/new/", active_locales=locales)

    def test_firefox(self):
        path = "/firefox/new/"
        template = "firefox/new.html"
        locales = ["en-US", "en-GB", "fr", "es-ES"]

        # No locale changes needed when we're given a valid locale
        self._test(path, template, "en-US", "en-us,en;q=0.5", 302, "/en-US/firefox/new/", active_locales=locales)

        # en-GB is activated on /firefox/new/
        self._test(path, template, "en-GB", "en-gb,en;q=0.5", 302, "/en-GB/firefox/new/", active_locales=locales)

        # fr-FR should be treated as fr
        self._test(path, template, "fr-FR", "fr-fr", 302, "/fr/firefox/new/", active_locales=locales)

        # Should fallback to the user's second preferred language
        self._test(path, template, "zu", "zu,fr;q=0.7,en;q=0.3", 302, "/fr/firefox/new/", active_locales=locales)

        # Should fallback to one of the site's fallback languages
        self._test(path, template, "es-CL", "es-CL,es;q=0.7,en;q=0.3", 302, "/es-ES/firefox/new/", active_locales=locales)

        # Should use the user's base language (en-CA -> en) if no exact matches
        self._test(path, template, "en-CA", "en-CA,fr", 302, "/en-US/firefox/new/", active_locales=locales)

    def test_add_active_locales(self):
        # expect same results as above, but with locales from `add_active_locales`
        path = "/firefox/new/"
        template = "firefox/new.html"
        locales = ["en-US", "en-GB", "fr", "es-ES"]

        # No locale changes needed when we're given a valid locale
        self._test(path, template, "en-US", "en-us,en;q=0.5", 302, "/en-US/firefox/new/", add_active_locales=locales)

        # en-GB is activated on /firefox/new/
        self._test(path, template, "en-GB", "en-gb,en;q=0.5", 302, "/en-GB/firefox/new/", add_active_locales=locales)

        # fr-FR should be treated as fr
        self._test(path, template, "fr-FR", "fr-fr", 302, "/fr/firefox/new/", add_active_locales=locales)

        # Should fallback to the user's second preferred language
        self._test(path, template, "zu", "zu,fr;q=0.7,en;q=0.3", 302, "/fr/firefox/new/", add_active_locales=locales)

        # Should fallback to one of the site's fallback languages
        self._test(path, template, "es-CL", "es-CL,es;q=0.7,en;q=0.3", 302, "/es-ES/firefox/new/", add_active_locales=locales)

    def test_ftl_files_unmodified(self):
        """A list passed to the ftl_files parameter should not be modified in place"""
        ftl_files = ["dude", "walter"]
        path = "/firefox/new/"
        template = "firefox/new.html"
        req = RequestFactory().get(path)
        l10n_utils.render(req, template, ftl_files=ftl_files)
        assert ftl_files == ["dude", "walter"]

    @patch.object(l10n_utils, "django_render")
    @patch.object(l10n_utils, "ftl_active_locales")
    def test_activation_files(self, fal_mock, dr_mock):
        ftl_files = ["dude", "walter"]
        path = "/firefox/new/"
        template = "firefox/new.html"
        activation_files = ftl_files + [template]
        req = RequestFactory().get(path)
        l10n_utils.render(req, template, activation_files=activation_files)
        fal_mock.assert_has_calls(
            [
                call("dude"),
                call("walter"),
            ],
            any_order=True,
        )

    @override_settings(FALLBACK_LOCALES={"en-CA": "en-US"})
    def test_alias_locale_served_transparently(self):
        """A request to an alias locale URL serves fallback content at that URL (no redirect)."""
        # en-US is in translations, en-CA is not — alias fallback should kick in
        self._test(
            "/en-CA/firefox/new/",
            "firefox/new.html",
            locale="en-CA",
            accept_lang="",
            status=200,
            active_locales=["en-US", "fr"],
        )

    @override_settings(FALLBACK_LOCALES={"en-CA": "en-US"})
    def test_alias_locale_sets_content_locale_on_request(self):
        """render() sets request.content_locale to the fallback locale code."""
        request = RequestFactory().get("/en-CA/firefox/new/")
        request.locale = "en-CA"
        with patch.object(l10n_utils, "django_render") as mock_render:
            mock_render.return_value = HttpResponse()
            l10n_utils.render(request, "firefox/new.html", {"active_locales": ["en-US", "fr"]})
        assert getattr(request, "content_locale", None) == "en-US"

    @override_settings(FALLBACK_LOCALES={"en-CA": "en-US"})
    def test_alias_locale_sets_content_locales_in_context(self):
        """context['content_locales'] equals translations (no alias expansion) for non-CMS pages."""
        request = RequestFactory().get("/en-CA/firefox/new/")
        request.locale = "en-CA"
        with patch.object(l10n_utils, "django_render") as mock_render:
            mock_render.return_value = HttpResponse()
            l10n_utils.render(request, "firefox/new.html", {"active_locales": ["en-US", "fr"]})
            ctx = mock_render.call_args[0][2]
        assert ctx["content_locales"] == {"en-US", "fr"}
        assert "en-CA" not in ctx["content_locales"]

    @override_settings(FALLBACK_LOCALES={"en-CA": "en-US"})
    def test_alias_locale_redirects_when_fallback_also_missing(self):
        """If the fallback locale is also not in translations, still redirect."""
        self._test(
            "/en-CA/firefox/new/",
            "firefox/new.html",
            locale="en-CA",
            accept_lang="",
            status=302,
            destination="/fr/firefox/new/",
            active_locales=["fr"],  # neither en-CA nor en-US present
        )

    @override_settings(FALLBACK_LOCALES={"en-CA": "en-US"})
    def test_alias_locale_root_url_served_transparently(self):
        """GET /en-CA/ (alias locale root with no sub-path) is served transparently — no redirect."""
        self._test(
            "/en-CA/",
            "firefox/new.html",
            locale="en-CA",
            accept_lang="",
            status=200,
            active_locales=["en-US", "fr"],
        )

    @override_settings(FALLBACK_LOCALES={"en-CA": "en-US"})
    def test_alias_locale_served_when_is_cms_page_false(self):
        """
        When prefer_cms falls back to the Django view after a CMS 404, it explicitly
        sets request.is_cms_page = False before calling the view. Verify that
        l10n_utils.render() still performs alias serving in that state.

        This guards against a regression where the FALLBACK_LOCALES check in render()
        would accidentally be gated on is_cms_page, which would break the
        prefer_cms → Django-fallback → alias-serving path.
        """
        request = RequestFactory().get("/en-CA/firefox/new/")
        request.locale = "en-CA"
        request.is_cms_page = False  # explicitly set by prefer_cms after CMS 404

        with patch.object(l10n_utils, "django_render") as mock_render:
            mock_render.return_value = HttpResponse()
            l10n_utils.render(request, "firefox/new.html", {"active_locales": ["en-US", "fr"]})

        # Alias serving fired: django_render was called (no redirect), and
        # content_locale was set to the fallback locale.
        assert mock_render.called
        assert getattr(request, "content_locale", None) == "en-US"


class TestGetAcceptLanguages(TestCase):
    def _test(self, accept_lang, list):
        request = RequestFactory().get("/")
        request.META["HTTP_ACCEPT_LANGUAGE"] = accept_lang
        self.assertEqual(l10n_utils.get_accept_languages(request), list)

    def test_valid_lang_codes(self):
        """
        Should return a list of valid lang codes
        """
        self._test("fr-FR", ["fr-fr"])
        self._test("en-us,en;q=0.5", ["en-us", "en"])
        self._test("pt-pt,fr;q=0.8,it-it;q=0.5,de;q=0.3", ["pt-pt", "fr", "it-it", "de"])
        self._test("ja-JP-mac,ja-JP;q=0.7,ja;q=0.3", ["ja-jp-mac", "ja-jp", "ja"])
        self._test("foo,bar;q=0.5", ["foo", "bar"])
        # Verify the return lang codes are ordered by rank.
        self._test("de;q=0.5,en-us", ["en-us", "de"])

    def test_invalid_lang_codes(self):
        """
        Should return a list of valid lang codes or an empty list
        """
        self._test("", [])
        self._test("en_us,en*;q=0.5", [])
        self._test("Chinese,zh-cn;q=0.5", ["chinese", "zh-cn"])


@patch.object(l10n_utils, "render")
class TestL10nTemplateView(TestCase):
    def setUp(self):
        self.req = RequestFactory().get("/")

    def test_post(self, render_mock):
        view = l10n_utils.L10nTemplateView.as_view(template_name="post.html", ftl_files="dude")
        resp = view(RequestFactory().post("/"))
        self.assertEqual(resp.status_code, 405)

    def test_ftl_files(self, render_mock):
        view = l10n_utils.L10nTemplateView.as_view(template_name="dude.html", ftl_files="dude")
        view(self.req)
        render_mock.assert_called_with(self.req, ["dude.html"], ANY, ftl_files="dude", activation_files=None)

    def test_ftl_files_map(self, render_mock):
        view = l10n_utils.L10nTemplateView.as_view(template_name="dude.html", ftl_files_map={"dude.html": "dude"})
        view(self.req)
        render_mock.assert_called_with(self.req, ["dude.html"], ANY, ftl_files="dude", activation_files=None)
        # no match means no FTL files
        view = l10n_utils.L10nTemplateView.as_view(template_name="dude.html", ftl_files_map={"donny.html": "donny"})
        view(self.req)
        render_mock.assert_called_with(self.req, ["dude.html"], ANY, ftl_files=None, activation_files=None)

    @patch.object(l10n_utils, "ftl_file_is_active")
    def test_old_template_name(self, is_active_mock, render_mock):
        is_active_mock.return_value = True
        view = l10n_utils.L10nTemplateView.as_view(
            template_name="dude.html", old_template_name="old_dude.html", ftl_files_map={"dude.html": "dude", "old_dude.html": "old_dude"}
        )
        view(self.req)
        render_mock.assert_called_with(self.req, ["dude.html"], ANY, ftl_files="dude", activation_files=None)
        # when not active should use old template
        is_active_mock.return_value = False
        view = l10n_utils.L10nTemplateView.as_view(
            template_name="dude.html", old_template_name="old_dude.html", ftl_files_map={"dude.html": "dude", "old_dude.html": "old_dude"}
        )
        view(self.req)
        render_mock.assert_called_with(self.req, ["old_dude.html"], ANY, ftl_files="old_dude", activation_files=None)

    @patch.object(l10n_utils, "ftl_file_is_active")
    def test_old_template_name_ftl_file_is_active_args(self, is_active_mock, render_mock):
        """The configured FTL file name is what decides between the old and new template.

        `ftl_files` (and the values of `ftl_files_map`) may be a single name rather than a
        list, so indexing it directly hands `ftl_file_is_active()` the first *character*.
        """
        is_active_mock.return_value = True
        view = l10n_utils.L10nTemplateView.as_view(template_name="dude.html", old_template_name="old_dude.html", ftl_files="dude")
        view(self.req)
        is_active_mock.assert_called_once_with("dude")

        # a list of FTL files is only ever checked by name, too
        is_active_mock.reset_mock()
        view = l10n_utils.L10nTemplateView.as_view(template_name="dude.html", old_template_name="old_dude.html", ftl_files=["dude", "donny"])
        view(self.req)
        is_active_mock.assert_called_once_with("dude")

    def test_old_template_name_without_ftl_files(self, render_mock):
        """An old_template_name with no FTL file is a misconfiguration, not a silent fallback."""
        view = l10n_utils.L10nTemplateView.as_view(template_name="dude.html", old_template_name="old_dude.html")
        with self.assertRaises(ImproperlyConfigured):
            view(self.req)

    def test_ftl_activations(self, render_mock):
        view = l10n_utils.L10nTemplateView.as_view(template_name="dude.html", ftl_files="dude", activation_files=["dude", "donny"])
        view(self.req)
        render_mock.assert_called_with(self.req, ["dude.html"], ANY, ftl_files="dude", activation_files=["dude", "donny"])


@pytest.mark.parametrize(
    "translations, accept_languages, expected",
    (
        # Anything with a 'en-US' translation and 'en' root accept languages, goes to 'en-US'.
        (["en-US"], ["en-us"], "en-US"),
        (["en-US"], ["en-ca"], "en-US"),
        (["en-US"], ["en"], "en-US"),
        (["en-US", "de"], ["en-gb"], "en-US"),
        # Anything with a 'en-US' translation and unsupported translations, returns 'en-US'.
        (["en-US"], ["zu"], "en-US"),
        (["en-US"], ["fr"], "en-US"),
        (["en-US", "de"], ["fr"], "en-US"),
        # The user's prioritized accept language should be chosen first.
        (["en-US", "de"], ["de", "en-us"], "de"),
        (["en-US", "de", "fr"], ["fr", "de"], "fr"),
        (["en-US", "de", "fr"], ["en-ca", "fr", "de"], "en-US"),
        # A request for only inactive translations should return default.
        (["am", "an", "en-US"], ["mk", "gu-in"], "en-US"),
        # "am" is not a valid language in the list of PROD_LANGUAGES
        (["am", "an"], ["mk", "gu-in"], "an"),
        # Regional accept-language tags arrive lower-cased from
        # parse_accept_lang_header and must still match the canonical
        # mixed-case locales.
        (["en-GB", "en-US"], ["en-gb", "en"], "en-GB"),
        (["zh-CN", "zh-TW"], ["zh-tw", "zh"], "zh-TW"),
        (["pt-BR", "pt-PT"], ["pt-pt", "pt"], "pt-PT"),
        (["es-ES", "es-MX"], ["es-mx", "es"], "es-MX"),
        (["de", "en-US"], ["de-at", "de"], "de"),
        # A sibling regional variant of the same language beats en-US when no
        # requested language is translated, but only for the listed SIBLING_LOCALES.
        (["pt-PT", "en-US"], ["pt-br", "pt"], "pt-PT"),
        (["pt-PT", "en-US"], ["pt"], "pt-PT"),
        (["pt-BR", "en-US"], ["pt-pt"], "pt-BR"),
        (["es-MX", "en-US"], ["es-es", "es"], "es-MX"),
        (["es-ES", "en-US"], ["es-ar"], "es-ES"),
        (["es-AR", "es-CL", "en-US"], ["es-mx"], "es-AR"),
        # zh-CN and zh-TW use different scripts, so they are not siblings.
        (["zh-TW", "en-US"], ["zh-cn", "zh"], "en-US"),
        # A later accept language that is translated still wins over a sibling.
        (["pt-PT", "en-US"], ["pt-br", "en-us"], "en-US"),
        (["pt-PT", "de"], ["pt-br", "de"], "de"),
        # Languages without a sibling are unchanged.
        (["pt-PT", "en-US"], ["fr"], "en-US"),
    ),
)
def test_get_best_translation(translations, accept_languages, expected):
    assert l10n_utils.get_best_translation(translations, accept_languages) == expected


@pytest.mark.parametrize(
    "translations, accept_languages, expected",
    (
        # Anything with a 'en-US' translation and 'en' root accept languages, goes to 'en-US'.
        (["en-US"], ["en-us"], "en-US"),
        (["en-US"], ["en-ca"], "en-US"),
        (["en-US"], ["en"], "en-US"),
        (["en-US", "de"], ["en-gb"], "en-US"),
        # Anything with a 'en-US' translation and unsupported translations, returns `None`.
        (["en-US"], ["zu"], None),
        (["en-US"], ["fr"], None),
        (["en-US", "de"], ["fr"], None),
        # The user's prioritized accept language should be chosen first.
        (["en-US", "de"], ["de", "en-us"], "de"),
        (["en-US", "de", "fr"], ["fr", "de"], "fr"),
        (["en-US", "de", "fr"], ["en-ca", "fr", "de"], "en-US"),
        # A request for only inactive translations should return `None`.
        (["am", "an", "en-US"], ["mk", "gu-in"], None),
        # "am" is not a valid language in the list of PROD_LANGUAGES
        (["am", "an"], ["mk", "gu-in"], None),
        # Regional accept-language tags arrive lower-cased from
        # parse_accept_lang_header and must still match the canonical
        # mixed-case locales.
        (["en-GB", "en-US"], ["en-gb", "en"], "en-GB"),
        (["zh-CN", "zh-TW"], ["zh-tw", "zh"], "zh-TW"),
        (["pt-BR", "pt-PT"], ["pt-pt", "pt"], "pt-PT"),
        (["es-ES", "es-MX"], ["es-mx", "es"], "es-MX"),
        (["de", "en-US"], ["de-at", "de"], "de"),
        # Siblings apply here too, but a language without one still returns `None`.
        (["pt-PT", "en-US"], ["pt-br", "pt"], "pt-PT"),
        (["zh-TW", "en-US"], ["zh-cn", "zh"], None),
    ),
)
def test_get_best_translation__strict(translations, accept_languages, expected):
    # Strict is used for the root path, to return the list of localized home pages for bots.
    assert l10n_utils.get_best_translation(translations, accept_languages, strict=True) == expected


@pytest.mark.parametrize(
    "locale_is_set, locale_value, content_locale_is_set, content_locale_value, language_code_setting, expected",
    (
        (True, "es-AR", True, "es-MX", "en-US", "es-MX"),  # content_locale wins over locale
        (False, "", True, "es-MX", "en-US", "es-MX"),  # content_locale wins even without locale
        (True, "es-AR", False, "", "en-US", "es-AR"),  # locale wins when no content_locale
        (False, "", False, "", "en-US", "en-US"),  # LANGUAGE_CODE fallback
    ),
)
def test_get_locale_preference_order(
    locale_is_set,
    locale_value,
    content_locale_is_set,
    content_locale_value,
    language_code_setting,
    expected,
    rf,
):
    request = rf.get("/")
    if locale_is_set:
        request.locale = locale_value
    if content_locale_is_set:
        request.content_locale = content_locale_value
    with override_settings(LANGUAGE_CODE=language_code_setting):
        assert l10n_utils.get_locale(request) == expected


@patch.object(l10n_utils, "django_render")
def test_render_does_not_redirect_when_content_locale_differs_from_url_locale(render_mock, rf):
    """When content_locale is already set on the request (CMS alias page),
    render() must not redirect even though locale != locale_in_url."""
    render_mock.return_value = HttpResponse()
    request = rf.get("/es-AR/download/")
    request.locale = "es-AR"
    request.content_locale = "es-MX"  # already set by CMS alias serving logic

    response = l10n_utils.render(request, "some.html", {"active_locales": ["es-MX"]})

    assert response.status_code == 200  # must serve, not redirect to /es-MX/
    render_mock.assert_called_once()
