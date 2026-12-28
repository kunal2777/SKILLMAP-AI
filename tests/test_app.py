from html.parser import HTMLParser
import importlib
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import app as skillmap_app


class _FormLabelParser(HTMLParser):
    """Collect <label for="..."> targets and element id attributes."""

    def __init__(self):
        super().__init__()
        self.labels = []
        self.ids = set()

    def handle_starttag(self, tag, attrs):
        attr_map = dict(attrs)
        if attr_map.get("id"):
            self.ids.add(attr_map["id"])
        if tag == "label":
            self.labels.append(attr_map.get("for"))


class SkillmapTestCase(unittest.TestCase):
    """Base test case using an isolated temporary SQLite database."""

    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory()
        self._orig_db = skillmap_app.DATABASE
        self._orig_testing = skillmap_app.app.config.get("TESTING", False)
        self._orig_propagate = skillmap_app.app.config.get("PROPAGATE_EXCEPTIONS")

        self.db_path = os.path.join(self._tmpdir.name, "test_skillmap.db")
        skillmap_app.DATABASE = self.db_path
        skillmap_app.app.config["TESTING"] = True
        skillmap_app.init_db()
        self.client = skillmap_app.app.test_client()

    def tearDown(self):
        skillmap_app.DATABASE = self._orig_db
        skillmap_app.app.config["TESTING"] = self._orig_testing
        skillmap_app.app.config["PROPAGATE_EXCEPTIONS"] = self._orig_propagate
        self._tmpdir.cleanup()

    def extract_csrf(self, html):
        match = re.search(r'name="csrf_token"\s+value="([^"]+)"', html)
        self.assertIsNotNone(match, "Expected hidden csrf_token input in HTML")
        return match.group(1)

    def get_csrf(self, path):
        resp = self.client.get(path)
        return self.extract_csrf(resp.get_data(as_text=True))

    def register_user(self, name="Test Learner", email="learner@example.com", password="password123"):
        token = self.get_csrf("/register")
        return self.client.post(
            "/register",
            data={
                "csrf_token": token,
                "name": name,
                "email": email,
                "password": password,
            },
            follow_redirects=True,
        )


