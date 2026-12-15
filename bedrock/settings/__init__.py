# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

import logging.config
import os
import sys
import tempfile
from copy import deepcopy

import csp.constants

from .base import *  # noqa: F403, F405

# This file:
# 1. Handles setting specific settings based on the site Bedrock is serving - currently Mozorg
# 2. Tweaks some settings if Django can detect we're running tests
# 3. django_csp settings
# 4. Sets a number of general settings applicable to all site modes


ROOT_URLCONF = "bedrock.urls"

# CSP settings, expanded upon later:
# NOTE: We are providing all settings to django-csp as sets, not lists.
# - This is for de-duping, and because django-csp will convert them to `sorted` lists for us.

# NOTE: For any URLs that contain a path, not just the origin, trailing slashes are important.
# - if no path is provided, all resources are allowed from the origin.
# - if path is provided with no trailing slash: an exact-match is required.
#   - e.g. `https://example.com/api` will only match `https://example.com/api`
# - if path is provided with trailing slash: the path is a prefix-match.
#   - e.g. `https://example.com/api/` will match anything that starts with `https://example.com/api/`

# Add the host for front-end assets which is needed during integration tests or when someone is
# accessing the origin directly instead of the CDN.
CSP_ASSETS_HOST = config("CSP_ASSETS_HOST", default="")

_csp_default_src = {
    # NOTE: Keep `default-src` minimal. Best to set resources in the specific directives.
    csp.constants.SELF,
}
_csp_connect_src = {
    csp.constants.SELF,
    # NOTE: Check if these need to be in the `_csp_form_action` list as well since we often
    # progressively enhance forms by using Javascript.
    "o1069899.ingest.sentry.io",
    "o1069899.sentry.io",
    "region1.google-analytics.com",
    "googletagmanager.com",
    "*.googletagmanager.com",
    "google-analytics.com",
    "*.google-analytics.com",
    "analytics.google.com",  # WT-1453
    "*.analytics.google.com",  # WT-1453
    BASKET_URL,
    FXA_ENDPOINT,
    FOUNDATION_URL,
}
_csp_font_src = {
    csp.constants.SELF,
    CSP_ASSETS_HOST,
}
_csp_form_action = {
    csp.constants.SELF,
    # NOTE: Check if these need to be in the `_csp_connect_src` list as well since we often
    # progressively enhance forms by using Javascript.
    BASKET_URL,
    FXA_ENDPOINT,
    FOUNDATION_URL,
}
# On hosts with wagtail admin enabled, we need to allow the admin to frame itself for previews.
_csp_frame_ancestors = {
    csp.constants.SELF if WAGTAIL_ENABLE_ADMIN else csp.constants.NONE,
}
_csp_frame_src = {
    csp.constants.SELF,
    "accounts.firefox.com",
    "gtm.mozilla.org",
    "js.stripe.com",
    "www.google-analytics.com",
    "www.googletagmanager.com",
    "www.youtube.com",
}
_csp_img_src = {
    csp.constants.SELF,
    CSP_ASSETS_HOST,
    "data:",
    "blog.mozilla.org",  # For careers pages.
    "www.mozilla.org",  # For loading assets from the CDNed www.m.o static-assets bucket
    "www.googletagmanager.com",
    "www.google-analytics.com",
    "images.ctfassets.net",
}
_csp_media_src = {
    csp.constants.SELF,
    CSP_ASSETS_HOST,
    "assets.mozilla.net",
    "videos.cdn.mozilla.net",
}
_csp_script_src = {
    csp.constants.SELF,
    CSP_ASSETS_HOST,
    "js.stripe.com",
    "s.ytimg.com",
    "tagmanager.google.com",
    "googletagmanager.com",
    "*.googletagmanager.com",
    "google-analytics.com",
    "*.google-analytics.com",
    "tagmanager.google.com",
    "www.youtube.com",
    csp.constants.UNSAFE_EVAL,
    csp.constants.UNSAFE_INLINE,
}
_csp_style_src = {
    csp.constants.SELF,
    CSP_ASSETS_HOST,
    csp.constants.UNSAFE_INLINE,
}

# When server-side GTM is enabled, our own tagging server serves gtm.js
# (`script-src`) and receives measurement hits. Google documents `connect-src`,
# `img-src` and `frame-src` as all required for the tagging server URL, since hits
# fall back from fetch to an image beacon, and some tags redirect via an iframe.
# See https://developers.google.com/tag-platform/tag-manager/server-side/send-data
# GTM_SERVER_URL is an origin with no path.
if GTM_SERVER_URL:
    _csp_script_src.add(GTM_SERVER_URL)
    _csp_connect_src.add(GTM_SERVER_URL)
    _csp_img_src.add(GTM_SERVER_URL)
    _csp_frame_src.add(GTM_SERVER_URL)

