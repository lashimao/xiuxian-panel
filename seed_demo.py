"""示例数据 —— 全部虚构，仅用于第一次启动后看看面板长什么样。

用法：
    DB_PATH=./data/panel.db python3 seed_demo.py

想清空重来：删掉 data/panel.db 再跑一次即可。
真正开始用的时候，把这些示例删掉（面板上「撕榜」/「删」），换成你自己的数据。
"""
import os
import sqlite3
from datetime import datetime, timedelta, timezone

DB_PATH = os.environ.get("DB_PATH", "./data/panel.db")
TZ = timezone(timedelta(hours=8))


def now():
    return datetime.now(TZ).isoformat()


def d(offset):
    return (datetime.now(TZ) + timedelta(days=offset)).date().isoformat()


# ── 灵石流水：kind=asset 记净资产变动，kind=earn 记「自己赚的」──
MONEY = [
    (d(-14), 12000, "系统激活，净资产盘点", "asset"),
    (d(-11), -1500, "买了台二手显示器", "asset"),
    (d(-8), 800, "接了个小活，第一笔自赚", "earn"),
    (d(-3), 1200, "第二个单子结款", "earn"),
]

# ── 道行日志：动作即时结算，与结果无关 ──
LOGS = [
    (d(-4), "把落地页首屏重写了一遍", 30),
    (d(-2), "给三个潜在客户发了开场白", 20),
    (d(-1), "录了一条口播，剪完发出去了", 30),
    (d(0), "早起，把今天要做的三件事写进悬赏榜", 5),
]

# ── 悬赏榜：kind = today/main/urgent/side/daily/cycle ──
TASKS = [
    ("today", "今天发一条视频", "选题从素材库里挑，别现想。发出去才算数，躺在草稿箱等于没做。", 0, 30, d(0), "active", 1),
    ("today", "给 3 个人发开场白", "名单昨天就列好了。发出去就结算，对方回不回是对方的课题。", 0, 20, d(0), "active", 2),
    ("main", "把作品集页面做完", "这是接单的门面，没有它每次都要临时解释自己会什么。放弃线：做满两周还没上线就砍。", 0, 30, "", "active", 10),
    ("urgent", "月底前把发票报了", "拖过月底就报不了，纯损失。", 0, 20, d(3), "active", 20),
    ("side", "读完那本一直翻不完的书", "每天 20 分钟，不求快。", 0, 10, "", "active", 30),
    ("side", "服务器续费提醒", "被动等，无需动作。到期前一周会再提醒一次。", 0, 0, "", "active", 31),
    ("daily", "每日签到：≥1 个发布/交付/进账动作", "连续 14 天签到失败会触发系统警告。", 0, 5, "", "active", 40),
    ("cycle", "每月初一：净资产快照", "记一行数字就行，不用做表。", 0, 10, "", "active", 50),
    ("side", "把旧项目的 README 补上", "已完成示例——面板上会盖「功成」印。", 0, 20, "", "done", 32),
]

# ── 今日天机：你的信息源聚合结果 ──
BRIEF = {
    "date": d(0),
    "jizhao": "示例吉兆：这里放今天最该抓住的那一条信号。一句话，是判断不是新闻标题。",
    "tianji": (
        "【信源 A】这里放你自己的信息聚合结果，比如收藏夹里今天新增了什么、值得注意的趋势。\n"
        "【信源 B】这里放另一路信源，比如社群里在讨论什么、市场发生了什么。\n"
        "【交叉对撞】两路信源有没有重叠、背离、接力——重叠往往是最硬的信号。\n"
        "【存量提醒】还挂着没处理的事，别让它烂在那里。"
    ),
    "advice": [
        {"title": "示例建议一：把某件挂了很久的事拍板", "detail": "建议是从上面的天机里长出来的，不是凭空生成。点右边「上榜」可以直接变成悬赏贴。", "tag": "信源 A"},
        {"title": "示例建议二：某个窗口期只剩两周", "detail": "有时效的事排在没时效的前面。", "tag": "时效"},
        {"title": "示例建议三：某条线该止损了", "detail": "定期回看放弃线，到线就砍，别恋战。", "tag": "纪律"},
    ],
}

# ── 香火：你在各平台的关注者数 ──
FANS = [
    (d(-6), 120, 30, 45, 20, 215),
    (d(-4), 124, 31, 47, 20, 222),
    (d(-2), 131, 33, 48, 21, 233),
    (d(0), 138, 35, 52, 21, 246),
]


def main():
    os.makedirs(os.path.dirname(DB_PATH) or ".", exist_ok=True)

    # 借 app.py 的 get_db() 建表，这样先跑本脚本还是先启动服务都无所谓
    os.environ.setdefault("SECRET_KEY", "seed-temp")
    os.environ.setdefault("PANEL_TOKEN", "seed-temp")
    os.environ["DB_PATH"] = DB_PATH
    try:
        import app as panel
        conn = panel.get_db()
    except Exception:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row

    def empty(table):
        try:
            return conn.execute(f"SELECT COUNT(*) c FROM {table}").fetchone()["c"] == 0
        except sqlite3.OperationalError:
            print(f"！表 {table} 不存在。请确认 seed_demo.py 和 app.py 在同一个目录下。")
            raise SystemExit(1)

    if empty("money_events"):
        for date, amt, note, kind in MONEY:
            conn.execute(
                "INSERT INTO money_events (date,amount,note,kind,created_at) VALUES (?,?,?,?,?)",
                (date, amt, note, kind, now()))
        print(f"灵石流水 +{len(MONEY)}")

    if empty("daily_logs"):
        for date, text, pts in LOGS:
            conn.execute(
                "INSERT INTO daily_logs (date,text,daoxing_points,created_at) VALUES (?,?,?,?)",
                (date, text, pts, now()))
        print(f"道行日志 +{len(LOGS)}")

    if empty("tasks"):
        for kind, title, detail, rm, rd, dl, st, sort in TASKS:
            conn.execute(
                "INSERT INTO tasks (kind,title,detail,reward_money,reward_daoxing,deadline,status,sort,created_at,updated_at)"
                " VALUES (?,?,?,?,?,?,?,?,?,?)",
                (kind, title, detail, rm, rd, dl, st, sort, now(), now()))
        print(f"悬赏榜 +{len(TASKS)}")

    if empty("briefs"):
        import json
        conn.execute(
            "INSERT INTO briefs (date,jizhao,tianji,advice,created_at,updated_at) VALUES (?,?,?,?,?,?)",
            (BRIEF["date"], BRIEF["jizhao"], BRIEF["tianji"],
             json.dumps(BRIEF["advice"], ensure_ascii=False), now(), now()))
        print("今日天机 +1")

    if empty("fans"):
        for date, x, xhs, dy, bili, total in FANS:
            conn.execute(
                "INSERT INTO fans (date,x,xhs,douyin,bilibili,total,created_at) VALUES (?,?,?,?,?,?,?)",
                (date, x, xhs, dy, bili, total, now()))
        print(f"香火 +{len(FANS)}")

    conn.commit()
    conn.close()
    print("\n示例数据就位。启动面板后用 /t/<你的 PANEL_TOKEN> 进去看。")


if __name__ == "__main__":
    main()