class TestAuthSecurityAndValidation(SkillmapTestCase):
    def test_registration_login_logout_and_session_handling(self):
        # Unauthenticated protected route redirects to login
        resp_unauth = self.client.get("/dashboard", follow_redirects=False)
        self.assertEqual(resp_unauth.status_code, 302)
        self.assertIn("/login", resp_unauth.headers["Location"])

        # Seed prior session keys and verify register() clears them
        with self.client.session_transaction() as sess:
            sess["stale_key"] = "stale"
            sess["mentor_chat"] = [{"question": "old", "response": "old"}]

        resp_reg = self.register_user()
        self.assertEqual(resp_reg.status_code, 200)
        self.assertIn("Welcome, Test Learner!", resp_reg.get_data(as_text=True))
        with self.client.session_transaction() as sess:
            self.assertNotIn("stale_key", sess)
            self.assertNotIn("mentor_chat", sess)
            self.assertIn("user_id", sess)

        # Duplicate email rejected
        logout_token = self.get_csrf("/dashboard")
        resp_logout = self.client.post(
            "/logout",
            data={"csrf_token": logout_token},
            follow_redirects=True,
        )
        self.assertEqual(resp_logout.status_code, 200)
        self.assertIn("You have been logged out.", resp_logout.get_data(as_text=True))
        self.assertEqual(self.client.get("/dashboard", follow_redirects=False).status_code, 302)

        # GET /logout is disallowed
        self.assertEqual(self.client.get("/logout").status_code, 405)

        # Invalid password rejected
        bad_login = self.client.post(
            "/login",
            data={
                "csrf_token": self.get_csrf("/login"),
                "email": "learner@example.com",
                "password": "wrongpassword",
            },
            follow_redirects=True,
        )
        self.assertIn("Invalid email or password.", bad_login.get_data(as_text=True))

        # Valid login succeeds
        good_login = self.client.post(
            "/login",
            data={
                "csrf_token": self.get_csrf("/login"),
                "email": "learner@example.com",
                "password": "password123",
            },
            follow_redirects=True,
        )
        self.assertEqual(good_login.status_code, 200)
        self.assertIn("Welcome, Test Learner!", good_login.get_data(as_text=True))

    def test_stale_session_user_id_cleared_and_redirected(self):
        protected = [
            "/dashboard",
            "/profile",
            "/careers",
            "/assessment/software-developer",
            "/roadmap/software-developer",
            "/history",
            "/mentor",
        ]
        for path in protected:
            with self.client.session_transaction() as sess:
                sess.clear()
                sess["user_id"] = 999999
                sess["extra"] = "stale"
            resp = self.client.get(path, follow_redirects=False)
            self.assertEqual(resp.status_code, 302)
            self.assertIn("/login", resp.headers["Location"])
            with self.client.session_transaction() as sess:
                self.assertNotIn("user_id", sess)
                self.assertNotIn("extra", sess)

    def test_csrf_protection_on_all_post_endpoints(self):
        # Unauthenticated POSTs
        for path, payload in [
            ("/register", {"name": "A", "email": "a@example.com", "password": "password123"}),
            ("/login", {"email": "a@example.com", "password": "password123"}),
            ("/logout", {}),
        ]:
            self.assertEqual(self.client.post(path, data=payload).status_code, 403)
            self.client.get("/login")
            self.assertEqual(
                self.client.post(path, data=dict(payload, csrf_token="bad-token")).status_code,
                403,
            )

        self.register_user()
        valid_answers = {f"q{i}": "3" for i in range(10)}
        auth_posts = [
            ("/profile", {"college": "ABC", "degree": "B.Tech", "branch": "CS", "year": "1st Year", "interests": "ai", "skills": "python", "goal": "dev"}),
            ("/assessment/software-developer", valid_answers),
            ("/roadmap/software-developer", {"task": "Programming Fundamentals", "completed": "1"}),
            ("/mentor", {"question": "python"}),
            ("/mentor/clear", {}),
            ("/logout", {}),
        ]
        for path, payload in auth_posts:
            self.assertEqual(self.client.post(path, data=payload).status_code, 403)
            self.assertEqual(
                self.client.post(path, data=dict(payload, csrf_token="bad-token")).status_code,
                403,
            )

    def test_input_validation_and_accessibility_labels(self):
        # Form labels match input IDs
        for path in ["/login", "/register"]:
            parser = _FormLabelParser()
            parser.feed(self.client.get(path).get_data(as_text=True))
            for target_id in parser.labels:
                self.assertTrue(target_id)
                self.assertIn(target_id, parser.ids)

        # Whitespace-only password rejected
        r_ws = self.register_user(email="ws@example.com", password="        ")
        self.assertIn("at least 8 non-space characters", r_ws.get_data(as_text=True))

        # Invalid emails rejected
        for bad_email in ["invalid", "user@domain", "@example.com", "user @example.com"]:
            r_email = self.register_user(email=bad_email)
            self.assertIn("valid email address", r_email.get_data(as_text=True))

        # Over-length name rejected
        r_long = self.register_user(name="N" * 101, email="long@example.com")
        self.assertIn("maximum allowed length", r_long.get_data(as_text=True))

        # Authenticated profile & mentor labels and length limits
        self.register_user()
        for path in ["/profile", "/mentor"]:
            parser = _FormLabelParser()
            parser.feed(self.client.get(path).get_data(as_text=True))
            for target_id in parser.labels:
                self.assertTrue(target_id)
                self.assertIn(target_id, parser.ids)

        r_prof_long = self.client.post(
            "/profile",
            data={
                "csrf_token": self.get_csrf("/profile"),
                "college": "C" * 121,
                "degree": "B.Tech",
                "branch": "CS",
                "year": "1st Year",
                "interests": "python",
                "skills": "python",
                "goal": "dev",
            },
            follow_redirects=True,
        )
        self.assertIn("120 characters or fewer", r_prof_long.get_data(as_text=True))

        r_mentor_empty = self.client.post(
            "/mentor",
            data={"csrf_token": self.get_csrf("/mentor"), "question": "   "},
            follow_redirects=True,
        )
        self.assertIn("Please enter a question.", r_mentor_empty.get_data(as_text=True))

        r_mentor_long = self.client.post(
            "/mentor",
            data={"csrf_token": self.get_csrf("/mentor"), "question": "Q" * 501},
            follow_redirects=True,
        )
        self.assertIn("500 characters or fewer", r_mentor_long.get_data(as_text=True))

    def test_security_headers_cookie_settings_and_foreign_keys(self):
        self.assertTrue(skillmap_app.app.config["SESSION_COOKIE_HTTPONLY"])
        self.assertEqual(skillmap_app.app.config["SESSION_COOKIE_SAMESITE"], "Lax")
        self.assertFalse(skillmap_app.app.debug)
        self.assertNotEqual(skillmap_app.app.secret_key, "skillmap-ai-development-secret-key")
        self.assertTrue(bool(skillmap_app.app.secret_key))

        resp = self.client.get("/login")
        self.assertEqual(resp.headers.get("X-Content-Type-Options"), "nosniff")
        self.assertEqual(resp.headers.get("X-Frame-Options"), "SAMEORIGIN")
        self.assertEqual(
            resp.headers.get("Referrer-Policy"), "strict-origin-when-cross-origin"
        )
        set_cookies = resp.headers.getlist("Set-Cookie")
        self.assertTrue(
            any("HttpOnly" in c and "SameSite=Lax" in c for c in set_cookies)
        )

        # Foreign key constraint enforcement
        with skillmap_app.app.app_context():
            db = skillmap_app.get_db()
            self.assertEqual(db.execute("PRAGMA foreign_keys").fetchone()[0], 1)
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("INSERT INTO profiles (user_id) VALUES (999999)")


