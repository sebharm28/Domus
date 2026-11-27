"""HTTP auth is required, and one household cannot see another's data."""

from __future__ import annotations

import hashlib
import importlib.util
import re
import tempfile
import threading
import unittest
from pathlib import Path

import httpx

REPO = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("domus_ui_server", REPO / "ui" / "server.py")
server = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(server)

from domus import db  # noqa: E402
from domus.household_auth import LEGACY_PBKDF2_ITERATIONS  # noqa: E402

_API_PATH = re.compile(r"""['\"](/api/[A-Za-z0-9_./-]+)['\"]""")
_PUBLIC = {
    ("GET", "/api/auth/invite"),
    ("POST", "/api/auth/login"),
    ("POST", "/api/auth/join"),
    ("POST", "/api/auth/create-household"),
}


def _api_routes() -> list[str]:
    text = (REPO / "ui" / "server.py").read_text(encoding="utf-8")
    found = sorted(set(_API_PATH.findall(text)))
    return [path for path in found if path.startswith("/api/")]


class AuthEnforcementTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory()
        cls.db_path = Path(cls._tmp.name) / "auth.db"
        server.bind_database(cls.db_path)
        server.init_storage(server.SETTINGS.database_path)
        cls.httpd = server.ThreadingHTTPServer(("127.0.0.1", 0), server.DomusHandler)
        cls._thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls._thread.start()
        host, port = cls.httpd.server_address
        cls.client = httpx.Client(base_url=f"http://{host}:{port}", timeout=10.0)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.client.close()
        cls.httpd.shutdown()
        cls._thread.join(timeout=5)
        cls._tmp.cleanup()

    def setUp(self) -> None:
        server.reset_auth_rate_limits()

    def _headers(self, token: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {token}"}

    def _create(self, name: str, person: str, password: str = "correct-horse") -> dict:
        response = self.client.post(
            "/api/auth/create-household",
            json={"household_name": name, "display_name": person, "password": password},
        )
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def test_every_api_route_requires_a_session(self) -> None:
        routes = _api_routes()
        self.assertGreaterEqual(len(routes), 10)
        for path in routes:
            for method in ("GET", "POST"):
                response = self.client.request(method, path)
                if (method, path) in _PUBLIC:
                    self.assertNotEqual(
                        response.status_code,
                        401,
                        f"{method} {path} should stay reachable without a session",
                    )
                else:
                    self.assertEqual(response.status_code, 401, f"{method} {path}")
                    self.assertEqual(response.json().get("error"), "unauthorized")

    def test_households_cannot_read_or_change_each_other(self) -> None:
        household_a = self._create("Household A", "Ada")
        household_b = self._create("Household B", "Bea")
        headers_a = self._headers(household_a["session_token"])
        headers_b = self._headers(household_b["session_token"])

        self.client.post(
            "/api/todos/add",
            headers=headers_a,
            json={"name": "A-secret-milk", "category": "shopping"},
        )
        task = self.client.post(
            "/api/todos/add",
            headers=headers_a,
            json={"name": "A-secret-task", "category": "household"},
        )
        self.assertEqual(task.status_code, 200, task.text)
        task_id = next(item["id"] for item in task.json()["tasks"] if item["name"] == "A-secret-task")
        shop_id = next(item["id"] for item in task.json()["shopping"] if item["name"] == "A-secret-milk")

        recipe = self.client.post(
            "/api/recipes/add",
            headers=headers_a,
            json={"name": "A Secret Stew", "ingredients": [{"name": "beans", "amount": "1"}]},
        )
        self.assertEqual(recipe.status_code, 200, recipe.text)
        recipe_id = next(item["id"] for item in recipe.json()["recipes"] if item["name"] == "A Secret Stew")

        note = self.client.post(
            "/api/kitchen-notes/create",
            headers=headers_a,
            json={"body": "A-secret-note"},
        )
        note_id = next(item["id"] for item in note.json()["notes"] if "A-secret-note" in item["body"])

        medicine = self.client.post(
            "/api/bath/medicine/add",
            headers=headers_a,
            json={"name": "A-secret-pills"},
        )
        medicine_id = next(item["id"] for item in medicine.json()["items"] if item["name"] == "A-secret-pills")

        chore = self.client.post(
            "/api/cleaning-plan/add",
            headers=headers_a,
            json={"label": "A-secret-chore"},
        )
        chore_id = next(item["id"] for item in chore.json()["chores"] if item["label"] == "A-secret-chore")

        plan = self.client.post(
            "/api/meal-plan/set",
            headers=headers_a,
            json={"day": "2026-11-27", "dish": "A Secret Dinner"},
        )
        self.assertEqual(plan.status_code, 200, plan.text)

        reminder = self.client.post(
            "/api/message",
            headers=headers_a,
            json={"text": "remind us every Tuesday to take out the a-secret-trash"},
        )
        self.assertEqual(reminder.status_code, 200, reminder.text)
        reminder_rows = [
            item
            for item in reminder.json()["reminders"]["recurring"]
            if "a-secret-trash" in item["text"].lower()
        ]
        self.assertTrue(reminder_rows, reminder.json().get("reply"))
        reminder_id = reminder_rows[0]["id"]

        def blob(response: httpx.Response) -> str:
            return response.text

        todos_b = self.client.get("/api/todos", headers=headers_b)
        recipes_b = self.client.get("/api/recipes", headers=headers_b)
        notes_b = self.client.get("/api/kitchen-notes", headers=headers_b)
        medicine_b = self.client.get("/api/bath/medicine", headers=headers_b)
        plan_b = self.client.get("/api/meal-plan", headers=headers_b)
        chores_b = self.client.get("/api/cleaning-plan", headers=headers_b)
        reminders_b = self.client.get("/api/reminders", headers=headers_b)
        profiles_b = self.client.get("/api/profiles", headers=headers_b)
        export_b = self.client.get("/api/household/export", headers=headers_b)
        export_a = self.client.get("/api/household/export", headers=headers_a)

        for response, secret in (
            (todos_b, "A-secret-milk"),
            (todos_b, "A-secret-task"),
            (recipes_b, "A Secret Stew"),
            (notes_b, "A-secret-note"),
            (medicine_b, "A-secret-pills"),
            (plan_b, "A Secret Dinner"),
            (chores_b, "A-secret-chore"),
            (reminders_b, "a-secret-trash"),
            (profiles_b, "Ada"),
            (export_b, "A-secret-milk"),
        ):
            self.assertNotIn(secret, blob(response), response.request.url)

        self.assertIn("A-secret-milk", blob(export_a))
        self.assertNotIn("join_code", profiles_b.text)
        self.assertTrue(all(profile["display_name"] == "Bea" for profile in profiles_b.json()["profiles"]))

        self.assertEqual(
            self.client.post("/api/todos/toggle", headers=headers_b, json={"id": task_id}).status_code,
            404,
        )
        self.assertEqual(
            self.client.post("/api/todos/remove", headers=headers_b, json={"id": shop_id}).status_code,
            404,
        )
        self.assertEqual(
            self.client.post("/api/recipes/delete", headers=headers_b, json={"id": recipe_id}).status_code,
            404,
        )
        self.assertEqual(
            self.client.post("/api/kitchen-notes/delete", headers=headers_b, json={"id": note_id}).status_code,
            404,
        )
        self.assertEqual(
            self.client.post("/api/bath/medicine/delete", headers=headers_b, json={"id": medicine_id}).status_code,
            404,
        )
        self.assertEqual(
            self.client.post(
                "/api/cleaning-plan/done",
                headers=headers_b,
                json={"chore_id": chore_id},
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client.post("/api/reminders/remove", headers=headers_b, json={"id": reminder_id}).status_code,
            404,
        )

        still_there = self.client.get("/api/todos", headers=headers_a)
        self.assertIn("A-secret-milk", still_there.text)
        self.assertIn("A-secret-task", still_there.text)

    def test_expired_session_and_logout(self) -> None:
        created = self._create("Household Expire", "Eve", password="expire-pass")
        token = created["session_token"]
        with db.connect(self.db_path) as conn:
            conn.execute(
                "UPDATE device_sessions SET expires_at = ? WHERE token = ?",
                ("2000-01-01T00:00:00+00:00", token),
            )
        expired = self.client.get("/api/todos", headers=self._headers(token))
        self.assertEqual(expired.status_code, 401)

        again = self._create("Household Logout", "Lou", password="logout-pass")
        token = again["session_token"]
        goodbye = self.client.post("/api/auth/logout", headers=self._headers(token))
        self.assertEqual(goodbye.status_code, 200)
        after = self.client.get("/api/todos", headers=self._headers(token))
        self.assertEqual(after.status_code, 401)

    def test_login_rate_limit_and_password_rehash(self) -> None:
        created = self._create("Household Limit", "Lim", password="limit-pass")
        salt = "legacy-salt"
        digest = hashlib.pbkdf2_hmac(
            "sha256",
            b"limit-pass",
            salt.encode("utf-8"),
            LEGACY_PBKDF2_ITERATIONS,
        ).hex()
        with db.connect(self.db_path) as conn:
            conn.execute(
                "UPDATE apartments SET password_hash = ? WHERE label = ?",
                (f"{salt}${digest}", "Household Limit"),
            )
        login_body = {
            "invite_token": created["invite_token"],
            "user_id": created["profile"]["id"],
            "password": "wrong-pass",
        }
        statuses = [
            self.client.post("/api/auth/login", json=login_body).status_code
            for _ in range(10)
        ]
        self.assertTrue(all(code == 400 for code in statuses), statuses)
        blocked = self.client.post("/api/auth/login", json=login_body)
        self.assertEqual(blocked.status_code, 429)

        server.reset_auth_rate_limits()
        login_body["password"] = "limit-pass"
        ok = self.client.post("/api/auth/login", json=login_body)
        self.assertEqual(ok.status_code, 200, ok.text)
        with db.connect(self.db_path) as conn:
            stored = conn.execute(
                "SELECT password_hash FROM apartments WHERE label = ?",
                ("Household Limit",),
            ).fetchone()["password_hash"]
        parts = stored.split("$")
        self.assertEqual(len(parts), 3)
        self.assertEqual(int(parts[1]), 600_000)


if __name__ == "__main__":
    unittest.main()
