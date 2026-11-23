# 내 사이즈 옷장

30대 남자 옷 중 **상의 L(100) / 허리 33~34** 재고가 있는 것만 매일 모아서 보여주는 개인용 앱.

## 구성
- `collector/collect.py` — 쇼핑몰에서 내 사이즈 재고가 있는 상품을 모아 `data/items.json` 저장 (표준 라이브러리만 사용)
- `collector/config.json` — 사이즈 기준, 추가로 상품별 재고 확인할 코오롱몰 브랜드
- `app/` — 안드로이드 앱 (WebView). 화면은 `app/app/src/main/assets/index.html`
- `.github/workflows/collect.yml` — 매일 오전 6시(KST) 수집 → `data/items.json` 커밋
- `.github/workflows/build-apk.yml` — `app/` 이 바뀌면 APK 빌드 → Releases 의 `apk` 태그에 `MyCloset.apk` 업로드

## 지원 쇼핑몰
| 쇼핑몰 | 상태 |
|---|---|
| 유니클로 (GU 포함) | 상품별 사이즈 재고 확인 |
| 코오롱몰 (포터리, 시리즈, 코오롱스포츠 등) | 사이즈 필터 + 포터리는 상품별 재고 확인 |
| 무신사 | 예정 (브랜드를 정해서 추가) |
| 자라, COS | 자동 접속 차단으로 제외 |

## 자주 하는 일
- 지금 바로 업데이트: GitHub → Actions → "매일 옷 목록 수집" → Run workflow
- 사이즈 바꾸기: `collector/config.json` 수정
- 로컬에서 확인: `python collector/collect.py` 후 `python -m http.server` → http://localhost:8000/app/app/src/main/assets/index.html
