import html
import json
import os
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path

import requests

BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]
GNEWS_API_KEY = os.environ["GNEWS_API_KEY"]

BASE_DIR = Path(__file__).resolve().parent
SENT_URLS_FILE = BASE_DIR / "sent_articles.txt"
SENT_TITLES_FILE = BASE_DIR / "sent_titles.txt"
BOOK_DATES_FILE = BASE_DIR / "book_sent_dates.txt"
TZ_CN = timezone(timedelta(hours=8))
GNEWS_BASE = "https://gnews.io/api/v4/top-headlines"
TELEGRAM_BASE = f"https://api.telegram.org/bot{BOT_TOKEN}"

# 每个分类每次最多选 2 条，避免群消息过多。
CATEGORIES = [
    ("国内", {"category": "nation", "lang": "zh", "country": "cn"}),
    ("国际", {"category": "world", "lang": "zh"}),
    ("科技", {"category": "technology", "lang": "zh"}),
]
ARTICLES_PER_CATEGORY = 2

# 每天轮换一本；30 本轮换一轮。可继续扩充此列表。
BOOKS = [
    ("活着", "余华", "以一个普通人的命运讲述生命韧性与苦难中的尊严。"),
    ("人类简史", "尤瓦尔·赫拉利", "从认知革命到现代社会，理解人类如何形成今天的世界。"),
    ("万历十五年", "黄仁宇", "从一个年份切入，观察制度、政治与历史运行。"),
    ("原则", "瑞·达利欧", "总结决策、工作与组织管理中的系统化方法。"),
    ("思考，快与慢", "丹尼尔·卡尼曼", "认识直觉与理性判断的优势、偏差和局限。"),
    ("被讨厌的勇气", "岸见一郎、古贺史健", "通过对话讨论课题分离、自我接纳与人际关系。"),
    ("刻意练习", "安德斯·艾利克森、罗伯特·普尔", "理解有目标、有反馈的练习如何促进技能提升。"),
    ("非暴力沟通", "马歇尔·卢森堡", "学习观察、感受、需要与请求的沟通方式。"),
    ("穷查理宝典", "查理·芒格", "通过多元思维模型理解判断、学习与决策。"),
    ("影响力", "罗伯特·西奥迪尼", "梳理互惠、承诺、社会认同等常见影响机制。"),
    ("枪炮、病菌与钢铁", "贾雷德·戴蒙德", "探讨地理、环境与历史如何影响文明发展。"),
    ("置身事内", "兰小欢", "从经济学视角理解地方政府与中国经济运行。"),
    ("乡土中国", "费孝通", "理解传统中国基层社会结构与人际秩序。"),
    ("变量", "何帆", "从长期观察中理解中国社会与经济变化。"),
    ("刷新", "萨提亚·纳德拉", "了解微软转型历程及成长型思维。"),
    ("创新者的窘境", "克莱顿·克里斯坦森", "理解颠覆式创新为何会改变行业格局。"),
    ("从0到1", "彼得·蒂尔、布莱克·马斯特斯", "讨论创新、竞争与创业中的独特价值。"),
    ("金字塔原理", "芭芭拉·明托", "训练结构化表达、写作与问题分析能力。"),
    ("深度工作", "卡尔·纽波特", "探讨如何减少干扰并进行高价值专注工作。"),
    ("原子习惯", "詹姆斯·克利尔", "用微小行为与环境设计建立可持续习惯。"),
    ("有限与无限的游戏", "詹姆斯·卡斯", "用两种游戏观理解目标、规则与人生选择。"),
    ("沉思录", "马可·奥勒留", "通过斯多葛哲学思考自律、责任与内心秩序。"),
    ("瓦尔登湖", "亨利·戴维·梭罗", "反思简朴生活、自然与个人自由。"),
    ("月亮与六便士", "威廉·萨默塞特·毛姆", "讨论世俗生活与艺术追求之间的张力。"),
    ("局外人", "阿尔贝·加缪", "以简洁叙事探讨荒诞、社会规范与个人选择。"),
    ("白夜行", "东野圭吾", "通过悬疑故事呈现复杂人性与命运纠葛。"),
    ("三体", "刘慈欣", "以宏大科幻想象探讨文明、科学与宇宙尺度。"),
    ("平凡的世界", "路遥", "描绘普通人在时代变化中的奋斗与成长。"),
    ("社会性动物", "埃利奥特·阿伦森", "从社会心理学角度理解态度、群体与行为。"),
    ("事实", "汉斯·罗斯林", "用数据和事实校正对世界的直觉性误判。"),
]

