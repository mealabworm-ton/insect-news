#!/usr/bin/env bash
# 사용자가 GitHub에 빈 공개 저장소 insect-news를 만든 뒤 실행하는 배포 스크립트.
# 1) 원격 연결 및 푸시  2) Pages 활성화 시도  3) 워크플로 실행  4) 배포 확인
set -uo pipefail

REPO="mealabworm-ton/insect-news"
SITE="https://${REPO%%/*}.github.io/${REPO##*/}/"
cd "$(dirname "$0")"

echo "== 1. git 인증 설정"
gh auth setup-git 2>/dev/null || true

echo "== 2. 원격 연결 및 푸시"
if ! git remote get-url origin >/dev/null 2>&1; then
  git remote add origin "https://github.com/${REPO}.git"
fi
git push -u origin main || { echo "[FAIL] push 실패"; exit 1; }

echo "== 3. Pages 활성화 시도 (workflow 빌드)"
gh api -X POST "repos/${REPO}/pages" -f build_type=workflow >/dev/null 2>&1 \
  && echo "   Pages 활성화 요청 성공" \
  || { gh api -X PUT "repos/${REPO}/pages" -f build_type=workflow >/dev/null 2>&1 \
        && echo "   Pages 설정 갱신 성공" \
        || echo "   [warn] Pages API 권한 없음 → 워크플로의 configure-pages(enablement)에 맡김"; }

echo "== 4. 워크플로 실행"
gh workflow run update-news.yml -R "$REPO" 2>&1 || echo "[warn] workflow dispatch 실패 (push로 이미 실행 중일 수 있음)"
sleep 8
gh run list -R "$REPO" --limit 3 --json displayTitle,status,conclusion,databaseId 2>&1

echo "== 5. 배포 확인"
for i in $(seq 1 30); do
  code_index=$(curl -s -o /dev/null -w '%{http_code}' "$SITE")
  code_json=$(curl -s -o /dev/null -w '%{http_code}' "${SITE}data/news.json")
  echo "   시도 $i: index=$code_index news.json=$code_json"
  if [ "$code_index" = "200" ] && [ "$code_json" = "200" ]; then
    echo "[OK] 사이트 배포 완료: $SITE"
    curl -s "${SITE}data/news.json" | python3 -c "import json,sys;d=json.load(sys.stdin);print('   updated_at',d['updated_at'],'articles',len(d['articles']))"
    exit 0
  fi
  sleep 20
done
echo "[FAIL] 사이트가 아직 200이 아닙니다. gh run view -R ${REPO} --log-failed 로 확인 필요"
exit 1
