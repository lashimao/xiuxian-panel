# 问道台 · 修仙面板

> 存款是修为。待办是悬赏令。截止日期是天劫。
>
> A self-hosted life dashboard that reframes your savings as cultivation, your todos as bounty posters, and your deadline as a heavenly tribulation.

市面上的待办和打卡工具都在跟你说「坚持」「自律」「保持习惯」。
这个不说。这个跟你说：**你现在是凡人，存够钱才能破境，9 月 1 号有天劫。**

同一件事，换一套语言，人的反应完全不同。

![悬赏布告榜](docs/board.png)

<details>
<summary>入口 & 全貌</summary>

![入口](docs/cover.png)
![面板](docs/panel.png)

</details>

---

## 它长什么样

- **境界 / 修为** —— 你的净资产就是修为，跨过阈值就破境（凡人 → 练气一/二/三 → 筑基）。阈值自己改。
- **真金道果** —— 单独算「自己赚的」。别人给的、家里给的，涨修为但不算道果。防自欺用的。
- **天劫倒计时** —— 一个你自己设的死线，天天在那儿跳数字。
- **悬赏布告榜** —— 待办做成一张张竖着挂的悬赏纸。点开可以「功成」盖朱砂印，也可以「撕榜」——撕掉的纸会旋转着飞进右下角的焚榜炉烧掉（5 秒内可以捞回）。
- **今日天机** —— 把你的信息源聚合结果显示在这儿：一句「吉兆」+ 正文 + 几条建议。建议可以一键变成悬赏贴。
- **香火** —— 你在各平台的关注者数，带走势图。
- **道行** —— 跟修为分开的第二条经验条。修为是慢变量（几周才动一次），人撑不过反馈真空期，所以动作本身也计分：发出一条关键沟通 +20、完成一次交付 +30、到账任意金额 +50。**道行不能兑换修为，它只解决「今天想不想干」，不解决「骗没骗自己」。**
- **闭关连击** —— 连续签到天数。

技术上就是：**单文件前端（无构建、无框架、无 npm）+ Flask + SQLite**。整个前端一个 `index.html`，改样式直接改，不用装任何东西。

---

## 快速开始

```bash
git clone https://github.com/lashimao/xiuxian-panel.git
cd xiuxian-panel
cp .env.example .env
# 打开 .env，把 SECRET_KEY 和 PANEL_TOKEN 改成你自己的随机串
python3 -c "import secrets; print('SECRET_KEY=', secrets.token_hex(32)); print('PANEL_TOKEN=', secrets.token_hex(16))"
```

**Docker（推荐）**

```bash
docker compose up -d
# 灌一份示例数据看看效果（可选）
docker compose exec xiuxian-panel python3 seed_demo.py
```

**不用 Docker**

```bash
pip install -r requirements.txt
export SECRET_KEY=... PANEL_TOKEN=... DB_PATH=./data/panel.db
python3 -m flask --app app run -p 8092
python3 seed_demo.py      # 可选，示例数据
```

打开 `http://localhost:8092/t/<你的 PANEL_TOKEN>` —— 这是魔法链接，验一次就种 cookie，之后直接开 `/` 就行。

进去先看到一道「执轴右拉」的门，拉开才进面板。（纯前端仪式感，不是安全机制。真正的安全是那个 token。）

---

## 数据怎么进去

**面板本身不产生数据，也不绑任何 AI。** 它只是个显示器 + 一套 REST API。
你用什么模型、什么脚本、什么定时任务往里面喂，完全随你——每个人手上的 AI 平台不一样，所以 v1.0 故意不做这层。

所有接口都要带 `Authorization: Bearer <PANEL_TOKEN>`。

### 读全部状态

```bash
curl -H "Authorization: Bearer $TOKEN" http://localhost:8092/api/summary
```

返回境界、修为、道行、连击、悬赏榜、今日天机、香火、流水、日志——面板显示的全部。
**想让你的 AI 助手知道你现在什么状态，让它调这一个接口就够了。**