class TestAssessmentsRecommendationsDashboardAndHistory(SkillmapTestCase):
    def test_all_five_career_assessments_unique_and_scored(self):
        self.register_user()

        expected_slugs = [
            "software-developer",
            "data-scientist",
            "ai-ml-engineer",
            "web-developer",
            "ui-ux-designer",
        ]
        self.assertEqual(set(skillmap_app.CAREERS.keys()), set(expected_slugs))
        self.assertEqual(set(skillmap_app.CAREER_QUESTIONS.keys()), set(expected_slugs))

        seen_questions = set()
        pattern = [4, 3, 2, 1, 4, 3, 2, 1, 4, 3]

        for slug in expected_slugs:
            career = skillmap_app.CAREERS[slug]
            questions = skillmap_app.CAREER_QUESTIONS[slug]
            self.assertEqual(len(questions), 10)
            self.assertEqual({q["category"] for q in questions}, set(career["skills"]))

            for q in questions:
                self.assertNotIn(q["question"], seen_questions)
                seen_questions.add(q["question"])

            resp_get = self.client.get(f"/assessment/{slug}")
            self.assertEqual(resp_get.status_code, 200)
            html = resp_get.get_data(as_text=True)
            self.assertIn("There are 10 questions.", html)
            self.assertIn("0 of 10 answered", html)
            self.assertIn("Question 10 of 10", html)

            # Incomplete POST rejected
            incomplete = {"csrf_token": self.extract_csrf(html)}
            for i in range(9):
                incomplete[f"q{i}"] = "3"
            r_inc = self.client.post(f"/assessment/{slug}", data=incomplete, follow_redirects=True)
            self.assertIn("Please answer every question.", r_inc.get_data(as_text=True))

            # Complete POST scored accurately
            complete = {"csrf_token": self.extract_csrf(r_inc.get_data(as_text=True))}
            cat_totals, cat_counts = {}, {}
            for i, q in enumerate(questions):
                complete[f"q{i}"] = str(pattern[i])
                cat = q["category"]
                cat_totals[cat] = cat_totals.get(cat, 0) + pattern[i]
                cat_counts[cat] = cat_counts.get(cat, 0) + 1
            expected_cats = {c: round(cat_totals[c] / cat_counts[c] * 25) for c in cat_totals}
            expected_score = round(
                sum(expected_cats[s] * w for s, w in career["weights"].items())
                / sum(100 * w for w in career["weights"].values())
                * 100
            )

            r_post = self.client.post(f"/assessment/{slug}", data=complete, follow_redirects=True)
            self.assertEqual(r_post.status_code, 200)
            res_html = r_post.get_data(as_text=True)
            self.assertIn(f"{expected_score}%", res_html)
            for skill in career["skills"]:
                self.assertIn(skill, res_html)
                self.assertIn(f"{expected_cats[skill]}%", res_html)

        # Dashboard and history show proper career names (not "Ai Ml Engineer")
        dash_html = self.client.get("/dashboard").get_data(as_text=True)
        self.assertIn("AI/ML Engineer", dash_html)
        self.assertIn("UI/UX Designer", dash_html)
        self.assertNotIn("Ai Ml Engineer", dash_html)
        self.assertNotIn("Ui Ux Designer", dash_html)

        hist_html = self.client.get("/history").get_data(as_text=True)
        for slug in expected_slugs:
            self.assertIn(skillmap_app.CAREERS[slug]["name"], hist_html)

    def test_recommendations_and_unknown_career_slug_handling(self):
        # Empty profile -> Explore Path
        recs_empty = skillmap_app.recommend_careers({"interests": "", "skills": "", "branch": "", "goal": ""})
        self.assertTrue(all(r["match_score"] == 0 and r["match_label"] == "Explore Path" for r in recs_empty))

        # Word-boundary matching avoids substring false positive ("ai" in "email")
        recs_sub = skillmap_app.recommend_careers({"interests": "email detail", "skills": "", "branch": "", "goal": ""})
        ai_rec = next(r for r in recs_sub if r["slug"] == "ai-ml-engineer")
        self.assertEqual(ai_rec["match_score"], 0)

        # Multi-field + assessment recommendation ranking
        recs_ux = skillmap_app.recommend_careers(
            {"interests": "user experience", "skills": "Figma, Wireframe", "branch": "Design", "goal": "Product Design"},
            assessments=[{"career": "ui-ux-designer", "score": 80}],
        )
        self.assertEqual(recs_ux[0]["slug"], "ui-ux-designer")
        self.assertEqual(recs_ux[0]["match_label"], "Strong Match")
        self.assertIn("Latest assessment score: 80%", recs_ux[0]["reason"])

        # Unknown slug in routes -> 404
        self.register_user()
        for bad_path in ["/career/unknown", "/assessment/unknown", "/roadmap/unknown"]:
            resp = self.client.get(bad_path)
            self.assertEqual(resp.status_code, 404)
            self.assertIn("Oops! Page Not Found.", resp.get_data(as_text=True))

        # Stored unknown career slug in history/result renders safely
        conn = sqlite3.connect(self.db_path)
        cur = conn.execute(
            "INSERT INTO assessments (user_id, career, score, answers, category_scores, created_at) "
            "VALUES (1, 'legacy-cloud-role', 72, '{}', ?, '28 Dec 2026, 09:00 PM')",
            (json.dumps({"Cloud": 80, "Security": 55}),),
        )
        legacy_id = cur.lastrowid
        conn.commit()
        conn.close()

        hist_html = self.client.get("/history").get_data(as_text=True)
        self.assertIn("Legacy Cloud Role", hist_html)
        res_resp = self.client.get(f"/assessment-result/{legacy_id}")
        self.assertEqual(res_resp.status_code, 200)
        res_html = res_resp.get_data(as_text=True)
        self.assertIn("Legacy Cloud Role", res_html)
        self.assertNotIn("/roadmap/legacy-cloud-role", res_html)