# 2. TEST-SPECIFIC SETTINGS
# TODO: make this selectable by an env var, like the other modes
if (len(sys.argv) > 1 and sys.argv[1] == "test") or "pytest" in sys.modules:
    # Using the CachedStaticFilesStorage for tests breaks all the things.
    STORAGES["staticfiles"]["BACKEND"] = "django.contrib.staticfiles.storage.StaticFilesStorage"
    # TEMPLATE_DEBUG has to be True for Jinja to call the template_rendered
    # signal which Django's test client uses to save away the contexts for your
    # test to look at later.
    TEMPLATES[0]["OPTIONS"]["debug"] = True
    # use default product-details data
    PROD_DETAILS_STORAGE = "product_details.storage.PDFileStorage"

    # If we're using sqlite, run tests on an in-memory version, else use the configured default DB engine
    if DATABASES["default"]["ENGINE"] == "django.db.backends.sqlite3":
        DATABASES["default"] = {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}

    # Use test-specific task queues, so that jobs enqueued during a test run
    # don't end up on the queues that a local worker is processing
    RQ_DEFAULT_QUEUE = f"test_{RQ_DEFAULT_QUEUE}"
    RQ_IMAGE_RENDITIONS_QUEUE = f"test_{RQ_IMAGE_RENDITIONS_QUEUE}"
    RQ_EMAIL_DEFAULT_QUEUE = f"test_{RQ_EMAIL_DEFAULT_QUEUE}"
    RQ_QUEUES = {f"test_{queue_name}": queue_config for queue_name, queue_config in RQ_QUEUES.items()}

    # Uploads and renditions would otherwise land in the local dev site's media folder, and tests
    # never remove what they save. Set here, before bedrock.urls reads it for the media route.
    # Named per process so parallel workers stay apart and tests that reload settings reuse it.
    MEDIA_ROOT = os.path.join(tempfile.gettempdir(), f"bedrock-test-media-{os.getpid()}")
    # Tests must never upload to the GCS bucket a developer's .env may configure.
    STORAGES["default"]["BACKEND"] = "django.core.files.storage.FileSystemStorage"
    MEDIA_URL = "/custom-media/"
    if "custom-media" not in SUPPORTED_NONLOCALES:
        SUPPORTED_NONLOCALES.append("custom-media")


# 3. DJANGO-CSP SETTINGS
if csp_extra_default_src := config("CSP_DEFAULT_SRC", default="", parser=ListOf(str, allow_empty=False)):
    _csp_default_src |= set(csp_extra_default_src)
if extra_csp_connect_src := config("CSP_CONNECT_SRC", default="", parser=ListOf(str, allow_empty=False)):
    _csp_connect_src |= set(extra_csp_connect_src)
if csp_extra_frame_src := config("CSP_EXTRA_FRAME_SRC", default="", parser=ListOf(str, allow_empty=False)):
    _csp_frame_src |= set(csp_extra_frame_src)
csp_report_uri = config("CSP_REPORT_URI", default="") or None

CONTENT_SECURITY_POLICY = {
    # Default report percentage to 1% just in case the env var isn't set, we don't want to bombard Sentry.
    "REPORT_PERCENTAGE": config("CSP_REPORT_PERCENTAGE", default="1.0", parser=float),
    "DIRECTIVES": {
        "default-src": _csp_default_src,
        "base-uri": {csp.constants.NONE},
        "connect-src": _csp_connect_src,
        "font-src": _csp_font_src,
        "form-action": _csp_form_action,
        "frame-ancestors": _csp_frame_ancestors,
        "frame-src": _csp_frame_src,
        "img-src": _csp_img_src,
        "media-src": _csp_media_src,
        "object-src": {csp.constants.NONE},
        "script-src": _csp_script_src,
        "style-src": _csp_style_src,
        "upgrade-insecure-requests": False if DEBUG else True,
        "report-uri": csp_report_uri,
    },
}


def _build_report_only_csp(
    directives: dict[str, set[str]],
    report_uri: str | None,
    report_percentage: float,
) -> dict | None:
    if not (report_uri and directives):
        return None
    return {
        "REPORT_PERCENTAGE": report_percentage,
        # django-csp adds `default-src 'self'` to any settings policy that doesn't set one, which
        # would report on every directive the trial doesn't cover. A default-src trial still wins.
        "DIRECTIVES": {"default-src": None, **directives, "report-uri": report_uri},
    }


# CSP directives we're testing that we hope to move to the enforced policy. Give each
# directive's full value, e.g. {"style-src": _csp_style_src - {csp.constants.UNSAFE_INLINE}}.
# Only these directives are sent in the report-only policy, so the rest of the enforced policy
# isn't reported twice. A resource that breaks both an enforced directive and its stricter
# trial version is still reported by both policies.
_csp_ro_directives = {}

CONTENT_SECURITY_POLICY_REPORT_ONLY = _build_report_only_csp(_csp_ro_directives, csp_report_uri, CONTENT_SECURITY_POLICY["REPORT_PERCENTAGE"])


# `CSP_PATH_OVERRIDES` and `CSP_PATH_OVERRIDES_REPORT_ONLY` are mainly for overriding CSP settings
# for CMS admin, but can override other paths.  Works in conjunction with the
# `bedrock.base.middleware.CSPMiddlewareByPathPrefix` middleware.


