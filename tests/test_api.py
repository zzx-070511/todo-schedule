"""todo日程表 自动化单元测试。"""

from __future__ import annotations

import io
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path

from backend import create_app
from backend.reminder_service import run_reminder_check
from backend.repositories import ImportantDayRepository, SettingRepository, TaskRepository


class Stage1ApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "test.db"
        self.app = create_app(db_path=self.db_path, start_scheduler=False)
        self.client = self.app.test_client()

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_health_and_index(self) -> None:
        resp = self.client.get("/api/health")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.get_json()["status"], "ok")

        index_resp = self.client.get("/")
        self.assertEqual(index_resp.status_code, 200)
        self.assertIn("todo日程表", index_resp.get_data(as_text=True))

    def test_task_crud_and_default_reminder(self) -> None:
        # 重要象限 + 截止日期 => 默认开启提醒
        create_resp = self.client.post(
            "/api/tasks",
            json={
                "title": "准备答辩 PPT",
                "notes": "包含系统架构和演示截图",
                "quadrant": "urgent_important",
                "due_date": "2027-01-10",
                "due_time": "14:30",
            },
        )
        self.assertEqual(create_resp.status_code, 201)
        task = create_resp.get_json()["task"]
        self.assertTrue(task["reminder_enabled"])
        task_id = task["id"]

        # 不重要象限默认不开启提醒
        low_resp = self.client.post(
            "/api/tasks",
            json={
                "title": "整理下载文件夹",
                "quadrant": "not_urgent_not_important",
                "due_date": "2027-01-10",
            },
        )
        self.assertEqual(low_resp.status_code, 201)
        self.assertFalse(low_resp.get_json()["task"]["reminder_enabled"])

        # 校验：只有时间点没有日期应返回 400
        bad_resp = self.client.post(
            "/api/tasks",
            json={"title": "错误任务", "quadrant": "urgent_important", "due_time": "09:00"},
        )
        self.assertEqual(bad_resp.status_code, 400)

        # 完成并重新打开任务
        done_resp = self.client.patch(f"/api/tasks/{task_id}", json={"status": "done"})
        self.assertEqual(done_resp.status_code, 200)
        self.assertIsNotNone(done_resp.get_json()["task"]["completed_at"])

        reopen_resp = self.client.patch(f"/api/tasks/{task_id}", json={"status": "todo"})
        self.assertEqual(reopen_resp.status_code, 200)
        self.assertIsNone(reopen_resp.get_json()["task"]["completed_at"])

        # 移动象限并搜索
        move_resp = self.client.patch(f"/api/tasks/{task_id}", json={"quadrant": "not_urgent_important"})
        self.assertEqual(move_resp.status_code, 200)
        self.assertEqual(move_resp.get_json()["task"]["quadrant"], "not_urgent_important")

        search_resp = self.client.get("/api/tasks?q=答辩")
        self.assertEqual(len(search_resp.get_json()["tasks"]), 1)

        # 删除
        del_resp = self.client.delete(f"/api/tasks/{task_id}")
        self.assertEqual(del_resp.status_code, 200)
        self.assertEqual(self.client.get(f"/api/tasks/{task_id}").status_code, 404)

    def test_due_date_change_resets_reminded_flags(self) -> None:
        repo = TaskRepository(self.db_path)
        task = repo.create_task(
            {
                "title": "交房租",
                "quadrant": "urgent_important",
                "due_date": "2027-02-01",
                "due_time": "10:00",
            }
        )
        from backend.db import get_connection

        conn = get_connection(self.db_path)
        with conn:
            conn.execute(
                "UPDATE tasks SET reminded_1d_at = '2027-01-31 10:00:00', reminded_1h_at = '2027-02-01 09:00:00' WHERE id = ?",
                (task["id"],),
            )
        conn.close()

        # 仅改标题不重置
        unchanged = repo.update_task(task["id"], {"title": "交本月房租"})
        self.assertIsNotNone(unchanged["reminded_1d_at"])
        self.assertIsNotNone(unchanged["reminded_1h_at"])

        # 改截止时间应自动重置
        reset_task = repo.update_task(task["id"], {"due_date": "2027-02-05"})
        self.assertIsNone(reset_task["reminded_1d_at"])
        self.assertIsNone(reset_task["reminded_1h_at"])

    def test_important_days_and_calendar_sync(self) -> None:
        # 使用固定日期测试倒计时、正计时、当天和 2 月 29 日每年重复
        repo = ImportantDayRepository(self.db_path)
        today = date(2027, 1, 15)

        countdown = repo.create_important_day(
            {"title": "项目上线", "target_date": "2027-01-25", "mode": "auto"},
            today=today,
        )
        self.assertEqual(countdown["effective_mode"], "countdown")
        self.assertEqual(countdown["days_diff"], 10)
        self.assertEqual(countdown["display_text"], "还有 10 天")

        countup = repo.create_important_day(
            {"title": "入职纪念日", "target_date": "2027-01-05", "mode": "countup"},
            today=today,
        )
        self.assertEqual(countup["effective_mode"], "countup")
        self.assertEqual(countup["abs_days"], 10)
        self.assertEqual(countup["inclusive_days"], 11)
        self.assertIn("已过去 10 天", countup["display_text"])

        today_item = repo.create_important_day(
            {"title": "发版日", "target_date": "2027-01-15", "mode": "auto"},
            today=today,
        )
        self.assertEqual(today_item["display_text"], "就是今天！")

        leap_item = repo.create_important_day(
            {"title": "闰日生日", "target_date": "2024-02-29", "mode": "auto", "repeat_yearly": True},
            today=date(2027, 2, 1),
        )
        # 2027 不是闰年，应安全回退到 2027-02-28
        self.assertEqual(leap_item["effective_target_date"], "2027-02-28")
        self.assertEqual(leap_item["effective_mode"], "countdown")

        feb_items = repo.list_important_days_for_month(2027, 2, today=date(2027, 2, 1))
        self.assertEqual(len(feb_items), 1)
        self.assertEqual(feb_items[0]["calendar_date"], "2027-02-28")

        # 测试日历与四象限数据互通
        self.client.post(
            "/api/tasks",
            json={
                "title": "月度复盘",
                "quadrant": "not_urgent_important",
                "due_date": "2027-02-28",
            },
        )
        cal_resp = self.client.get("/api/calendar?year=2027&month=2")
        self.assertEqual(cal_resp.status_code, 200)
        days = cal_resp.get_json()["days"]
        self.assertIn("2027-02-28", days)
        self.assertEqual(len(days["2027-02-28"]["tasks"]), 1)
        self.assertEqual(len(days["2027-02-28"]["important_days"]), 1)

        # 测试重要日 API 增删改查
        api_create = self.client.post(
            "/api/important-days",
            json={"title": "考试日", "target_date": "2027-06-07", "mode": "countdown"},
        )
        self.assertEqual(api_create.status_code, 201)
        imp_id = api_create.get_json()["important_day"]["id"]
        self.assertEqual(self.client.patch(f"/api/important-days/{imp_id}", json={"title": "高考"}).status_code, 200)
        self.assertEqual(self.client.delete(f"/api/important-days/{imp_id}").status_code, 200)


