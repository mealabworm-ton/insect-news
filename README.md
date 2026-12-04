# 🪲 식용곤충 뉴스룸

국내 식용곤충·일반곤충·곤충산업·해외 푸드테크 소식을 구글 뉴스 RSS에서 모아 보여주고, 국내 곤충 전시·행사 일정을 달력으로 정리한 공개 페이지입니다.

- 사이트: <https://mealwormi.com/>
- 뉴스 데이터: <https://mealwormi.com/data/news.json>
- 행사 데이터: <https://mealwormi.com/data/events.json>
- 업데이트: **2시간마다** 뉴스를 다시 수집해 `data/news.json`을 갱신합니다. 갱신 커밋이 `main`에 푸시되면 GitHub Pages가 자동으로 다시 배포합니다.

## 구성

| 경로 | 설명 |
| --- | --- |
| `index.html` | 정적 페이지 (뉴스 탭·검색·저장함 / 곤충 행사 캘린더 / 다크·라이트 모드) |
| `scripts/fetch_news.py` | 표준 라이브러리만으로 구글 뉴스 RSS 5개 피드를 수집해 `data/news.json` 생성 |
| `data/news.json` | `{ "updated_at": "YYYY.MM.DD HH:MM", "articles": [...] }` |
| `data/events.json` | `{ "updated_at", "events": [...], "watchlist": [...] }` — 공식 안내로 확인한 행사만 수동 등록 |
| `.nojekyll` | Jekyll 처리 없이 정적 파일 그대로 배포 |

## 수집 피드

1. **식용곤충** — `식용곤충 OR 고소애 OR 밀웜 OR 쌍별귀뚜라미 OR 꽃벵이 OR 메뚜기 식용` (ko-KR)
2. **곤충산업·정책** — `곤충산업 OR 동애등에 OR 곤충 스마트팜 OR 사료용 곤충` (ko-KR)
3. **일반곤충** — `반려곤충 OR 곤충전시 OR 곤충체험 OR 곤충박물관 OR 장수풍뎅이 OR 사슴벌레 OR 나비생태` (ko-KR)
4. **일반곤충** — `곤충 생태 OR 곤충 연구 OR 곤충 전시회 OR 반딧불이 OR 곤충 특별전` (ko-KR)
5. **해외 동향** — `"edible insects" OR "insect protein" OR "mealworm" food` (en-US)

중복 기사는 하나로 합치고(중복이면 `식용곤충` 카테고리 우선), 카테고리당 28건까지 담은 뒤 남는 자리를 최신순으로 채워 최대 120건을 저장합니다.

## 행사 캘린더

`data/events.json`의 `events` 배열에 날짜·장소·요금·공식 링크를 넣으면 달력과 '다가오는 행사' 목록에 바로 반영됩니다. 확인되지 않은 일정은 넣지 않고 `watchlist`에만 메모합니다.

## 로컬에서 실행

```bash
python3 scripts/fetch_news.py      # data/news.json 갱신
python3 -m http.server 8000        # http://localhost:8000 에서 확인
```

## 배포 방식

Pages는 `main` 브랜치의 `/ (root)` 폴더를 그대로 배포하는 "Deploy from a branch" 방식입니다. `data/news.json` 갱신 커밋이 올라오면 자동으로 다시 빌드됩니다. 사용자 도메인은 `CNAME`(`mealwormi.com`)으로 연결되어 있습니다.

## 메모

- 저장함(☆ 저장)은 서버가 아니라 각 방문자의 브라우저 `localStorage`에만 보관됩니다.
- 기사 링크는 구글 뉴스 RSS가 제공하는 원문 링크입니다.
- 행사 정보는 주최 기관 공식 안내를 확인해 등록하며, 사정에 따라 바뀔 수 있습니다.