def _override_csp(
    csp: dict[str, dict[str, set[str]]],
    append: dict[str, set[str]] = None,
    replace: dict[str, set[str]] = None,
) -> dict[str, dict[str, set[str]]]:
    # Don't modify the original CSP settings.
    csp = deepcopy(csp)

    if append is not None:
        for key, value in append.items():
            csp["DIRECTIVES"][key] = csp["DIRECTIVES"].get(key, set()) | value

    if replace is not None:
        for key, value in replace.items():
            csp["DIRECTIVES"][key] = value

    return csp


def _only_existing_directives(csp: dict[str, dict[str, set[str]]], directives: dict[str, set[str]]) -> dict[str, set[str]]:
    # Overriding a directive the report-only policy doesn't test would add a new directive
    # there and report on things the trial isn't about.
    return {key: value for key, value in directives.items() if csp["DIRECTIVES"].get(key) is not None}


#
# Path based overrides.
#

# /cms-admin/images/ loads just-uploaded images as blobs.
CMS_ADMIN_IMAGES_CSP = _override_csp(CONTENT_SECURITY_POLICY, append={"img-src": {"blob:"}})
CMS_ADMIN_IMAGES_CSP_RO = CONTENT_SECURITY_POLICY_REPORT_ONLY and _override_csp(
    CONTENT_SECURITY_POLICY_REPORT_ONLY, append=_only_existing_directives(CONTENT_SECURITY_POLICY_REPORT_ONLY, {"img-src": {"blob:"}})
)
# The CMS admin frames itself for page previews.
CMS_ADMIN_CSP = _override_csp(CONTENT_SECURITY_POLICY, replace={"frame-ancestors": {csp.constants.SELF}})
CMS_ADMIN_CSP_RO = CONTENT_SECURITY_POLICY_REPORT_ONLY and _override_csp(
    CONTENT_SECURITY_POLICY_REPORT_ONLY,
    replace=_only_existing_directives(CONTENT_SECURITY_POLICY_REPORT_ONLY, {"frame-ancestors": {csp.constants.SELF}}),
)

CSP_PATH_OVERRIDES = {
    # Order them from most specific to least.
    "/cms-admin/images/": CMS_ADMIN_IMAGES_CSP,
    "/cms-admin/": CMS_ADMIN_CSP,
}

# Path based overrides for report-only CSP.
if CONTENT_SECURITY_POLICY_REPORT_ONLY:
    CSP_PATH_OVERRIDES_REPORT_ONLY = {
        # Order them from most specific to least.
        "/cms-admin/images/": CMS_ADMIN_IMAGES_CSP_RO,
        "/cms-admin/": CMS_ADMIN_CSP_RO,
    }

# 4. SETTINGS WHICH APPLY REGARDLESS OF SITE MODE
if not DEV:
    MIDDLEWARE += ["bedrock.base.middleware.FrameOptionsHeader"]

if CACHES["default"]["BACKEND"] == "django_pylibmc.memcached.PyLibMCCache":
    CACHES["default"]["BINARY"] = True
    CACHES["default"]["OPTIONS"] = {  # Maps to pylibmc "behaviors"
        "tcp_nodelay": True,
        "ketama": True,
    }

# cache for Fluent files
CACHES["fluent"] = {
    "BACKEND": "bedrock.base.cache.SimpleDictCache",
    "LOCATION": "fluent",
    "TIMEOUT": FLUENT_CACHE_TIMEOUT,
    "OPTIONS": {
        "MAX_ENTRIES": 5000,
        "CULL_FREQUENCY": 4,  # 1/4 entries deleted if max reached
    },
}

# cache for product details
CACHES["product-details"] = {
    "BACKEND": "bedrock.base.cache.SimpleDictCache",
    "LOCATION": "product-details",
    "OPTIONS": {
        "MAX_ENTRIES": 200,  # currently 104 json files
        "CULL_FREQUENCY": 4,  # 1/4 entries deleted if max reached
    },
}

# cache for externalfiles
CACHES["externalfiles"] = {
    "BACKEND": "bedrock.base.cache.SimpleDictCache",
    "LOCATION": "externalfiles",
    "OPTIONS": {
        "MAX_ENTRIES": 10,  # currently 2 files
        "CULL_FREQUENCY": 4,  # 1/4 entries deleted if max reached
    },
}

# cache for generated QR codes
CACHES["qrcode"] = {
    "BACKEND": "bedrock.base.cache.SimpleDictCache",
    "LOCATION": "qrcode",
    "TIMEOUT": None,
    "OPTIONS": {
        "MAX_ENTRIES": 20,
        "CULL_FREQUENCY": 4,  # 1/4 entries deleted if max reached
    },
}

MEDIA_URL = CDN_BASE_URL + MEDIA_URL
STATIC_URL = CDN_BASE_URL + STATIC_URL
logging.config.dictConfig(LOGGING)