class Stage2ReminderTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "test_reminder.db"
        self.app = create_app(db_path=self.db_path, start_scheduler=False)
        self.client = self.app.test_client()
        self.task_repo = TaskRepository(self.db_path)
        self.setting_repo = SettingRepository(self.db_path)

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def _enable_email_settings(self) -> None:
        self.setting_repo.update_settings(
            {
                "email_enabled": True,
                "smtp_provider": "qq",
                "smtp_host": "smtp.qq.com",
                "smtp_port": 465,
                "smtp_use_ssl": True,
                "smtp_user": "sender@qq.com",
                "smtp_password": "fake-auth-code",
                "recipient_email": "receiver@163.com",
                "date_only_reminder_hour": "09:00",
            }
        )

    def test_date_only_task_reminds_once_day_before(self) -> None:
        self._enable_email_settings()
        self.task_repo.create_task(
            {
                "title": "提交实验报告",
                "quadrant": "urgent_important",
                "due_date": "2027-03-10",
            }
        )
        sent_emails = []

        def fake_sender(cfg, subject, body, to_email):
            sent_emails.append((subject, body, to_email))
            return True, ""

        # 前 2 天：不触发
        r1 = run_reminder_check(self.db_path, now=datetime(2027, 3, 8, 12, 0), email_sender=fake_sender)
        self.assertEqual(len(r1), 0)

        # 前 1 天 08:59：未到默认 09:00，不触发
        r2 = run_reminder_check(self.db_path, now=datetime(2027, 3, 9, 8, 59), email_sender=fake_sender)
        self.assertEqual(len(r2), 0)

        # 前 1 天 09:00：触发 1 次
        r3 = run_reminder_check(self.db_path, now=datetime(2027, 3, 9, 9, 0), email_sender=fake_sender)
        self.assertEqual(len(r3), 1)
        self.assertEqual(r3[0]["kind"], "reminder_1d")
        self.assertEqual(r3[0]["email_status"], "sent")
        self.assertEqual(len(sent_emails), 1)
        self.assertEqual(sent_emails[0][2], "receiver@163.com")

        # 当天临近也不再触发第二次（因为无具体时间点）
        r4 = run_reminder_check(self.db_path, now=datetime(2027, 3, 10, 23, 0), email_sender=fake_sender)
        self.assertEqual(len(r4), 0)
        self.assertEqual(len(sent_emails), 1)

    def test_timed_task_reminds_1d_and_1h(self) -> None:
        self._enable_email_settings()
        self.task_repo.create_task(
            {
                "title": "小组线上会议",
                "quadrant": "not_urgent_important",
                "due_date": "2027-03-10",
                "due_time": "15:00",
            }
        )
        sent_emails = []

        def fake_sender(cfg, subject, body, to_email):
            sent_emails.append(subject)
            return True, ""

        # 前 1 天 14:59 不触发
        self.assertEqual(
            len(run_reminder_check(self.db_path, now=datetime(2027, 3, 9, 14, 59), email_sender=fake_sender)),
            0,
        )
        # 前 1 天 15:00 触发 reminder_1d
        r_1d = run_reminder_check(self.db_path, now=datetime(2027, 3, 9, 15, 0), email_sender=fake_sender)
        self.assertEqual(len(r_1d), 1)
        self.assertEqual(r_1d[0]["kind"], "reminder_1d")

        # 重复扫描不重发
        self.assertEqual(
            len(run_reminder_check(self.db_path, now=datetime(2027, 3, 9, 16, 0), email_sender=fake_sender)),
            0,
        )

        # 前 1 小时 14:00 触发 reminder_1h
        r_1h = run_reminder_check(self.db_path, now=datetime(2027, 3, 10, 14, 0), email_sender=fake_sender)
        self.assertEqual(len(r_1h), 1)
        self.assertEqual(r_1h[0]["kind"], "reminder_1h")
        self.assertEqual(len(sent_emails), 2)

        # 再次扫描不重发
        self.assertEqual(
            len(run_reminder_check(self.db_path, now=datetime(2027, 3, 10, 14, 30), email_sender=fake_sender)),
            0,
        )

    def test_late_created_timed_task_sends_single_1h_reminder(self) -> None:
        self._enable_email_settings()
        task = self.task_repo.create_task(
            {
                "title": "临时面试",
                "quadrant": "urgent_important",
                "due_date": "2027-03-10",
                "due_time": "15:00",
            }
        )
        sent = []

        def fake_sender(cfg, subject, body, to_email):
            sent.append(subject)
            return True, ""

        r1 = run_reminder_check(self.db_path, now=datetime(2027, 3, 10, 14, 20), email_sender=fake_sender)
        self.assertEqual(len(r1), 1)
        self.assertEqual(r1[0]["kind"], "reminder_1h")
        self.assertEqual(len(sent), 1)

        # 验证 reminded_1d_at 与 reminded_1h_at 均已标记
        refreshed = self.task_repo.get_task(task["id"])
        self.assertIsNotNone(refreshed["reminded_1d_at"])
        self.assertIsNotNone(refreshed["reminded_1h_at"])

        # 后续扫描不会再补发 1d
        r2 = run_reminder_check(self.db_path, now=datetime(2027, 3, 10, 14, 40), email_sender=fake_sender)
        self.assertEqual(len(r2), 0)

    def test_done_task_never_reminds_and_email_failure_is_recorded(self) -> None:
        self._enable_email_settings()
        done_task = self.task_repo.create_task(
            {
                "title": "已完成的作业",
                "quadrant": "urgent_important",
                "due_date": "2027-03-10",
                "status": "done",
            }
        )
        self.assertEqual(done_task["status"], "done")

        self.task_repo.create_task(
            {
                "title": "未完成的作业",
                "quadrant": "urgent_important",
                "due_date": "2027-03-10",
            }
        )

        def fail_sender(cfg, subject, body, to_email):
            return False, "授权码错误"

        triggered = run_reminder_check(self.db_path, now=datetime(2027, 3, 9, 10, 0), email_sender=fail_sender)
        self.assertEqual(len(triggered), 1)
        self.assertEqual(triggered[0]["email_status"], "failed")
        self.assertEqual(triggered[0]["email_error"], "授权码错误")

    def test_settings_masking_and_notification_read_api(self) -> None:
        put_resp = self.client.put(
            "/api/settings",
            json={
                "email_enabled": True,
                "smtp_provider": "163",
                "smtp_host": "smtp.163.com",
                "smtp_port": 465,
                "smtp_use_ssl": True,
                "smtp_user": "me@163.com",
                "smtp_password": "secret-password",
                "recipient_email": "me@163.com",
            },
        )
        self.assertEqual(put_resp.status_code, 200)
        pub = put_resp.get_json()["settings"]
        self.assertNotIn("smtp_password", pub)
        self.assertTrue(pub["smtp_password_set"])

        # 留空密码更新其他字段，不应清空原有密码
        keep_resp = self.client.put(
            "/api/settings",
            json={"smtp_password": "", "date_only_reminder_hour": "08:30"},
        )
        self.assertEqual(keep_resp.status_code, 200)
        self.assertTrue(keep_resp.get_json()["settings"]["smtp_password_set"])
        self.assertEqual(self.setting_repo.get_settings()["smtp_password"], "secret-password")

        # 触发一条应用内提醒并测试已读接口
        self.client.put("/api/settings", json={"email_enabled": False})
        self.task_repo.create_task(
            {
                "title": "立刻提醒的任务",
                "quadrant": "urgent_important",
                "due_date": "2020-01-01",
            }
        )
        check_resp = self.client.post("/api/reminders/check-now")
        self.assertEqual(check_resp.status_code, 200)
        self.assertEqual(check_resp.get_json()["triggered_count"], 1)

        list_resp = self.client.get("/api/notifications")
        self.assertEqual(list_resp.status_code, 200)
        self.assertEqual(list_resp.get_json()["unread_count"], 1)
        notif_id = list_resp.get_json()["notifications"][0]["id"]

        read_resp = self.client.post(f"/api/notifications/{notif_id}/read")
        self.assertEqual(read_resp.status_code, 200)
        self.assertEqual(read_resp.get_json()["unread_count"], 0)


