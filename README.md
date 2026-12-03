# 🪲 식용곤충 뉴스룸

국내 식용곤충·곤충산업·해외 푸드테크 소식을 구글 뉴스 RSS에서 모아 보여주는 공개 뉴스 페이지입니다.

- 사이트: <https://mealabworm-ton.github.io/insect-news/>
- 뉴스 데이터: <https://mealabworm-ton.github.io/insect-news/data/news.json>
- 업데이트: GitHub Actions가 **2시간마다**(매시 정각, UTC 기준 `0 */2 * * *`) 뉴스를 다시 수집해 `data/news.json`을 갱신하고 Pages에 배포합니다. `main` 브랜치에 푸시해도 같은 작업이 실행됩니다.

## 구성

| 경로 | 설명 |
| --- | --- |
| `index.html` | 정적 뉴스 페이지 (카테고리 탭·검색·저장함·다크/라이트 모드) |
| `scripts/fetch_news.py` | 표준 라이브러리만으로 구글 뉴스 RSS 3개 피드를 수집해 `data/news.json` 생성 |
| `data/news.json` | `{ "updated_at": "YYYY.MM.DD HH:MM", "articles": [...] }` |
| `.github/workflows/update-news.yml` | 수집 → 커밋 → Pages 배포 워크플로 |

## 수집 피드

1. **식용곤충** — `식용곤충 OR 고소애 OR 밀웜 OR 쌍별귀뚜라미 OR 꽃벵이 OR 메뚜기 식용` (ko-KR)
2. **곤충산업·정책** — `곤충산업 OR 동애등에 OR 곤충 스마트팜 OR 사료용 곤충` (ko-KR)
3. **해외 동향** — `"edible insects" OR "insect protein" OR "mealworm" food` (en-US)

중복 기사는 하나로 합치고(중복이면 `식용곤충` 카테고리 우선), 최신순으로 정렬해 최대 75건을 저장합니다.

## 로컬에서 실행

```bash
python3 scripts/fetch_news.py      # data/news.json 갱신
python3 -m http.server 8000        # http://localhost:8000 에서 확인
```

## 메모

- 저장함(☆ 저장)은 서버가 아니라 각 방문자의 브라우저 `localStorage`에만 보관됩니다.
- 기사 링크는 구글 뉴스 RSS가 제공하는 원문 링크입니다.
