"""Tests for the Dua Wall data layer. Run with: python -m unittest discover -s tests"""

import os
import sys
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import db  # noqa: E402

PASSWORD = "correct horse"


class DuaWallDbTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.conn = db.connect(os.path.join(self.tmp.name, "test.db"))

    def tearDown(self):
        self.conn.close()
        self.tmp.cleanup()

    def user(self, name, username, password=PASSWORD):
        return db.create_account(self.conn, username, name, password)

    def test_account_can_sign_in_with_correct_password(self):
        made = self.user("Layla", "layla")
        signed_in = db.sign_in(self.conn, "Layla", PASSWORD)
        self.assertEqual(signed_in["id"], made["id"])
        self.assertEqual(signed_in["name"], "Layla")

    def test_password_is_stored_hashed(self):
        self.user("Layla", "layla")
        stored = self.conn.execute("SELECT password_hash FROM users").fetchone()[0]
        self.assertNotIn(PASSWORD, stored)
        self.assertTrue(db.verify_password(PASSWORD, stored))
        self.assertFalse(db.verify_password("wrong password", stored))

    def test_wrong_password_and_unknown_user_give_same_message(self):
        self.user("Layla", "layla")
        with self.assertRaisesRegex(db.DuaError, "Wrong username or password"):
            db.sign_in(self.conn, "layla", "not the password")
        with self.assertRaisesRegex(db.DuaError, "Wrong username or password"):
            db.sign_in(self.conn, "nobody", PASSWORD)

    def test_username_taken_and_normalized(self):
        self.user("Layla", "Layla_1")
        with self.assertRaisesRegex(db.DuaError, "taken"):
            self.user("Other", "layla_1")
        self.assertEqual(db.sign_in(self.conn, "LAYLA_1", PASSWORD)["username"], "layla_1")

    def test_invalid_username_and_short_password_rejected(self):
        with self.assertRaises(db.DuaError):
            self.user("Nobody", "a b")
        with self.assertRaises(db.DuaError):
            self.user("Nobody", "ab")
        with self.assertRaisesRegex(db.DuaError, "at least 8"):
            self.user("Nobody", "nobody", password="short")

    def test_five_wrong_tries_lock_sign_in(self):
        self.user("Layla", "layla")
        for _ in range(db.MAX_FAILED_LOGINS):
            with self.assertRaisesRegex(db.DuaError, "Wrong username or password"):
                db.sign_in(self.conn, "layla", "wrong guess")
        with self.assertRaisesRegex(db.DuaError, "Too many wrong tries"):
            db.sign_in(self.conn, "layla", PASSWORD)

    def test_lockout_expires_after_window(self):
        self.user("Layla", "layla")
        for _ in range(db.MAX_FAILED_LOGINS):
            with self.assertRaises(db.DuaError):
                db.sign_in(self.conn, "layla", "wrong guess")
        old = db.iso(db.now_utc() - db.LOCKOUT - timedelta(minutes=1))
        self.conn.execute("UPDATE login_failures SET failed_at = ?", (old,))
        self.conn.commit()
        self.assertEqual(db.sign_in(self.conn, "layla", PASSWORD)["username"], "layla")

    def test_owner_can_reset_member_password(self):
        owner = self.user("Layla", "layla")
        sister = self.user("Yusuf", "yusuf")
        circle = db.create_circle(self.conn, owner["id"], "Family")
        db.join_circle(self.conn, sister["id"], circle["code"])
        for _ in range(db.MAX_FAILED_LOGINS):
            with self.assertRaises(db.DuaError):
                db.sign_in(self.conn, "yusuf", "wrong guess")

        name = db.reset_password(self.conn, owner["id"], circle["id"], sister["id"], "new password 1")
        self.assertEqual(name, "Yusuf")
        self.assertEqual(db.sign_in(self.conn, "yusuf", "new password 1")["id"], sister["id"])
        with self.assertRaises(db.DuaError):
            db.sign_in(self.conn, "yusuf", PASSWORD)

    def test_only_owner_can_reset_and_only_for_members(self):
        owner = self.user("Layla", "layla")
        sister = self.user("Yusuf", "yusuf")
        outsider = self.user("Omar", "omar")
        circle = db.create_circle(self.conn, owner["id"], "Family")
        db.join_circle(self.conn, sister["id"], circle["code"])
        with self.assertRaisesRegex(db.DuaError, "Only the circle owner"):
            db.reset_password(self.conn, sister["id"], circle["id"], owner["id"], "new password 1")
        with self.assertRaisesRegex(db.DuaError, "not in this circle"):
            db.reset_password(self.conn, owner["id"], circle["id"], outsider["id"], "new password 1")
        with self.assertRaises(db.DuaError):
            db.reset_password(self.conn, owner["id"], circle["id"], sister["id"], "short")

    def test_circle_join_and_membership(self):
        owner = self.user("Layla", "layla")
        sister = self.user("Yusuf", "yusuf")
        outsider = self.user("Omar", "omar")
        circle = db.create_circle(self.conn, owner["id"], "Family")

        db.join_circle(self.conn, sister["id"], circle["code"].lower())
        self.assertEqual(len(db.members_of(self.conn, circle["id"])), 2)
        with self.assertRaises(db.DuaError):
            db.require_member(self.conn, circle["id"], outsider["id"])
        with self.assertRaises(db.DuaError):
            db.join_circle(self.conn, sister["id"], "NOSUCH")

    def test_post_ameen_and_made_for_notifications(self):
        owner = self.user("Layla", "layla")
        sister = self.user("Yusuf", "yusuf")
        circle = db.create_circle(self.conn, owner["id"], "Family")
        db.join_circle(self.conn, sister["id"], circle["code"])

        post = db.create_post(self.conn, circle["id"], owner["id"], "Ameen for exams", for_user_id=sister["id"])
        self.assertTrue(db.toggle_ameen(self.conn, post["id"], sister["id"]))
        views = db.list_posts(self.conn, circle["id"], sister["id"])
        self.assertEqual(views[0]["ameen_names"], ["Yusuf"])
        self.assertFalse(db.toggle_ameen(self.conn, post["id"], sister["id"]))

        # Yusuf makes dua for Layla: Layla gets one notification, repeats don't add more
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
        owner = self.user("Layla", "layla")
        sister = self.user("Yusuf", "yusuf")
        circle = db.create_circle(self.conn, owner["id"], "Family")
        db.join_circle(self.conn, sister["id"], circle["code"])
        db.create_post(self.conn, circle["id"], owner["id"], "For you", for_user_id=sister["id"])
        self.assertEqual(db.notifications_for(self.conn, sister["id"])[0]["kind"], "posted_for")

    def test_only_author_or_owner_can_delete(self):
        owner = self.user("Layla", "layla")
        sister = self.user("Yusuf", "yusuf")
        circle = db.create_circle(self.conn, owner["id"], "Family")
        db.join_circle(self.conn, sister["id"], circle["code"])
        post = db.create_post(self.conn, circle["id"], owner["id"], "Ameen")
        with self.assertRaises(db.DuaError):
            db.delete_post(self.conn, post["id"], sister["id"])
        db.delete_post(self.conn, post["id"], owner["id"])
        self.assertEqual(db.post_count(self.conn, circle["id"]), 0)

    def test_owner_can_remove_members_but_not_owner(self):
        owner = self.user("Layla", "layla")
        sister = self.user("Yusuf", "yusuf")
        circle = db.create_circle(self.conn, owner["id"], "Family")
        db.join_circle(self.conn, sister["id"], circle["code"])
        with self.assertRaises(db.DuaError):
            db.remove_member(self.conn, circle["id"], sister["id"], owner["id"])
        with self.assertRaises(db.DuaError):
            db.remove_member(self.conn, circle["id"], owner["id"], owner["id"])
        db.remove_member(self.conn, circle["id"], owner["id"], sister["id"])
        self.assertEqual(len(db.members_of(self.conn, circle["id"])), 1)

    def test_deleting_account_hands_circle_to_another_member(self):
        owner = self.user("Layla", "layla")
        sister = self.user("Yusuf", "yusuf")
        alone = self.user("Omar", "omar")
        shared = db.create_circle(self.conn, owner["id"], "Family")
        db.join_circle(self.conn, sister["id"], shared["code"])
        solo = db.create_circle(self.conn, alone["id"], "Solo")

        db.delete_account(self.conn, owner["id"])
        remaining = db.require_member(self.conn, shared["id"], sister["id"])
        self.assertEqual(remaining["owner_id"], sister["id"])
        db.delete_account(self.conn, alone["id"])
        self.assertIsNone(self.conn.execute("SELECT id FROM circles WHERE id = ?", (solo["id"],)).fetchone())

    def test_daily_dua_returns_usable_content(self):
        owner = self.user("Layla", "layla")
        circle = db.create_circle(self.conn, owner["id"], "Family")
        dua = db.daily_dua(self.conn, circle["id"])
        self.assertIn(dua["origin"], ("seed", "circle"))
        if dua["origin"] == "seed":
            self.assertTrue(dua["translation"])
            self.assertTrue(dua["source"])

    def test_photo_bytes_round_trip(self):
        owner = self.user("Layla", "layla")
        circle = db.create_circle(self.conn, owner["id"], "Family")
        db.create_post(self.conn, circle["id"], owner["id"], "With photo", photo=b"\xff\xd8fake")
        self.assertEqual(db.list_posts(self.conn, circle["id"], owner["id"])[0]["photo"], b"\xff\xd8fake")

    def test_daily_dua_uses_recent_circle_post_when_available(self):
        owner = self.user("Layla", "layla")
        circle = db.create_circle(self.conn, owner["id"], "Family")
        db.create_post(self.conn, circle["id"], owner["id"], "A dua from this week")
        # Force the circle branch: pick a day whose parity matches it
        day = db.now_utc()
        while int(day.timestamp() // 86400) % 2 != 0:
            day += timedelta(days=1)
        dua = db.daily_dua(self.conn, circle["id"], now=day)
        self.assertEqual(dua["origin"], "circle")
        self.assertEqual(dua["text"], "A dua from this week")


if __name__ == "__main__":
    unittest.main()