class Stage3FeatureTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "test_stage3.db"
        self.app = create_app(db_path=self.db_path, start_scheduler=False)
        self.client = self.app.test_client()

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_repeat_task_auto_creates_next_occurrence(self) -> None:
        create_resp = self.client.post(
            "/api/tasks",
            json={
                "title": "写周报",
                "quadrant": "not_urgent_important",
                "due_date": "2027-01-31",
                "repeat_rule": "monthly",
            },
        )
        self.assertEqual(create_resp.status_code, 201)
        task = create_resp.get_json()["task"]
        self.assertEqual(task["repeat_rule"], "monthly")

        done_resp = self.client.patch(f"/api/tasks/{task['id']}", json={"status": "done"})
        self.assertEqual(done_resp.status_code, 200)
        body = done_resp.get_json()
        self.assertEqual(body["task"]["status"], "done")
        next_task = body["next_task"]
        self.assertIsNotNone(next_task)
        self.assertEqual(next_task["status"], "todo")
        # 2027-01-31 的下个月回退到 2027-02-28
        self.assertEqual(next_task["due_date"], "2027-02-28")
        self.assertEqual(next_task["repeat_rule"], "monthly")

    def test_important_day_icon_auto_match_and_override(self) -> None:
        auto_resp = self.client.post(
            "/api/important-days",
            json={"title": "恋爱周年纪念日", "target_date": "2026-10-15", "mode": "countup"},
        )
        self.assertEqual(auto_resp.status_code, 201)
        imp = auto_resp.get_json()["important_day"]
        self.assertEqual(imp["resolved_icon"], "heart")
        self.assertIn("heart.png", imp["icon_url"])

        override_resp = self.client.patch(f"/api/important-days/{imp['id']}", json={"icon": "cake"})
        self.assertEqual(override_resp.status_code, 200)
        self.assertEqual(override_resp.get_json()["important_day"]["resolved_icon"], "cake")

    def test_calendar_includes_holiday_cn_data(self) -> None:
        cal_resp = self.client.get("/api/calendar?year=2026&month=10")
        self.assertEqual(cal_resp.status_code, 200)
        holidays = cal_resp.get_json()["holidays"]
        self.assertIn("2026-10-01", holidays)
        self.assertTrue(holidays["2026-10-01"]["is_off_day"])
        self.assertEqual(holidays["2026-10-01"]["name"], "国庆节")

    def test_themes_and_custom_bg_upload_and_delete(self) -> None:
        themes_resp = self.client.get("/api/themes")
        self.assertEqual(themes_resp.status_code, 200)
        themes_list = themes_resp.get_json()["themes"]
        ids = [t["id"] for t in themes_list]
        for expected in ("minimal", "puppy", "ink_cat", "seal", "capybara", "starry"):
            self.assertIn(expected, ids)

        minimal = next(t for t in themes_list if t["id"] == "minimal")
        self.assertFalse(minimal["has_art"])

        for art_theme in ("puppy", "ink_cat", "capybara", "seal", "starry"):
            theme_obj = next(t for t in themes_list if t["id"] == art_theme)
            self.assertTrue(theme_obj["has_art"])
            self.assertFalse(theme_obj["is_placeholder"])
            for idx, q in enumerate(
                ("urgent_important", "not_urgent_important", "urgent_not_important", "not_urgent_not_important"),
                start=1,
            ):
                self.assertIn(q, theme_obj["art_urls"])
                self.assertIn(f"q{idx}.jpg", theme_obj["art_urls"][q])

        # 上传本地自定义背景图
        fake_png = b"\x89PNG\r\n\x1a\nfakebytes"
        up_resp = self.client.post(
            "/api/themes/custom-bg/urgent_important",
            data={"file": (io.BytesIO(fake_png), "mybg.png")},
            content_type="multipart/form-data",
        )
        self.assertEqual(up_resp.status_code, 200)
        self.assertTrue(up_resp.get_json()["ok"])

        get_bg = self.client.get("/api/themes/custom-bg/urgent_important")
        self.assertEqual(get_bg.status_code, 200)
        self.assertEqual(get_bg.data, fake_png)
        get_bg.close()

        del_bg = self.client.delete("/api/themes/custom-bg/urgent_important")
        self.assertEqual(del_bg.status_code, 200)
        self.assertTrue(del_bg.get_json()["removed"])

    def test_backup_export_hides_password_and_import_restores(self) -> None:
        self.client.put("/api/settings", json={"smtp_password": "top-secret-password", "theme": "ink_cat", "bg_opacity": 40})
        self.client.post("/api/tasks", json={"title": "导出测试任务", "quadrant": "urgent_important"})
        self.client.post("/api/important-days", json={"title": "妈妈生日", "target_date": "2027-05-10"})

        exp_resp = self.client.get("/api/backup/export")
        self.assertEqual(exp_resp.status_code, 200)
        raw_text = exp_resp.get_data(as_text=True)
        self.assertNotIn("top-secret-password", raw_text)
        backup = exp_resp.get_json()
        self.assertEqual(len(backup["tasks"]), 1)
        self.assertEqual(backup["appearance"]["theme"], "ink_cat")

        imp_resp = self.client.post("/api/backup/import", json={"mode": "replace", "data": backup})
        self.assertEqual(imp_resp.status_code, 200)
        self.assertEqual(imp_resp.get_json()["imported_tasks"], 1)
        self.assertEqual(imp_resp.get_json()["imported_important_days"], 1)

    def test_frozen_path_config_and_holidays_resource(self) -> None:
        from backend.config import APP_ROOT_DIR, RESOURCE_DIR
        from backend.holidays import HOLIDAYS_FILE

        self.assertTrue(RESOURCE_DIR.exists())
        self.assertTrue(APP_ROOT_DIR.exists())
        self.assertTrue(HOLIDAYS_FILE.exists())


