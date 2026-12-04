#!/usr/bin/env python3
"""식용곤충 뉴스룸 - 뉴스 수집 스크립트 (표준 라이브러리만 사용).

구글 뉴스 RSS 3개 피드에서 기사를 모아 중복을 제거하고,
data/news.json 에 {updated_at, articles} 형태로 저장합니다.
"""

import email.utils
import hashlib
import json
import os
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))
UA = "Mozilla/5.0 (compatible; InsectNewsBot/1.0; +https://github.com/mealabworm-ton/insect-news)"
TIMEOUT = 15
PER_FEED_LIMIT = 40
TOTAL_LIMIT = 120
# 카테고리별로 최소한 이만큼은 남겨 두어, 특정 카테고리가 최신순 정렬에서 밀려나지 않게 한다.
PER_CATEGORY_LIMIT = 28

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_PATH = os.path.join(BASE_DIR, "data", "news.json")

FEEDS = [
    {
        "category": "식용곤충",
        "url": "https://news.google.com/rss/search?q="
        + urllib.parse.quote("식용곤충 OR 고소애 OR 밀웜 OR 쌍별귀뚜라미 OR 꽃벵이 OR 메뚜기 식용")
        + "&hl=ko&gl=KR&ceid=KR:ko",
    },
    {
        "category": "곤충산업·정책",
        "url": "https://news.google.com/rss/search?q="
        + urllib.parse.quote("곤충산업 OR 동애등에 OR 곤충 스마트팜 OR 사료용 곤충")
        + "&hl=ko&gl=KR&ceid=KR:ko",
    },
    {
        "category": "일반곤충",
        "url": "https://news.google.com/rss/search?q="
        + urllib.parse.quote("반려곤충 OR 곤충전시 OR 곤충체험 OR 곤충박물관 OR 장수풍뎅이 OR 사슴벌레 OR 나비생태")
        + "&hl=ko&gl=KR&ceid=KR:ko",
    },
    {
        "category": "일반곤충",
        "url": "https://news.google.com/rss/search?q="
        + urllib.parse.quote("곤충 생태 OR 곤충 연구 OR 곤충 전시회 OR 반딧불이 OR 곤충 특별전")
        + "&hl=ko&gl=KR&ceid=KR:ko",
    },
    {
        "category": "해외 동향",
        "url": "https://news.google.com/rss/search?q="
        + urllib.parse.quote('"edible insects" OR "insect protein" OR "mealworm" food')
        + "&hl=en-US&gl=US&ceid=US:en",
    },
]


def http_get(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/rss+xml, application/xml;q=0.9, */*;q=0.8"})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        return resp.read()


def parse_pubdate(raw_date):
    if not raw_date:
        return 0, ""
    try:
        dt = email.utils.parsedate_to_datetime(raw_date)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return int(dt.timestamp()), dt.astimezone(KST).strftime("%Y.%m.%d")
    except Exception:
        return 0, ""


def split_title_source(raw_title):
    """구글 뉴스 제목은 '기사 제목 - 언론사' 형태."""
    if not raw_title:
        return "", ""
    idx = raw_title.rfind(" - ")
    if idx > 0:
        return raw_title[:idx].strip(), raw_title[idx + 3:].strip()
    return raw_title.strip(), ""


def fetch_feed(feed):
    articles = []
    try:
        raw = http_get(feed["url"])
        root = ET.fromstring(raw)
    except Exception as exc:
        print(f"[warn] {feed['category']} 피드 수집 실패: {exc}", file=sys.stderr)
        return articles

    items = root.findall("./channel/item")
    for it in items[:PER_FEED_LIMIT]:
        raw_title = it.findtext("title") or ""
        link = (it.findtext("link") or "").strip()
        if not raw_title or not link:
            continue

        title, source = split_title_source(raw_title)
        if not source:
            src_el = it.find("source")
            if src_el is not None and src_el.text:
                source = src_el.text.strip()
        if not source:
            source = "뉴스"

        ts, label = parse_pubdate(it.findtext("pubDate") or "")
        art_id = hashlib.sha1(f"{title}|{source}".encode("utf-8")).hexdigest()[:16]

        articles.append(
            {
                "id": art_id,
                "category": feed["category"],
                "title": title,
                "source": source,
                "link": link,
                "published_ts": ts,
                "published_label": label,
            }
        )
    print(f"[ok] {feed['category']}: {len(articles)}건", file=sys.stderr)
    return articles


def build_payload():
    merged = {}
    for feed in FEEDS:
        for art in fetch_feed(feed):
            existing = merged.get(art["id"])
            # 중복이면 '식용곤충' 카테고리를 우선한다.
            if existing is None or (existing["category"] != "식용곤충" and art["category"] == "식용곤충"):
                merged[art["id"]] = art

    ordered = sorted(merged.values(), key=lambda a: (a["published_ts"], a["id"]), reverse=True)
    # 카테고리별 상한을 먼저 채운 뒤, 남는 자리를 최신순으로 채운다.
    picked, per_cat = [], {}
    for art in ordered:
        if len(picked) >= TOTAL_LIMIT:
            break
        cat = art["category"]
        if per_cat.get(cat, 0) < PER_CATEGORY_LIMIT:
            picked.append(art)
            per_cat[cat] = per_cat.get(cat, 0) + 1
    picked_ids = {a["id"] for a in picked}
    for art in ordered:
        if len(picked) >= TOTAL_LIMIT:
            break
        if art["id"] not in picked_ids:
            picked.append(art)
            picked_ids.add(art["id"])
    articles = sorted(picked, key=lambda a: (a["published_ts"], a["id"]), reverse=True)
    return {
        "updated_at": datetime.now(KST).strftime("%Y.%m.%d %H:%M"),
        "articles": articles,
    }


def main():
    payload = build_payload()
    if not payload["articles"]:
        # 수집에 완전히 실패하면 기존 파일을 덮어쓰지 않는다.
        print("[error] 수집된 기사가 없어 data/news.json 을 갱신하지 않습니다.", file=sys.stderr)
        return 1

    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
        f.write("\n")

    cats = {}
    for a in payload["articles"]:
        cats[a["category"]] = cats.get(a["category"], 0) + 1
    print(
        f"[done] {len(payload['articles'])}건 저장 ({payload['updated_at']}) "
        + ", ".join(f"{k} {v}" for k, v in cats.items()),
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