def read_set(path):
    if not path.exists():
        return set()
    return {line.strip() for line in path.read_text(encoding="utf-8").splitlines() if line.strip()}

def append_line(path, value):
    with path.open("a", encoding="utf-8") as f:
        f.write(value + "\n")

def telegram_send(text):
    response = requests.post(
        f"{TELEGRAM_BASE}/sendMessage",
        json={
            "chat_id": CHAT_ID,
            "text": text,
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        },
        timeout=25,
    )
    response.raise_for_status()
    payload = response.json()
    if not payload.get("ok"):
        raise RuntimeError(f"Telegram API error: {payload}")
    return payload

def fetch_category(label, params):
    request_params = dict(params)
    request_params.update({"max": 10, "apikey": GNEWS_API_KEY})
    response = requests.get(GNEWS_BASE, params=request_params, timeout=25)
    if response.status_code != 200:
        # 不打印完整 URL，避免 API Key 出现在 Actions 日志。
        raise RuntimeError(f"GNews {label} request failed: HTTP {response.status_code} {response.text[:300]}")
    return response.json().get("articles", [])

def format_article(label, article):
    title = html.escape(article.get("title") or "无标题")
    description = (article.get("description") or "").strip()
    if len(description) > 650:
        description = description[:647].rstrip() + "..."
    description = html.escape(description) if description else "暂无摘要，请查看原文。"
    url = article.get("url") or ""
    safe_url = html.escape(url, quote=True)
    source = html.escape((article.get("source") or {}).get("name") or "未知来源")
    published = html.escape(article.get("publishedAt") or "时间未知")
    return (
        f"📰 <b>【{label}】{title}</b>\n\n"
        f"{description}\n\n"
        f"来源：{source}\n"
        f"发布时间：{published}\n"
        f"<a href=\"{safe_url}\">阅读原文</a>"
    )

def send_news():
    sent_urls = read_set(SENT_URLS_FILE)
    sent_titles = read_set(SENT_TITLES_FILE)
    sent_count = 0
    category_errors = []

    for label, params in CATEGORIES:
        try:
            articles = fetch_category(label, params)
        except Exception as exc:
            print(f"[WARN] {label} 新闻获取失败：{exc}")
            category_errors.append(label)
            continue

        selected = []
        for article in articles:
            url = article.get("url")
            title = article.get("title")
            if not url or not title or url in sent_urls or title in sent_titles:
                continue
            selected.append(article)
            if len(selected) >= ARTICLES_PER_CATEGORY:
                break

        for article in selected:
            telegram_send(format_article(label, article))
            append_line(SENT_URLS_FILE, article["url"])
            append_line(SENT_TITLES_FILE, article["title"])
            sent_urls.add(article["url"])
            sent_titles.add(article["title"])
            sent_count += 1

    if sent_count == 0 and len(category_errors) == len(CATEGORIES):
        raise RuntimeError("所有新闻分类均获取失败，请检查 GNews API Key、额度和网络。")
    print(f"本次成功推送新闻：{sent_count} 条；失败分类：{category_errors or '无'}")

def send_daily_book(now):
    today = now.strftime("%Y-%m-%d")
    sent_dates = read_set(BOOK_DATES_FILE)
    if today in sent_dates:
        print("今日图书已经推送，跳过。")
        return

    # 使用日期序号轮换，确保每天稳定选中一本书。
    day_index = now.date().toordinal() % len(BOOKS)
    title, author, intro = BOOKS[day_index]
    message = (
        f"📚 <b>每日一本好书</b>\n\n"
        f"<b>{html.escape(title)}</b>\n"
        f"作者：{html.escape(author)}\n\n"
        f"推荐理由：{html.escape(intro)}\n\n"
        f"今天留一点时间，读几页好书。"
    )
    telegram_send(message)
    append_line(BOOK_DATES_FILE, today)
    print(f"今日图书已推送：{title}")

def main():
    now = datetime.now(TZ_CN)
    print(f"开始运行，UTC+8 时间：{now.isoformat()}")
    send_news()
    if now.hour == 8:
        send_daily_book(now)

if __name__ == "__main__":
    main()