class Stage4VersionUpdateTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "test_stage4.db"
        self.app = create_app(db_path=self.db_path, start_scheduler=False)
        self.client = self.app.test_client()

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_version_compare_logic(self) -> None:
        from backend.update_service import compare_versions

        self.assertEqual(compare_versions("0.10.0", "0.9.0"), 1)
        self.assertEqual(compare_versions("v0.5.0", "0.5.0"), 0)
        self.assertEqual(compare_versions("0.5.0", "0.5.0-beta"), 1)
        self.assertEqual(compare_versions("0.5.0-beta.1", "0.5.0"), -1)
        self.assertEqual(compare_versions("0.4.9", "0.5.0"), -1)

    def test_check_for_updates_scenarios(self) -> None:
        from backend.update_service import check_for_updates, clear_update_cache

        clear_update_cache()

        # 1. 发现新版且含 .exe 下载附件
        def fake_new(url):
            return 200, {
                "tag_name": "v0.6.0",
                "name": "v0.6.0 新功能版",
                "body": "- 新增快捷识图\n- 修复小问题",
                "published_at": "2027-01-05T10:00:00Z",
                "html_url": "https://github.com/zzx-seabao/todo-schedule/releases/tag/v0.6.0",
                "assets": [
                    {"name": "notes.txt", "browser_download_url": "https://example.com/notes.txt"},
                    {"name": "todo日程表.exe", "browser_download_url": "https://example.com/todo.exe"},
                ],
            }

        res_new = check_for_updates(current_version="0.5.0", fetcher=fake_new)
        self.assertTrue(res_new["has_update"])
        self.assertEqual(res_new["status"], "update_available")
        self.assertEqual(res_new["latest_version"], "0.6.0")
        self.assertEqual(res_new["asset_download_url"], "https://example.com/todo.exe")

        # 2. 已是最新版本
        def fake_same(url):
            return 200, {"tag_name": "v0.5.0", "name": "v0.5.0", "assets": []}

        res_same = check_for_updates(current_version="0.5.0", fetcher=fake_same)
        self.assertFalse(res_same["has_update"])
        self.assertEqual(res_same["status"], "up_to_date")

        # 3. /latest 返回 404，回退列表且找到 prerelease
        def fake_fallback_pre(url):
            if url.endswith("/latest"):
                return 404, None
            return 200, [
                {"draft": True, "tag_name": "v9.9.9"},
                {
                    "draft": False,
                    "prerelease": True,
                    "tag_name": "v0.6.0-beta",
                    "name": "测试版",
                    "assets": [{"name": "app.zip", "browser_download_url": "https://example.com/app.zip"}],
                },
            ]

        res_pre = check_for_updates(current_version="0.5.0", fetcher=fake_fallback_pre)
        self.assertTrue(res_pre["has_update"])
        self.assertEqual(res_pre["latest_version"], "0.6.0-beta")
        self.assertEqual(res_pre["asset_download_url"], "https://example.com/app.zip")

        # 4. 空发布列表返回 no_release
        def fake_empty(url):
            if url.endswith("/latest"):
                return 404, None
            return 200, []

        res_empty = check_for_updates(current_version="0.5.0", fetcher=fake_empty)
        self.assertFalse(res_empty["has_update"])
        self.assertEqual(res_empty["status"], "no_release")

        # 5. 网络异常友好降级
        def fake_err(url):
            raise OSError("network unreachable")

        res_err = check_for_updates(current_version="0.5.0", fetcher=fake_err)
        self.assertFalse(res_err["has_update"])
        self.assertEqual(res_err["status"], "error")

    def test_version_and_health_endpoints(self) -> None:
        health = self.client.get("/api/health").get_json()
        self.assertEqual(health["version"], "0.5.0")

        ver_resp = self.client.get("/api/version")
        self.assertEqual(ver_resp.status_code, 200)
        data = ver_resp.get_json()
        self.assertEqual(data["version"], "0.5.0")
        self.assertIn("zzx-seabao/todo-schedule", data["repo_url"])
        self.assertIn("v0.5.0", data["changelog"])
        self.assertIn("v0.1.0", data["changelog"])


if __name__ == "__main__":
    unittest.main()
