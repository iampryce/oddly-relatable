import unittest

from oddstudio.rights import assess


class Rights(unittest.TestCase):
    def status(self, provider, name="", url=""):
        return assess(provider, name, url)["status"]

    def test_allowed_licences(self):
        for name, url in [("CC BY 3.0", "https://creativecommons.org/licenses/by/3.0/"), ("CC0", ""),
                          ("Public domain", ""), ("", "http://creativecommons.org/licenses/publicdomain/"),
                          ("", "https://creativecommons.org/publicdomain/zero/1.0/")]:
            self.assertEqual(self.status("wikimedia", name, url), "allowed", (name, url))

    def test_share_alike_is_allowed_and_flagged(self):
        a = assess("wikimedia", "CC BY-SA 4.0", "https://creativecommons.org/licenses/by-sa/4.0/")
        self.assertTrue(a["share_alike"] and a["attribution_required"])

    def test_non_commercial_and_no_derivatives_are_prohibited(self):
        for code in ("by-nc", "by-nd", "by-nc-sa", "by-nc-nd"):
            self.assertEqual(self.status("internet_archive", "", f"https://creativecommons.org/licenses/{code}/4.0/"), "prohibited", code)
        self.assertEqual(self.status("wikimedia", "CC BY-NC 2.0"), "prohibited")

    def test_unclear_needs_permission(self):
        self.assertEqual(self.status("manual", "All rights reserved"), "permission_required")
        self.assertEqual(self.status("youtube", "youtube"), "permission_required")
        self.assertEqual(self.status("manual"), "permission_required")

    def test_a_licence_label_on_copied_tv_is_not_trusted(self):
        url = "https://creativecommons.org/publicdomain/zero/1.0/"
        for title in ("Nickelodeon Marathon (2010)", "Thomas (US VHS Rip)", "The Complete Series"):
            self.assertEqual(assess("internet_archive", "", url, "u", title)["status"], "permission_required", title)
        self.assertEqual(assess("internet_archive", "", url, "u", "Dog rescued from river")["status"], "allowed")

    def test_uploader_labels_carry_a_warning(self):
        a = assess("internet_archive", "", "https://creativecommons.org/licenses/by/4.0/", "x")
        self.assertIn("uploader", a["warnings"][0])
