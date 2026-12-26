# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

import datetime
import re

from django.urls import reverse
from django.utils import timezone

from bedrock.careers.forms import PositionFilterForm
from bedrock.careers.tests import PositionFactory
from bedrock.mozorg.tests import TransactionTestCase
from bedrock.wordpress.models import BlogPost


class PositionTests(TransactionTestCase):
    def test_context(self):
        response = self.client.get(reverse("careers.listings"), follow=True)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(type(response.context["form"]), type(PositionFilterForm()))

    def test_position_case_sensitive_match(self):
        """
        Validate that a position match is returned from a case-sensitive job id and it doesn't
        raise a multiple records error.
        """
        job_id_1 = "oflWVfwb"
        job_id_2 = "oFlWVfwB"
        PositionFactory(job_id=job_id_1)
        PositionFactory(job_id=job_id_2)

        url = reverse("careers.position", kwargs={"job_id": job_id_1, "source": "gh"})
        response = self.client.get(url, follow=True)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["position"].job_id, job_id_1)

        url = reverse("careers.position", kwargs={"job_id": job_id_2, "source": "gh"})
        response = self.client.get(url, follow=True)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["position"].job_id, job_id_2)

    def test_position_detail_page_for_job_with_no_offices(self):
        position = PositionFactory(job_id="aabbccde", title="Bowler", position_type="Full time", location="")

        url = reverse("careers.position", kwargs={"job_id": position.job_id, "source": position.source})
        response = self.client.get(url, follow=True)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["meta_description"], "Mozilla is hiring a full time Bowler")

    def test_foundation_position_shows_foundation_as_employer(self):
        position = PositionFactory(job_id="mofo1", department="Grantmaking", is_mofo=True)
        url = reverse("careers.position", kwargs={"job_id": position.job_id, "source": "gh"})
        response = self.client.get(url, follow=True)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(re.search(r'class="title-location">\s*at Mozilla Foundation\s*<', response.text))
        self.assertIn('<dd class="job-post-team">Grantmaking</dd>', response.text)

    def test_position_view_404_has_appropriate_wording(self):
        url = reverse("careers.position", kwargs={"job_id": "aabbccdd", "source": "gh"})
        response = self.client.get(url, follow=True)
        self.assertEqual(response.status_code, 404)
        self.assertTrue("<title>404: Job Not Found</title>" in response.text)
        self.assertTrue("Sorry, we can’t find that job posting" in response.text)

        self.assertTemplateUsed(response, "careers/404.html")


class BlogTests(TransactionTestCase):
    blog_data = {
        "wp_blog_slug": "careers",
        "excerpt": "",
        "link": "",
    }

    def _populate_blog_posts(self):
        today = timezone.now()
        older1 = timezone.now() - datetime.timedelta(days=1)
        older2 = timezone.now() - datetime.timedelta(days=2)

        recent_today = BlogPost.objects.create(wp_id=1, date=today, modified=today, title="Post 1", tags=["Growth"], **self.blog_data)
        recent_older1 = BlogPost.objects.create(wp_id=2, date=older1, modified=older1, title="Post 2", tags=["Inclusion"], **self.blog_data)
        recent_older2 = BlogPost.objects.create(wp_id=3, date=older2, modified=older2, title="Post 3", tags=["Life"], **self.blog_data)
        return (recent_today, recent_older1, recent_older2)

    def test_blog_posts_none_featured(self):
        recent_today, recent_older1, recent_older2 = self._populate_blog_posts()

        response = self.client.get(reverse("careers.home"), follow=True)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["featured_post"], None)
        # Coerse to a list, not a `QuerySet`.
        self.assertEqual(list(response.context["recent_posts"]), [recent_today, recent_older1, recent_older2])

    def test_blog_posts_featured(self):
        recent_today, recent_older1, recent_older2 = self._populate_blog_posts()

        # Posts tagged "Story" show up in the featured position.
        featured = BlogPost.objects.create(
            wp_id=99, date=timezone.now(), modified=timezone.now(), title="Post Featured", tags=["Story"], **self.blog_data
        )

        response = self.client.get(reverse("careers.home"), follow=True)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["featured_post"], featured)
        # Coerse to a list, not a `QuerySet`.
        self.assertEqual(list(response.context["recent_posts"]), [recent_today, recent_older1])

    def test_blog_post_titles_render_html_entities(self):
        now = timezone.now()
        BlogPost.objects.create(
            wp_id=10,
            date=now,
            modified=now,
            title="Words Matter &#8217;23 &amp; Vancouver",
            tags=["Growth"],
            **self.blog_data,
        )
        BlogPost.objects.create(
            wp_id=11,
            date=now,
            modified=now,
            title="Building connections at the &#8217;23 All Hands",
            tags=["Story"],
            **self.blog_data,
        )

        response = self.client.get(reverse("careers.home"), follow=True)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'alt="Words Matter ’23 &amp; Vancouver"', html=False)
        self.assertContains(response, '<h2 class="mzp-c-card-title">Words Matter ’23 &amp; Vancouver</h2>', html=False)
        self.assertContains(response, '<h2 class="mzp-c-card-title">Building connections at the ’23 All Hands</h2>', html=False)
        self.assertNotContains(response, "&amp;#8217;")
        self.assertNotContains(response, "&amp;amp;")
