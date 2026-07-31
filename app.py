import json
import os
import sqlite3
from datetime import datetime, timedelta, timezone
from functools import wraps

from flask import Flask, jsonify, request, session, Response, redirect

DB_PATH = os.environ.get("DB_PATH", "/data/panel.db")
CN_TZ = timezone(timedelta(hours=8))

app = Flask(__name__)
app.secret_key = os.environ["SECRET_KEY"]
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(days=180)

PANEL_TOKEN = os.environ["PANEL_TOKEN"]

FAIL_WINDOW_SECONDS = 3600
FAIL_LIMIT = 10


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute(
        """CREATE TABLE IF NOT EXISTS money_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date TEXT NOT NULL,
            amount REAL NOT NULL,
            note TEXT DEFAULT '',
            kind TEXT NOT NULL DEFAULT 'asset',
            created_at TEXT NOT NULL
        )"""
    )
    conn.execute(
        """CREATE TABLE IF NOT EXISTS daily_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date TEXT NOT NULL,
            text TEXT NOT NULL,
            daoxing_points INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        )"""
    )
    conn.execute(
        """CREATE TABLE IF NOT EXISTS daily_cards (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date TEXT NOT NULL UNIQUE,
            growth TEXT DEFAULT '',
            world TEXT DEFAULT '',
            progress TEXT DEFAULT '',
            money_line TEXT DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )"""
    )
    conn.execute(
        """CREATE TABLE IF NOT EXISTS meta (
            key TEXT PRIMARY KEY,
            value TEXT
        )"""
    )
    conn.execute(
        """CREATE TABLE IF NOT EXISTS token_attempts (
            ip TEXT NOT NULL,
            ts TEXT NOT NULL
        )"""
    )
    conn.execute(
        """CREATE TABLE IF NOT EXISTS briefs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date TEXT NOT NULL UNIQUE,
            jizhao TEXT DEFAULT '',
            tianji TEXT DEFAULT '',
            advice TEXT DEFAULT '[]',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )"""
    )
    conn.execute(
        """CREATE TABLE IF NOT EXISTS fans (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date TEXT NOT NULL UNIQUE,
            x INTEGER DEFAULT 0,
            xhs INTEGER DEFAULT 0,
            douyin INTEGER DEFAULT 0,
            bilibili INTEGER DEFAULT 0,
            total INTEGER DEFAULT 0,
            created_at TEXT NOT NULL
        )"""
    )
    conn.execute(
        """CREATE TABLE IF NOT EXISTS tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            kind TEXT NOT NULL DEFAULT 'side',
            title TEXT NOT NULL,
            detail TEXT DEFAULT '',
            reward_money REAL DEFAULT 0,
            reward_daoxing INTEGER DEFAULT 0,
            deadline TEXT DEFAULT '',
            status TEXT NOT NULL DEFAULT 'active',
            sort INTEGER DEFAULT 0,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )"""
    )
    return conn


def now_iso():
    return datetime.now(CN_TZ).isoformat()


def today_str():
    return datetime.now(CN_TZ).date().isoformat()


def client_ip():
    xff = request.headers.get("X-Forwarded-For", "")
    if xff:
        return xff.split(",")[0].strip()
    return request.remote_addr or "unknown"


def is_authed():
    if session.get("authed"):
        return True
    auth = request.headers.get("Authorization", "")
    if auth.startswith("Bearer "):
        token = auth[len("Bearer "):].strip()
        if token and token == PANEL_TOKEN:
            return True
    return False