class TestRoadmapMentorErrorsAndStartup(SkillmapTestCase):
    def test_personalized_roadmap_and_ajax_persistence(self):
        self.register_user()

        # Submit assessment with weak Database (25%) and Programming (50%)
        assess_html = self.client.get("/assessment/web-developer").get_data(as_text=True)
        form_data = {"csrf_token": self.extract_csrf(assess_html)}
        for i, q in enumerate(skillmap_app.CAREER_QUESTIONS["web-developer"]):
            if q["category"] == "Database":
                form_data[f"q{i}"] = "1"
            elif q["category"] == "Programming":
                form_data[f"q{i}"] = "2"
            else:
                form_data[f"q{i}"] = "4"
        self.client.post("/assessment/web-developer", data=form_data)

        roadmap_html = self.client.get("/roadmap/web-developer").get_data(as_text=True)
        self.assertIn("Priority Focus: Database", roadmap_html)
        self.assertIn("Priority Focus: Programming", roadmap_html)
        self.assertLess(roadmap_html.index(">Database</h3>"), roadmap_html.index(">Backend</h3>"))
        self.assertLess(roadmap_html.index(">Backend</h3>"), roadmap_html.index(">HTML</h3>"))

        # AJAX milestone toggle
        csrf = self.extract_csrf(roadmap_html)
        r_ajax = self.client.post(
            "/roadmap/web-developer",
            data={"csrf_token": csrf, "task": "Database", "completed": "1"},
            headers={"X-Requested-With": "fetch", "Accept": "application/json"},
        )
        self.assertEqual(r_ajax.status_code, 200)
        self.assertEqual(r_ajax.get_json()["percentage"], 17)

        # Invalid milestone via AJAX -> 400
        r_bad = self.client.post(
            "/roadmap/web-developer",
            data={"csrf_token": csrf, "task": "Invalid Task", "completed": "1"},
            headers={"X-Requested-With": "fetch", "Accept": "application/json"},
        )
        self.assertEqual(r_bad.status_code, 400)

        # Persisted after reload
        self.assertIn("1 of 6 milestones completed.", self.client.get("/roadmap/web-developer").get_data(as_text=True))

    def test_personalized_mentor_prg_history_limit_and_clear_chat(self):
        self.register_user()

        # Empty profile does not assume Python/C++/DSA
        r_post = self.client.post(
            "/mentor",
            data={"csrf_token": self.get_csrf("/mentor"), "question": "Which career should I choose?"},
            follow_redirects=False,
        )
        self.assertEqual(r_post.status_code, 302)
        m_html = self.client.get("/mentor").get_data(as_text=True)
        self.assertNotIn("Python, C++, and DSA", m_html)

        # History limit (5 turns)
        for idx in range(1, 7):
            self.client.post(
                "/mentor",
                data={"csrf_token": self.get_csrf("/mentor"), "question": f"Msg {idx}: python"},
                follow_redirects=True,
            )
        m_capped = self.client.get("/mentor").get_data(as_text=True)
        self.assertNotIn("Msg 1:", m_capped)
        self.assertIn("Msg 6:", m_capped)

        # Clear Chat leaves user authenticated
        r_clear = self.client.post(
            "/mentor/clear",
            data={"csrf_token": self.extract_csrf(m_capped)},
            follow_redirects=True,
        )
        self.assertEqual(r_clear.status_code, 200)
        self.assertIn("Mentor chat history cleared.", r_clear.get_data(as_text=True))
        self.assertNotIn("Msg 6:", r_clear.get_data(as_text=True))
        self.assertEqual(self.client.get("/dashboard").status_code, 200)

    def test_custom_404_500_navigation_and_fresh_import_db_init(self):
        # Broken #features anchor fixed on login/register
        for path in ["/login", "/register"]:
            html = self.client.get(path).get_data(as_text=True)
            self.assertIn('href="/#features"', html)

        # 404 handler
        r_404 = self.client.get("/no-such-page")
        self.assertEqual(r_404.status_code, 404)
        self.assertIn("Oops! Page Not Found.", r_404.get_data(as_text=True))

        # 500 handler without leaking internals
        skillmap_app.app.config["TESTING"] = False
        skillmap_app.app.config["PROPAGATE_EXCEPTIONS"] = False
        self.register_user()
        orig_rec = skillmap_app.recommend_careers

        def _boom(*_args, **_kwargs):
            raise RuntimeError("INTERNAL_EXCEPTION_SECRET")

        skillmap_app.recommend_careers = _boom
        try:
            r_500 = self.client.get("/dashboard")
        finally:
            skillmap_app.recommend_careers = orig_rec

        self.assertEqual(r_500.status_code, 500)
        html_500 = r_500.get_data(as_text=True)
        self.assertIn("Something Went Wrong.", html_500)
        self.assertNotIn("INTERNAL_EXCEPTION_SECRET", html_500)

        # Fresh module import (Gunicorn-compatible DB init)
        project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with tempfile.TemporaryDirectory() as fresh_dir:
            shutil.copyfile(os.path.join(project_root, "app.py"), os.path.join(fresh_dir, "app.py"))
            shutil.copytree(os.path.join(project_root, "templates"), os.path.join(fresh_dir, "templates"))
            shutil.copytree(os.path.join(project_root, "static"), os.path.join(fresh_dir, "static"))

            res = subprocess.run(
                [sys.executable, "-c", "import app"],
                cwd=fresh_dir,
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, res.stderr)
            conn = sqlite3.connect(os.path.join(fresh_dir, "skillmap.db"))
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            conn.close()
            self.assertTrue({"users", "profiles", "assessments", "roadmap_progress"}.issubset(tables))