### 写数据

| 接口 | 用途 |
|---|---|
| `POST /api/money-event` | 记一笔钱。`{date, amount, note, kind}`，`kind` 取 `asset`（净资产变动）或 `earn`（自己赚的） |
| `POST /api/daily-log` | 记一次动作。`{date, text, daoxing_points}` |
| `POST /api/task` | 张贴悬赏。`{kind, title, detail, reward_daoxing, deadline, sort}`，`kind` 取 `today/main/urgent/side/daily/cycle` |
| `PUT /api/task/<id>` | 改悬赏（改状态为 `done` 就是盖功成印） |
| `DELETE /api/task/<id>` | 撕榜 |
| `POST /api/brief` | 写今日天机。`{date, jizhao, tianji, advice:[{title,detail,tag}]}`，按日期覆盖 |
| `POST /api/fans` | 写香火。`{date, x, xhs, douyin, bilibili, total}`，按日期覆盖 |
| `POST /api/daily-card` | 写每日修行录，按日期覆盖 |

### 你大概会接什么

这块是最值得花心思的地方，几个思路：

1. **每天早上让你的 AI 助手写「今日天机」** —— 把你的信息源（收藏夹、订阅、社群消息、行业资讯）读一遍，压成一句吉兆 + 正文 + 几条建议，`POST /api/brief`。醒来打开面板就知道今天世界发生了什么、跟你有什么关系。
2. **让它顺手派单** —— 建议想好之后直接 `POST /api/task` 挂到悬赏榜，你起床就有活干，不用自己想今天做什么。
3. **记账自动化** —— 你的账本/工资/收款回调，`POST /api/money-event`。修为条会自己涨。
4. **关注者数每天同步** —— 各平台数据抓完 `POST /api/fans`，走势图自己长出来。
5. **动作日志** —— 你的其他自动化流程（发了内容、投了简历、发了消息）跑完就 `POST /api/daily-log`，道行条会动。

一个每天早上跑一次的定时任务 + 上面几个接口，基本就把面板喂活了。

---

## 自己改哪些地方

| 想改什么 | 改哪 |
|---|---|
| 破境阈值、境界名字 | `app.py` 的 `REALM_STEPS`，和 `index.html` 里的 `REALM_THRESHOLDS` |
| 天劫日期、目标金额 | 数据库 `meta` 表，或直接改 `app.py` 里 `summary()` 的默认值 |
| 赛季起止（图表 x 轴范围） | `index.html` 的 `RANGE_START` / `RANGE_END` |
| 配色、字体、整体风格 | `index.html` 顶部的 `:root` CSS 变量。现在是宣纸浅底 + 水墨 + 朱砂印 + 泥金 |
| 悬赏纸的分类和颜色 | `index.html` 的 `KIND_LABEL` 和 `.qc-side` 那几条 CSS |

---

## 关于 v2.0

v2 加了「遣灵」：悬赏贴上多一个按钮，点了之后 AI 会真的去把那张榜办掉，办完自动回禀、盖印、把产物挂回面板上。

没放进 v1.0 是因为**它必须绑定一个具体的 AI 运行时**，而每个人手上的不一样（有人用订阅、有人用 API、有人跑本地模型）。硬绑一个反而让大部分人跑不起来。

v1.0 先把框架和接口开出来，你可以用任何方式往里喂。v2 会在几天后单独放出来，作为一个可选的执行器。

---

## 一点说明

- 数据全在你自己的 `data/panel.db` 里，一个 SQLite 文件，没有云、没有账号、没有遥测。
- `PANEL_TOKEN` 就是全部的安全边界。别把它贴到任何地方，也别把面板裸奔在公网上不加 HTTPS。
- 部署在公网的话，前面套个反代加证书，另外 `docker-compose.yml` 里的 `networks` 是按外部网络写的，自己按环境改。

MIT License. 拿去随便改。

如果你也在给自己造这种东西，欢迎交流 —— `lashimao`
