"""Tests for the Dua Wall data layer. Run with: python -m unittest discover -s tests"""

import os
import sys
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import db  # noqa: E402


class DuaWallDbTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.conn = db.connect(os.path.join(self.tmp.name, "test.db"))

    def tearDown(self):
        self.conn.close()
        self.tmp.cleanup()

    def user(self, name, email, pin="1234"):
        """Create an account the way the app does: send a code, confirm it, then create."""
        code = db.start_verification(self.conn, email)
        db.confirm_verification(self.conn, email, code)
        return db.create_account(self.conn, name, email, pin)

    def test_new_account_needs_a_correct_code(self):
        db.start_verification(self.conn, "new@example.com")
        with self.assertRaisesRegex(db.DuaError, "not right"):
            db.confirm_verification(self.conn, "new@example.com", "000000")
        self.assertFalse(db.account_exists(self.conn, "new@example.com"))

    def test_code_is_single_use(self):
        code = db.start_verification(self.conn, "once@example.com")
        db.confirm_verification(self.conn, "once@example.com", code)
        with self.assertRaises(db.DuaError):
            db.confirm_verification(self.conn, "once@example.com", code)

    def test_code_locks_after_too_many_wrong_guesses(self):
        code = db.start_verification(self.conn, "lock@example.com")
        wrong = "000000" if code != "000000" else "111111"
        for _ in range(db.CODE_MAX_ATTEMPTS):
            with self.assertRaises(db.DuaError):
                db.confirm_verification(self.conn, "lock@example.com", wrong)
        with self.assertRaisesRegex(db.DuaError, "Too many wrong codes"):
            db.confirm_verification(self.conn, "lock@example.com", code)

    def test_expired_code_is_rejected(self):
        code = db.start_verification(self.conn, "late@example.com")
        self.conn.execute(
            "UPDATE email_codes SET expires_at = ? WHERE email = ?",
            (db.iso(db.now_utc() - timedelta(minutes=1)), "late@example.com"),
        )
        with self.assertRaisesRegex(db.DuaError, "expired"):
            db.confirm_verification(self.conn, "late@example.com", code)

    def test_sign_in_never_creates_accounts_without_a_code(self):
        with self.assertRaises(db.DuaError):
            db.sign_in_or_create(self.conn, "Eve", "eve@example.com", "1234")
        self.assertFalse(db.account_exists(self.conn, "eve@example.com"))

    def test_create_account_then_sign_in_with_pin(self):
        created = self.user("Layla", "layla@example.com", "1234")
        again = db.sign_in_or_create(self.conn, "", "layla@example.com", "1234")
        self.assertEqual(created["id"], again["id"])

    def test_wrong_pin_is_rejected(self):
        self.user("Layla", "layla@example.com", "1234")
        with self.assertRaises(db.DuaError):
            db.sign_in_or_create(self.conn, "", "layla@example.com", "9999")

    def test_pin_attempts_are_limited(self):
        self.user("Layla", "layla@example.com", "1234")
        for _ in range(db.PIN_MAX_FAILURES):
            with self.assertRaises(db.DuaError):
                db.sign_in_or_create(self.conn, "", "layla@example.com", "0000")
        with self.assertRaisesRegex(db.DuaError, "Too many attempts"):
            db.sign_in_or_create(self.conn, "", "layla@example.com", "1234")

    def test_pin_must_be_digits(self):
        with self.assertRaises(db.DuaError):
            db.sign_in_or_create(self.conn, "Layla", "layla@example.com", "abcd")

    def test_circle_join_and_membership(self):
        owner = self.user("Layla", "layla@example.com")
        sister = self.user("Yusuf", "yusuf@example.com")
        outsider = self.user("Omar", "omar@example.com")
        circle = db.create_circle(self.conn, owner["id"], "Family")

        db.join_circle(self.conn, sister["id"], circle["code"].lower())
        self.assertEqual(len(db.members_of(self.conn, circle["id"])), 2)
        with self.assertRaises(db.DuaError):
            db.require_member(self.conn, circle["id"], outsider["id"])
        with self.assertRaises(db.DuaError):
            db.join_circle(self.conn, sister["id"], "NOSUCH")

    def test_post_ameen_and_made_for_notifications(self):
        owner = self.user("Layla", "layla@example.com")
        sister = self.user("Yusuf", "yusuf@example.com")
        circle = db.create_circle(self.conn, owner["id"], "Family")
        db.join_circle(self.conn, sister["id"], circle["code"])

        post = db.create_post(self.conn, circle["id"], owner["id"], "Ameen for exams", for_user_id=sister["id"])
        self.assertTrue(db.toggle_ameen(self.conn, post["id"], sister["id"]))
        views = db.list_posts(self.conn, circle["id"], sister["id"])
        self.assertEqual(views[0]["ameen_names"], ["Yusuf"])
        self.assertFalse(db.toggle_ameen(self.conn, post["id"], sister["id"]))

        # Yusuf makes dua for Layla: Layla gets one notification, and repeats don't add more
        db.made_dua_for_author(self.conn, post["id"], sister["id"])
        db.made_dua_for_author(self.conn, post["id"], sister["id"])
        with self.assertRaises(db.DuaError):
            db.made_dua_for_author(self.conn, post["id"], owner["id"])
        layla_notes = db.notifications_for(self.conn, owner["id"])
        self.assertEqual([n["kind"] for n in layla_notes], ["made_for"])
        self.assertEqual(db.unread_count(self.conn, owner["id"]), 1)
        db.mark_all_read(self.conn, owner["id"])
        self.assertEqual(db.unread_count(self.conn, owner["id"]), 0)

    def test_posting_for_someone_notifies_them(self):
        owner = self.user("Layla", "layla@example.com")
        sister = self.user("Yusuf", "yusuf@example.com")
        circle = db.create_circle(self.conn, owner["id"], "Family")
        db.join_circle(self.conn, sister["id"], circle["code"])
        db.create_post(self.conn, circle["id"], owner["id"], "For you", for_user_id=sister["id"])
        self.assertEqual(db.notifications_for(self.conn, sister["id"])[0]["kind"], "posted_for")

    def test_only_author_or_owner_can_delete(self):
        owner = self.user("Layla", "layla@example.com")
        sister = self.user("Yusuf", "yusuf@example.com")
        circle = db.create_circle(self.conn, owner["id"], "Family")
        db.join_circle(self.conn, sister["id"], circle["code"])
        post = db.create_post(self.conn, circle["id"], owner["id"], "Ameen")
        with self.assertRaises(db.DuaError):
            db.delete_post(self.conn, post["id"], sister["id"])
        db.delete_post(self.conn, post["id"], owner["id"])
        self.assertEqual(db.post_count(self.conn, circle["id"]), 0)

    def test_owner_can_remove_members_but_not_owner(self):
        owner = self.user("Layla", "layla@example.com")
        sister = self.user("Yusuf", "yusuf@example.com")
        circle = db.create_circle(self.conn, owner["id"], "Family")
        db.join_circle(self.conn, sister["id"], circle["code"])
        with self.assertRaises(db.DuaError):
            db.remove_member(self.conn, circle["id"], sister["id"], owner["id"])
        with self.assertRaises(db.DuaError):
            db.remove_member(self.conn, circle["id"], owner["id"], owner["id"])
        db.remove_member(self.conn, circle["id"], owner["id"], sister["id"])
        self.assertEqual(len(db.members_of(self.conn, circle["id"])), 1)

    def test_deleting_account_hands_circle_to_another_member(self):
        owner = self.user("Layla", "layla@example.com")
        sister = self.user("Yusuf", "yusuf@example.com")
        alone = self.user("Omar", "omar@example.com")
        shared = db.create_circle(self.conn, owner["id"], "Family")
        db.join_circle(self.conn, sister["id"], shared["code"])
        solo = db.create_circle(self.conn, alone["id"], "Solo")

        db.delete_account(self.conn, owner["id"])
        remaining = db.require_member(self.conn, shared["id"], sister["id"])
        self.assertEqual(remaining["owner_id"], sister["id"])
        db.delete_account(self.conn, alone["id"])
        self.assertIsNone(self.conn.execute("SELECT id FROM circles WHERE id = ?", (solo["id"],)).fetchone())

    def test_daily_dua_returns_usable_content(self):
        owner = self.user("Layla", "layla@example.com")
        circle = db.create_circle(self.conn, owner["id"], "Family")
        dua = db.daily_dua(self.conn, circle["id"])
        self.assertIn(dua["origin"], ("seed", "circle"))
        if dua["origin"] == "seed":
            self.assertTrue(dua["translation"])
            self.assertTrue(dua["source"])

    def test_photo_bytes_round_trip(self):
        owner = self.user("Layla", "layla@example.com")
        circle = db.create_circle(self.conn, owner["id"], "Family")
        db.create_post(self.conn, circle["id"], owner["id"], "With photo", photo=b"\xff\xd8fake")
        self.assertEqual(db.list_posts(self.conn, circle["id"], owner["id"])[0]["photo"], b"\xff\xd8fake")


class MailTests(unittest.TestCase):
    def setUp(self):
        self.saved = {k: os.environ.pop(k, None) for k in ("BREVO_API_KEY", "BREVO_SENDER_EMAIL", "DUA_DEV_SHOW_CODES")}

    def tearDown(self):
        for k, v in self.saved.items():
            os.environ.pop(k, None)
            if v is not None:
                os.environ[k] = v

    def test_without_setup_the_app_refuses_to_pretend_to_send(self):
        import mail
        with self.assertRaises(mail.MailError):
            mail.send_code("someone@example.com", "123456")

    def test_dev_mode_returns_false_so_the_code_is_shown_locally(self):
        import mail
        os.environ["DUA_DEV_SHOW_CODES"] = "1"
        self.assertFalse(mail.send_code("someone@example.com", "123456"))


if __name__ == "__main__":
    unittest.main()