class TestVisualAnalyticsUpgrade(SkillmapTestCase):
    def _extract_json_script(self, html, script_id):
        pattern = rf'<script[^>]*id="{re.escape(script_id)}"[^>]*>(.*?)</script>'
        match = re.search(pattern, html, re.DOTALL)
        self.assertIsNotNone(match, f"Missing JSON script #{script_id}")
        return json.loads(match.group(1))

    def test_dashboard_empty_and_populated_analytics(self):
        self.register_user()

        # Empty state for brand-new user (no fabricated scores)
        dash_empty = self.client.get("/dashboard").get_data(as_text=True)
        self.assertIn("No skill distribution data yet.", dash_empty)
        self.assertIn("0 / 5 Assessed", dash_empty)
        career_bars_empty = self._extract_json_script(dash_empty, "dashboard-career-bars-data")
        self.assertEqual(len(career_bars_empty), 5)
        self.assertTrue(all(not item["assessed"] and item["score"] is None for item in career_bars_empty))

        # Submit one assessment (data-scientist) and mark one roadmap milestone
        assess_html = self.client.get("/assessment/data-scientist").get_data(as_text=True)
        form_data = {"csrf_token": self.extract_csrf(assess_html)}
        for i, q in enumerate(skillmap_app.CAREER_QUESTIONS["data-scientist"]):
            form_data[f"q{i}"] = "4" if q["category"] in ("Programming", "Data Analysis") else "2"
        r_res = self.client.post("/assessment/data-scientist", data=form_data, follow_redirects=True)
        res_html = r_res.get_data(as_text=True)

        # Result page chart payloads & readiness summary
        self.assertIn("Career Readiness Summary", res_html)
        self.assertIn("Personalized Recommendations", res_html)
        radar_json = self._extract_json_script(res_html, "result-radar-data")
        bars_json = self._extract_json_script(res_html, "result-bars-data")
        self.assertEqual(len(radar_json), 4)
        self.assertEqual(len(bars_json), 4)

        # Dashboard now reflects real data for 1 assessed career and 4 unassessed
        dash_pop = self.client.get("/dashboard").get_data(as_text=True)
        self.assertIn("1 / 5 Assessed", dash_pop)
        skill_radar = self._extract_json_script(dash_pop, "dashboard-skill-radar-data")
        self.assertEqual(len(skill_radar), 4)
        career_bars = self._extract_json_script(dash_pop, "dashboard-career-bars-data")
        assessed_items = [c for c in career_bars if c["assessed"]]
        unassessed_items = [c for c in career_bars if not c["assessed"]]
        self.assertEqual(len(assessed_items), 1)
        self.assertEqual(assessed_items[0]["slug"], "data-scientist")
        self.assertEqual(len(unassessed_items), 4)
        self.assertTrue(all(c["score"] is None for c in unassessed_items))

        # Careers comparison & detail page
        careers_html = self.client.get("/careers").get_data(as_text=True)
        self.assertIn("Career Score Comparison", careers_html)
        self.assertIn("1 of 5 Assessed", careers_html)
        self.assertIn("Not Assessed", careers_html)
        cmp_json = self._extract_json_script(careers_html, "careers-comparison-data")
        self.assertEqual(len(cmp_json), 5)

        detail_html = self.client.get("/career/data-scientist").get_data(as_text=True)
        self.assertIn("Latest Assessment", detail_html)
        detail_unassessed = self.client.get("/career/web-developer").get_data(as_text=True)
        self.assertIn("Not Assessed", detail_unassessed)

        # Roadmap analytics + AJAX skill_progress & pending_count
        rm_html = self.client.get("/roadmap/data-scientist").get_data(as_text=True)
        self.assertIn('id="roadmap-donut-chart"', rm_html)
        self.assertIn('id="roadmap-skill-progress"', rm_html)
        self.assertIn("Priority Skills to Strengthen", rm_html)

        csrf = self.extract_csrf(rm_html)
        r_ajax = self.client.post(
            "/roadmap/data-scientist",
            data={"csrf_token": csrf, "task": "Statistics", "completed": "1"},
            headers={"X-Requested-With": "fetch", "Accept": "application/json"},
        )
        self.assertEqual(r_ajax.status_code, 200)
        payload = r_ajax.get_json()
        self.assertEqual(payload["completed_count"], 1)
        self.assertEqual(payload["pending_count"], 5)
        stat_skill = next(s for s in payload["skill_progress"] if s["skill"] == "Statistics")
        self.assertEqual(stat_skill["percentage"], 100)


if __name__ == "__main__":
    unittest.main()
