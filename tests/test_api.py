"""todo日程表 自动化单元测试。"""

from __future__ import annotations

import tempfile
import unittest
from datetime import date
from pathlib import Path

from backend import create_app
from backend.db import init_db
from backend.repositories import ImportantDayRepository, TaskRepository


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


if __name__ == "__main__":
    unittest.main()
