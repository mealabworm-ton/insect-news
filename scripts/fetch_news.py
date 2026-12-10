#!/usr/bin/env python3
"""식용곤충 뉴스룸 - 뉴스 수집 스크립트 (표준 라이브러리만 사용).

구글 뉴스 RSS 11개 피드(식용곤충 4 + 일반곤충 2 + 곤충산업·정책 1 + 해외 동향 1 + 대체식품 3)에서
기사를 모아 중복을 제거하고, 식약처 인정 식용곤충 10종이 골고루 남도록 추려서
data/news.json 에 {updated_at, articles} 형태로 저장합니다.
"""

import email.utils
import hashlib
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))
UA = "Mozilla/5.0 (compatible; InsectNewsBot/1.0; +https://github.com/mealabworm-ton/insect-news)"
TIMEOUT = 15
PER_FEED_LIMIT = 60
# 대체식품 피드가 늘어난 만큼 전체 상한도 올린다(식용곤충 10종 확보 자리는 그대로).
TOTAL_LIMIT = 190
# 카테고리별 상한. 식용곤충은 10종 소식을 담느라 피드가 4개라 자리를 더 준다.
CATEGORY_LIMITS = {
    "식용곤충": 72,
    "일반곤충": 28,
    "곤충산업·정책": 28,
    "해외 동향": 24,
    "대체식품": 38,
}
DEFAULT_CATEGORY_LIMIT = 28
# 식용곤충 한 종이 목록을 독점하지 않도록 종별로 이만큼씩 먼저 확보한다.
SPECIES_LIMIT = 8
# 뉴스룸이니 너무 오래된 기사는 싣지 않는다. 다만 기사가 거의 없는 종은
# MIN_PER_SPECIES 만큼은 오래된 것도 남겨 10종이 빠지지 않게 한다.
AGE_FLOOR_DAYS = 365 * 5
MIN_PER_SPECIES = 2

# 식약처 인정 식용곤충 10종 (2026년 6월 풀무치 일반식품 원료 등재 기준).
# (표시 이름, 제목에서 찾을 별칭들) — 구체적인 이름이 앞에 와야 한다.
# 예: '슈퍼밀웜'을 '밀웜'보다, '풀무치'를 '메뚜기'보다 먼저 본다.
SPECIES = [
    ("메뚜기", ("벼메뚜기", "방아깨비", "메뚜기")),
    ("백강잠", ("백강잠",)),
    ("누에번데기", ("식용누에", "누에번데기", "누에")),
    ("갈색거저리", ("갈색거저리", "고소애", "밀웜")),
    ("쌍별귀뚜라미", ("쌍별귀뚜라미", "쌍별이", "쌍별")),
    ("흰점박이꽃무지", ("흰점박이꽃무지", "꽃벵이")),
    ("장수풍뎅이유충", ("장수풍뎅이유충", "장수애", "장수풍뎅이")),
    ("아메리카왕거저리", ("아메리카왕거저리", "슈퍼밀웜", "수퍼밀웜", "슈퍼 밀웜", "수퍼 밀웜")),
    ("수벌번데기", ("수벌번데기", "수벌 번데기")),
    ("풀무치", ("풀무치",)),
]
# 제목에서 종을 가릴 때는 구체적인 이름부터 확인한다.
SPECIES_MATCH_ORDER = ["백강잠", "수벌번데기", "풀무치", "아메리카왕거저리", "장수풍뎅이유충",
                       "흰점박이꽃무지", "쌍별귀뚜라미", "갈색거저리", "누에번데기", "메뚜기"]

# 식용곤충 10종을 공식 명칭·통용 명칭으로 나누어 받는다. 모든 키워드를 한 피드에 넣으면
# 기사가 많은 이름(고소애·풀무치)이 결과를 독점해 나머지 종이 목록에서 밀려난다.
EDIBLE_QUERIES = [
    '"식용곤충" OR "식용 곤충" OR "곤충식품" OR "곤충 단백질" OR "고소애" OR "갈색거저리" OR "밀웜" OR "꽃벵이" OR "흰점박이꽃무지"',
    '"쌍별귀뚜라미" OR "쌍별이" OR "장수애" OR "장수풍뎅이유충" OR "아메리카왕거저리" OR "슈퍼밀웜" OR "수퍼밀웜"',
    '"수벌번데기" OR "식용누에" OR "누에번데기" OR "백강잠" OR "벼메뚜기"',
    '"풀무치" (식용 OR 식품)',
]