def require_login(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if not is_authed():
            return jsonify(error="unauthorized"), 401
        return f(*args, **kwargs)
    return wrapper


@app.after_request
def add_security_headers(resp):
    resp.headers["X-Robots-Tag"] = "noindex, nofollow"
    return resp


# ---------- auth: 魔法链接 + 滑动开门 ----------

@app.get("/t/<token>")
def magic_link(token):
    ip = client_ip()
    conn = get_db()
    cutoff = (datetime.now(CN_TZ) - timedelta(seconds=FAIL_WINDOW_SECONDS)).isoformat()
    conn.execute("DELETE FROM token_attempts WHERE ts < ?", (cutoff,))
    fails = conn.execute(
        "SELECT COUNT(*) c FROM token_attempts WHERE ip=? AND ts>=?", (ip, cutoff)
    ).fetchone()["c"]

    if fails >= FAIL_LIMIT:
        conn.commit()
        conn.close()
        return Response("仙缘紊乱，一个时辰后再试。", status=429, mimetype="text/plain; charset=utf-8")

    if token == PANEL_TOKEN:
        conn.commit()
        conn.close()
        session.permanent = True
        session["authed"] = True
        return redirect("/")

    conn.execute("INSERT INTO token_attempts (ip, ts) VALUES (?, ?)", (ip, now_iso()))
    conn.commit()
    conn.close()
    return Response("仙缘未至。", status=403, mimetype="text/plain; charset=utf-8")


@app.post("/api/logout")
def logout():
    session.clear()
    return jsonify(ok=True)


@app.get("/api/whoami")
def whoami():
    return jsonify(authed=is_authed())


# ---------- realm ----------

REALM_STEPS = [
    (20000, "练气三层"),
    (15000, "练气二层"),
    (10000, "练气一层"),
    (0, "凡人"),
]


def realm_of(v):
    for threshold, name in REALM_STEPS:
        if v >= threshold:
            return name
    return "凡人"


def next_realm_gap(v):
    """返回距下一境界还差多少灵石；已到顶返回 None"""
    thresholds = sorted({t for t, _ in REALM_STEPS})
    for t in thresholds:
        if v < t:
            return t - v
    return None


def compute_streak(log_dates):
    if not log_dates:
        return 0
    dates = sorted({datetime.strptime(d, "%Y-%m-%d").date() for d in log_dates}, reverse=True)
    today = datetime.now(CN_TZ).date()
    # allow streak to still count if the most recent entry was today or yesterday
    if (today - dates[0]).days > 1:
        return 0
    streak = 1
    for i in range(1, len(dates)):
        if (dates[i - 1] - dates[i]).days == 1:
            streak += 1
        else:
            break
    return streak


# ---------- summary ----------

@app.get("/api/summary")
@require_login
def summary():
    conn = get_db()
    events = conn.execute(
        "SELECT * FROM money_events ORDER BY date ASC, id ASC"
    ).fetchall()
    logs = conn.execute(
        "SELECT * FROM daily_logs ORDER BY date DESC, id DESC"
    ).fetchall()
    cards = conn.execute(
        "SELECT * FROM daily_cards ORDER BY date ASC"
    ).fetchall()
    tasks = conn.execute(
        "SELECT * FROM tasks WHERE status != 'archived' "
        "ORDER BY CASE kind WHEN 'today' THEN 0 WHEN 'main' THEN 1 "
        "WHEN 'urgent' THEN 2 WHEN 'side' THEN 3 ELSE 4 END, sort ASC, id ASC"
    ).fetchall()
    meta_rows = conn.execute("SELECT key, value FROM meta").fetchall()
    brief_row = conn.execute(
        "SELECT * FROM briefs ORDER BY date DESC LIMIT 1"
    ).fetchone()
    fans_rows = conn.execute(
        "SELECT * FROM fans ORDER BY date ASC"
    ).fetchall()
    conn.close()

    brief = None
    if brief_row:
        brief = dict(brief_row)
        try:
            brief["advice"] = json.loads(brief["advice"] or "[]")
        except (ValueError, TypeError):
            brief["advice"] = []

    meta = {r["key"]: r["value"] for r in meta_rows}

    net_worth = []
    earned = []
    running_net = 0.0
    running_earn = 0.0
    for e in events:
        running_net += e["amount"]
        net_worth.append({"date": e["date"], "value": running_net, "note": e["note"], "id": e["id"]})
        if e["kind"] == "earn":
            running_earn += e["amount"]
        earned.append({"date": e["date"], "value": running_earn, "id": e["id"]})

    running_dx = 0
    dx_points = []
    for l in sorted(logs, key=lambda r: (r["date"], r["id"])):
        running_dx += l["daoxing_points"]
        dx_points.append({"date": l["date"], "day": l["daoxing_points"], "cum": running_dx, "id": l["id"]})

    log_dates = [l["date"] for l in logs]
    streak = compute_streak(log_dates)

    latest_net = net_worth[-1]["value"] if net_worth else 0.0

    latest_date = max(
        [e["date"] for e in events] + [l["date"] for l in logs] + ["2026-07-17"]
    )

    return jsonify(
        updated=latest_date,
        realm=realm_of(latest_net),
        nextRealmGap=next_realm_gap(latest_net),
        target={
            "pace": {
                "date": meta.get("target_pace_date", "2026-08-01"),
                "amount": float(meta.get("target_pace_amount", 10000)),
                "label": meta.get("target_pace_label", "8/1 配速线"),
            },
            "deadline": {
                "date": meta.get("target_deadline_date", "2026-09-01"),
                "amount": float(meta.get("target_deadline_amount", 20000)),
                "label": meta.get("target_deadline_label", "9/1 天劫·练气三层验收"),
            },
        },
        netWorth=net_worth,
        earned=earned,
        daoxing=dx_points,
        streak=streak,
        moneyEvents=[dict(r) for r in events],
        logs=[dict(r) for r in logs],
        dailyCards=[dict(r) for r in cards],
        tasks=[dict(r) for r in tasks],
        brief=brief,
        fans=[dict(r) for r in fans_rows],
    )


# ---------- money events (灵石) CRUD ----------

@app.post("/api/money-event")
@require_login
def add_money():
    data = request.get_json(silent=True) or {}
    date = data.get("date")
    amount = data.get("amount")
    note = (data.get("note") or "").strip()
    kind = data.get("kind") if data.get("kind") in ("asset", "earn") else "asset"
    if not date or amount is None:
        return jsonify(ok=False, error="缺少 date/amount"), 400
    conn = get_db()
    cur = conn.execute(
        "INSERT INTO money_events (date, amount, note, kind, created_at) VALUES (?, ?, ?, ?, ?)",
        (date, float(amount), note, kind, now_iso()),
    )
    conn.commit()
    new_id = cur.lastrowid
    conn.close()
    return jsonify(ok=True, id=new_id)


@app.put("/api/money-event/<int:event_id>")
@require_login
def edit_money(event_id):
    data = request.get_json(silent=True) or {}
    date = data.get("date")
    amount = data.get("amount")
    note = (data.get("note") or "").strip()
    kind = data.get("kind") if data.get("kind") in ("asset", "earn") else "asset"
    if not date or amount is None:
        return jsonify(ok=False, error="缺少 date/amount"), 400
    conn = get_db()
    conn.execute(
        "UPDATE money_events SET date=?, amount=?, note=?, kind=? WHERE id=?",
        (date, float(amount), note, kind, event_id),
    )
    conn.commit()
    conn.close()
    return jsonify(ok=True)


@app.delete("/api/money-event/<int:event_id>")
@require_login
def delete_money(event_id):
    conn = get_db()
    conn.execute("DELETE FROM money_events WHERE id=?", (event_id,))
    conn.commit()
    conn.close()
    return jsonify(ok=True)


# ---------- daily logs (道行) CRUD ----------

@app.post("/api/daily-log")
@require_login
def add_log():
    data = request.get_json(silent=True) or {}
    date = data.get("date")
    text = (data.get("text") or "").strip()
    daoxing_points = data.get("daoxing_points", 10)
    if not date or not text:
        return jsonify(ok=False, error="缺少 date/text"), 400
    conn = get_db()
    cur = conn.execute(
        "INSERT INTO daily_logs (date, text, daoxing_points, created_at) VALUES (?, ?, ?, ?)",
        (date, text, int(daoxing_points), now_iso()),
    )
    conn.commit()
    new_id = cur.lastrowid
    conn.close()
    return jsonify(ok=True, id=new_id)


@app.put("/api/daily-log/<int:log_id>")
@require_login
def edit_log(log_id):
    data = request.get_json(silent=True) or {}
    date = data.get("date")
    text = (data.get("text") or "").strip()
    daoxing_points = data.get("daoxing_points", 10)
    if not date or not text:
        return jsonify(ok=False, error="缺少 date/text"), 400
    conn = get_db()
    conn.execute(
        "UPDATE daily_logs SET date=?, text=?, daoxing_points=? WHERE id=?",
        (date, text, int(daoxing_points), log_id),
    )
    conn.commit()
    conn.close()
    return jsonify(ok=True)


@app.delete("/api/daily-log/<int:log_id>")
@require_login
def delete_log(log_id):
    conn = get_db()
    conn.execute("DELETE FROM daily_logs WHERE id=?", (log_id,))
    conn.commit()
    conn.close()
    return jsonify(ok=True)


# ---------- daily cards (每日修行录) upsert by date ----------

@app.post("/api/daily-card")
@require_login
def upsert_daily_card():
    data = request.get_json(silent=True) or {}
    date = data.get("date") or today_str()
    growth = (data.get("growth") or "").strip()
    world = (data.get("world") or "").strip()
    progress = (data.get("progress") or "").strip()
    money_line = (data.get("money_line") or "").strip()
    conn = get_db()
    existing = conn.execute("SELECT id FROM daily_cards WHERE date=?", (date,)).fetchone()
    ts = now_iso()
    if existing:
        conn.execute(
            "UPDATE daily_cards SET growth=?, world=?, progress=?, money_line=?, updated_at=? WHERE date=?",
            (growth, world, progress, money_line, ts, date),
        )
        card_id = existing["id"]
    else:
        cur = conn.execute(
            "INSERT INTO daily_cards (date, growth, world, progress, money_line, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (date, growth, world, progress, money_line, ts, ts),
        )
        card_id = cur.lastrowid
    conn.commit()
    conn.close()
    return jsonify(ok=True, id=card_id, date=date)


@app.delete("/api/daily-card/<date>")
@require_login
def delete_daily_card(date):
    conn = get_db()
    conn.execute("DELETE FROM daily_cards WHERE date=?", (date,))
    conn.commit()
    conn.close()
    return jsonify(ok=True)


# ---------- briefs (今日天机) upsert by date ----------

@app.post("/api/brief")
@require_login
def upsert_brief():
    data = request.get_json(silent=True) or {}
    date = data.get("date") or today_str()
    jizhao = (data.get("jizhao") or "").strip()
    tianji = (data.get("tianji") or "").strip()
    advice = data.get("advice")
    if not isinstance(advice, list):
        advice = []
    clean_advice = []
    for a in advice:
        if isinstance(a, str):
            clean_advice.append({"title": a.strip(), "detail": "", "tag": ""})
        elif isinstance(a, dict) and (a.get("title") or "").strip():
            clean_advice.append({
                "title": str(a.get("title", "")).strip(),
                "detail": str(a.get("detail", "")).strip(),
                "tag": str(a.get("tag", "")).strip(),
            })
    advice_json = json.dumps(clean_advice, ensure_ascii=False)
    conn = get_db()
    existing = conn.execute("SELECT id FROM briefs WHERE date=?", (date,)).fetchone()
    ts = now_iso()
    if existing:
        conn.execute(
            "UPDATE briefs SET jizhao=?, tianji=?, advice=?, updated_at=? WHERE date=?",
            (jizhao, tianji, advice_json, ts, date),
        )
        brief_id = existing["id"]
    else:
        cur = conn.execute(
            "INSERT INTO briefs (date, jizhao, tianji, advice, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (date, jizhao, tianji, advice_json, ts, ts),
        )
        brief_id = cur.lastrowid
    conn.commit()
    conn.close()
    return jsonify(ok=True, id=brief_id, date=date)


@app.delete("/api/brief/<date>")
@require_login
def delete_brief(date):
    conn = get_db()
    conn.execute("DELETE FROM briefs WHERE date=?", (date,))
    conn.commit()
    conn.close()
    return jsonify(ok=True)


# ---------- fans (香火·全网信众) upsert by date ----------

@app.post("/api/fans")
@require_login
def upsert_fans():
    data = request.get_json(silent=True) or {}
    date = data.get("date") or today_str()
    try:
        x = int(data.get("x") or 0)
        xhs = int(data.get("xhs") or 0)
        douyin = int(data.get("douyin") or 0)
        bilibili = int(data.get("bilibili") or 0)
    except (ValueError, TypeError):
        return jsonify(ok=False, error="平台数需为整数"), 400
    total = int(data.get("total") or (x + xhs + douyin + bilibili))
    conn = get_db()
    existing = conn.execute("SELECT id FROM fans WHERE date=?", (date,)).fetchone()
    if existing:
        conn.execute(
            "UPDATE fans SET x=?, xhs=?, douyin=?, bilibili=?, total=? WHERE date=?",
            (x, xhs, douyin, bilibili, total, date),
        )
        fan_id = existing["id"]
    else:
        cur = conn.execute(
            "INSERT INTO fans (date, x, xhs, douyin, bilibili, total, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (date, x, xhs, douyin, bilibili, total, now_iso()),
        )
        fan_id = cur.lastrowid
    conn.commit()
    conn.close()
    return jsonify(ok=True, id=fan_id, date=date)


# ---------- static index ----------

INDEX_PATH = os.path.join(os.path.dirname(__file__), "index.html")


# ---------- tasks (任务栏) CRUD ----------

_TASK_KINDS = ("today", "main", "urgent", "side", "daily", "cycle")
_TASK_STATUS = ("active", "done", "locked", "archived")


@app.post("/api/task")
@require_login
def add_task():
    data = request.get_json(silent=True) or {}
    title = (data.get("title") or "").strip()
    if not title:
        return jsonify(ok=False, error="缺少 title"), 400
    kind = data.get("kind") if data.get("kind") in _TASK_KINDS else "side"
    status = data.get("status") if data.get("status") in _TASK_STATUS else "active"
    now = now_iso()
    conn = get_db()
    cur = conn.execute(
        "INSERT INTO tasks (kind,title,detail,reward_money,reward_daoxing,deadline,status,sort,created_at,updated_at)"
        " VALUES (?,?,?,?,?,?,?,?,?,?)",
        (kind, title, (data.get("detail") or "").strip(),
         float(data.get("reward_money") or 0), int(data.get("reward_daoxing") or 0),
         (data.get("deadline") or "").strip(), status, int(data.get("sort") or 0), now, now),
    )
    conn.commit()
    new_id = cur.lastrowid
    conn.close()
    return jsonify(ok=True, id=new_id)


@app.put("/api/task/<int:task_id>")
@require_login
def edit_task(task_id):
    data = request.get_json(silent=True) or {}
    conn = get_db()
    row = conn.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
    if not row:
        conn.close()
        return jsonify(ok=False, error="不存在"), 404
    merged = dict(row)
    for k in ("kind", "title", "detail", "deadline", "status"):
        if k in data:
            merged[k] = data[k]
    for k in ("reward_money", "reward_daoxing", "sort"):
        if k in data:
            merged[k] = data[k]
    if merged["kind"] not in _TASK_KINDS:
        merged["kind"] = "side"
    if merged["status"] not in _TASK_STATUS:
        merged["status"] = "active"
    conn.execute(
        "UPDATE tasks SET kind=?,title=?,detail=?,reward_money=?,reward_daoxing=?,"
        "deadline=?,status=?,sort=?,updated_at=? WHERE id=?",
        (merged["kind"], merged["title"], merged["detail"],
         float(merged["reward_money"] or 0), int(merged["reward_daoxing"] or 0),
         merged["deadline"] or "", merged["status"], int(merged["sort"] or 0),
         now_iso(), task_id),
    )
    conn.commit()
    conn.close()
    return jsonify(ok=True)


@app.delete("/api/task/<int:task_id>")
@require_login
def del_task(task_id):
    conn = get_db()
    conn.execute("DELETE FROM tasks WHERE id=?", (task_id,))
    conn.commit()
    conn.close()
    return jsonify(ok=True)


@app.get("/")
def index():
    with open(INDEX_PATH, "r", encoding="utf-8") as f:
        resp = Response(f.read(), mimetype="text/html")
    resp.headers["Cache-Control"] = "no-store, must-revalidate"
    return resp


@app.get("/healthz")
def healthz():
    return jsonify(ok=True)
