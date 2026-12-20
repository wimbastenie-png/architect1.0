from django.core.cache import cache
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from catalog.models import Tool
from catalog.tests import make_user

from .models import LearningPath, PathStep, StepProgress


class LearningPathTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_catalog", verbosity=0)  # Also seeds learning paths.

    def setUp(self):
        cache.clear()

    def test_seed_links_tools_and_is_idempotent(self):
        self.assertEqual(LearningPath.objects.count(), 5)
        self.assertTrue(PathStep.objects.filter(tool__slug="nmap").exists())
        user = make_user("learner")
        StepProgress.objects.create(user=user, step=PathStep.objects.first())
        call_command("seed_learning", verbosity=0)
        self.assertEqual(LearningPath.objects.count(), 5)
        self.assertEqual(StepProgress.objects.count(), 1)  # Re-seeding keeps progress.

    def test_list_filters_whitelisted(self):
        r = self.client.get(reverse("learning:path_list"), {"rol": "ctf"})
        self.assertContains(r, "CTF-starter")
        self.assertNotContains(r, "Blue team")
        r = self.client.get(reverse("learning:path_list"), {"rol": "x' OR 1=1", "niveau": "nope"})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Blue team")  # Unknown values are ignored.

    def test_detail_and_unpublished_is_404(self):
        path = LearningPath.objects.get(slug="eerste-stappen-eigen-lab")
        r = self.client.get(path.get_absolute_url())
        self.assertContains(r, "Je lab verkennen met Nmap")
        self.assertContains(r, reverse("catalog:tool_detail", args=["nmap"]))
        path.is_published = False
        path.save()
        self.assertEqual(self.client.get(path.get_absolute_url()).status_code, 404)

    def test_hidden_tool_is_not_linked_from_path(self):
        Tool.objects.filter(slug="nmap").update(is_hidden=True)
        r = self.client.get(reverse("learning:path_detail", args=["eerste-stappen-eigen-lab"]))
        self.assertContains(r, "Je lab verkennen met Nmap")  # Step text stays...
        self.assertNotContains(r, reverse("catalog:tool_detail", args=["nmap"]))  # ...link does not.

    def test_progress_toggle_requires_login_and_post(self):
        path = LearningPath.objects.get(slug="ctf-starter")
        step = path.steps.first()
        url = reverse("learning:toggle_step", args=[path.slug, step.pk])
        self.assertEqual(self.client.post(url).status_code, 302)  # To login.
        self.assertFalse(StepProgress.objects.exists())
        self.client.force_login(make_user("ctfer"))
        self.assertEqual(self.client.get(url).status_code, 405)
        self.client.post(url)
        self.assertEqual(StepProgress.objects.count(), 1)
        self.assertContains(self.client.get(path.get_absolute_url()), "Voortgang: 1/")
        self.client.post(url)
        self.assertEqual(StepProgress.objects.count(), 0)

    def test_step_must_belong_to_path(self):
        self.client.force_login(make_user("mix"))
        other = LearningPath.objects.get(slug="ctf-starter").steps.first()
        url = reverse("learning:toggle_step", args=["eerste-stappen-eigen-lab", other.pk])
        self.assertEqual(self.client.post(url).status_code, 404)

    def test_tool_detail_lists_paths(self):
        r = self.client.get(reverse("catalog:tool_detail", args=["ghidra"]))
        self.assertContains(r, "CTF-starter")