# 대체식품(식물성 참치·달걀·대체육·배양육·미생물 단백질)은 키워드가 넓어 한 피드에 몰면
# 특정 주제가 결과를 독점한다. 제품 유형·기술 유형별로 나눠 세 피드에서 받는다.
ALTFOOD_QUERIES = [
    '"식물성 참치" OR "식물성 달걀" OR "식물성 계란" OR "대체식품"',
    '"대체육" OR "대체해산물" OR "식물성 단백질"',
    '"배양육" OR "대체단백질" OR "마이크로알지" OR "균사체"',
]

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_PATH = os.path.join(BASE_DIR, "data", "news.json")

FEEDS = [
    {
        "category": "식용곤충",
        "url": "https://news.google.com/rss/search?q=" + urllib.parse.quote(q) + "&hl=ko&gl=KR&ceid=KR:ko",
    }
    for q in EDIBLE_QUERIES
] + [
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
] + [
    {
        "category": "대체식품",
        "url": "https://news.google.com/rss/search?q=" + urllib.parse.quote(q) + "&hl=ko&gl=KR&ceid=KR:ko",
    }
    for q in ALTFOOD_QUERIES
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


def detect_species(title):
    """제목에서 식약처 인정 식용곤충 종을 찾는다. 못 찾으면 빈 문자열."""
    if not title:
        return ""
    aliases = dict(SPECIES)
    for name in SPECIES_MATCH_ORDER:
        if any(k in title for k in aliases[name]):
            return name
    return ""


# 구글 뉴스는 본문에만 키워드가 있어도 결과를 준다('푸드테크'→가전 기사처럼).
# 대체식품 피드는 제목에 대체식품·단백질 계열 단어가 있는 기사만 남긴다.
ALTFOOD_TITLE_HINTS = (
    "대체식품", "대체육", "대체해산물", "대체단백질", "대체 단백질", "대체당",
    "식물성", "식물기반", "플랜트", "배양육", "배양", "세포배양",
    "미생물", "균사체", "마이크로알지", "미세조류", "푸드테크", "비건",
    "두부", "템페", "콩고기", "단백질", "비지", "발효", "대체식",
)


def fetch_feed(feed):
    articles = []
    raw = None
    last_exc = None
    for attempt in range(2):
        try:
            raw = http_get(feed["url"])
            break
        except Exception as exc:
            last_exc = exc
            # 구글 뉴스가 429(Too Many Requests)를 돌려주면 잠시 쉬었다 한 번 더 시도한다.
            time.sleep(3)
    if raw is None:
        print(f"[warn] {feed['category']} 피드 수집 실패: {last_exc}", file=sys.stderr)
        return articles
    try:
        root = ET.fromstring(raw)
    except Exception as exc:
        print(f"[warn] {feed['category']} 피드 해석 실패: {exc}", file=sys.stderr)
        return articles
    items = root.findall("./channel/item")
    for it in items[:PER_FEED_LIMIT]:
        raw_title = it.findtext("title") or ""
        link = (it.findtext("link") or "").strip()
        if not raw_title or not link:
            continue

        title, source = split_title_source(raw_title)
        if feed["category"] == "대체식품" and not any(k in title for k in ALTFOOD_TITLE_HINTS):
            continue
        if not source:
            src_el = it.find("source")
            if src_el is not None and src_el.text:
                source = src_el.text.strip()
        if not source:
            source = "뉴스"

        ts, label = parse_pubdate(it.findtext("pubDate") or "")
        art_id = hashlib.sha1(f"{title}|{source}".encode("utf-8")).hexdigest()[:16]

        art = {
            "id": art_id,
            "category": feed["category"],
            "title": title,
            "source": source,
            "link": link,
            "published_ts": ts,
            "published_label": label,
        }
        if feed["category"] == "식용곤충":
            art["species"] = detect_species(title)
        articles.append(art)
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
        # 구글 뉴스는 짧은 시간에 여러 번 부르면 429를 돌려준다. 피드 사이에 쉬어 간다.
        time.sleep(1.0)

    ordered = sorted(merged.values(), key=lambda a: (a["published_ts"], a["id"]), reverse=True)
    picked, picked_ids, per_cat, per_species = [], set(), {}, {}
    floor_ts = int(datetime.now(KST).timestamp()) - AGE_FLOOR_DAYS * 86400

    def too_old(art):
        ts = art["published_ts"]
        return bool(ts) and ts < floor_ts

    def room(art, allow_old=False):
        if len(picked) >= TOTAL_LIMIT:
            return False
        if too_old(art) and not allow_old:
            return False
        cat = art["category"]
        if per_cat.get(cat, 0) >= CATEGORY_LIMITS.get(cat, DEFAULT_CATEGORY_LIMIT):
            return False
        sp = art.get("species")
        if cat == "식용곤충" and sp and per_species.get(sp, 0) >= SPECIES_LIMIT:
            return False
        return True

    def take(art):
        picked.append(art)
        picked_ids.add(art["id"])
        per_cat[art["category"]] = per_cat.get(art["category"], 0) + 1
        sp = art.get("species")
        if art["category"] == "식용곤충" and sp:
            per_species[sp] = per_species.get(sp, 0) + 1

    # 1) 식용곤충 10종은 기사가 적은 종(백강잠·수벌번데기 등)도 남도록 종별 자리를 먼저 잡는다.
    for name, _aliases in SPECIES:
        pool = [a for a in ordered if a.get("species") == name]
        if not pool:
            continue
        fresh = [a for a in pool if not too_old(a)][:SPECIES_LIMIT]
        wanted = list(fresh)
        if len(wanted) < MIN_PER_SPECIES:
            old = [a for a in pool if too_old(a) and a["id"] not in picked_ids]
            wanted += old[:MIN_PER_SPECIES - len(wanted)]
        for art in wanted:
            if art["id"] in picked_ids:
                continue
            if not room(art, allow_old=True):
                break
            take(art)

    # 2) 카테고리 상한까지 최신순으로 채운다. 같은 사건을 다룬 비슷한 제목의 기사가
    #    여러 매체에서 쏟아지면 목록이 한 사건으로 도배되므로, 이미 담은 기사와
    #    제목 단어가 크게 겹치는 기사는 건너뛴다.
    token_cache = {}

    def tokens(art):
        if art["id"] not in token_cache:
            cleaned = re.sub(r"[^0-9A-Za-z가-힣]+", " ", art["title"])
            token_cache[art["id"]] = {t for t in cleaned.split() if len(t) >= 2}
        return token_cache[art["id"]]

    def too_similar(art):
        t = tokens(art)
        if len(t) < 3:
            return False
        for p in picked:
            if p["category"] != art["category"]:
                continue
            pt = tokens(p)
            if len(pt) < 3:
                continue
            if len(t & pt) / min(len(t), len(pt)) >= 0.6:
                return True
        return False

    for art in ordered:
        if len(picked) >= TOTAL_LIMIT:
            break
        if art["id"] in picked_ids or not room(art):
            continue
        if too_similar(art):
            continue
        take(art)

    # 3) 남는 자리는 최신순으로 마저 채운다. 카테고리 상한은 여기서도 지킨다
    #    (피드 하나가 통째로 실패해도 한 카테고리가 목록을 독점하지 않게).
    for art in ordered:
        if len(picked) >= TOTAL_LIMIT:
            break
        if art["id"] in picked_ids or not room(art, allow_old=True):
            continue
        if too_similar(art):
            continue
        take(art)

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
    # 식약처 인정 10종이 실제로 몇 건씩 담겼는지 남긴다.
    species_count = {}
    for a in payload["articles"]:
        if a["category"] != "식용곤충":
            continue
        sp = a.get("species") or "공통"
        species_count[sp] = species_count.get(sp, 0) + 1
    parts = [f"{name} {species_count.get(name, 0)}" for name, _ in SPECIES]
    parts.append(f"공통 {species_count.get('공통', 0)}")
    print("[species] " + ", ".join(parts), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
