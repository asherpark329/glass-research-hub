# Glass Research & Global Career Hub

공개 정보 기반 유리 연구·해외 커리어 대시보드. 개인정보 및 미공개 연구자료를 포함하지 않습니다. Notion과 연결되지 않습니다.

## 설치 및 배포 (GitHub Pages)

1. 사용할 **본인 GitHub 계정**으로 https://github.com/new 에서 새 공개 저장소 `glass-research-hub` 생성 (기본 브랜치 `main`, 빈 저장소 권장). 다른 사람 계정의 기존 저장소를 사용하지 마세요. 공개 저장소의 코드·데이터·사이트는 외부에 공개됩니다.
2. ZIP을 풀고, 해당 폴더 안의 파일·폴더 전체를 GitHub 저장소에 올립니다. 숨김 폴더 `.github/workflows/publish.yml` 반드시 포함. 브라우저 업로드에서 숨김 폴더가 누락된다면 Git 명령으로 업로드하거나 GitHub에서 해당 경로에 워크플로 파일을 직접 생성합니다.
   ```bash
   git init -b main
   git add .
   git commit -m "Create glass research hub"
   git remote add origin https://github.com/YOUR_USERNAME/glass-research-hub.git
   git push -u origin main
   ```
3. 저장소 **Settings → Pages → Build and deployment → Source → GitHub Actions** 선택. (공식: https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site)
4. **Settings → Actions → General → Workflow permissions**에서 저장소가 `contents: write`를 허용하는지 확인. 이 전용 저장소의 공개 메타데이터 캐시를 갱신하는 데만 사용됩니다. 조직 정책이 쓰기/Pages를 막으면 관리자가 허용해야 합니다.
5. **Actions → Refresh and publish research hub → Run workflow** 클릭. Pages 설정이 완료되기 전에 첫 push 실행이 실패했다면 이 단계에서 재실행합니다.
6. 완료 후 **Settings → Pages**에서 실제 사이트 주소를 확인하세요. 통상 `https://YOUR_USERNAME.github.io/glass-research-hub/` 형식입니다. 아직 배포 전에는 해당 주소가 존재한다고 가정하지 마세요.

별도 API 키, LLM 구독, 서버 운영 없이 작동하도록 설계했습니다. 월·목 오전 9시 17분 KST에 실행하는 cron 설정을 포함합니다. GitHub Actions의 지연·일시 정지 가능성이 있고, 공개 저장소에 60일 동안 활동이 없으면 일정이 비활성화될 수 있습니다. 새 공고 또는 논문을 실시간으로 보장하지 않습니다. 기본 브랜치가 main이 아니면 워크플로의 브랜치 설정 및 `git push origin HEAD:main`을 수정하세요.

## 검색엔진 노출 제한

HTML 템플릿에 `noindex, nofollow` 메타 태그를 추가했습니다. 자동 갱신으로 생성되는 페이지에도 적용됩니다. Google 등 지시어를 준수하는 검색엔진에 색인 및 링크 추적 제외를 요청합니다. robots.txt로 크롤링을 막으면 noindex를 읽지 못할 수 있으므로 별도 차단 규칙을 추가하지 않습니다. 공개 GitHub 저장소와 페이지는 여전히 누구나 접근할 수 있고, GitHub 자체 검색 및 지시어를 무시하는 검색엔진에 노출될 수 있습니다. 개인정보나 미공개 연구자료는 업로드하지 마세요. 이미 색인된 페이지는 재크롤링 이후 반영될 수 있습니다.

## 로컬 미리보기

Python 3.12+ 표준 라이브러리만 필요합니다. 초기 참고자료로 미리보기 생성:

```bash
python scripts/refresh.py --offline
```

`_site/index.html`을 브라우저로 열면 됩니다. 자동 수집을 시도하려면 `python scripts/refresh.py` (인터넷 필요). 실제 데이터와 출처별 오류를 출력합니다. 이미 생성된 캐시가 있다면 오프라인 모드도 캐시를 사용합니다.

## 데이터·자동화 범위

| 항목 | 출처/갱신 | 검증 수준 |
|---|---|---|
| 논문 | Crossref REST API, 최근 90일, 키워드 필터 및 DOI 중복 제거, 기존 캐시 축적 | 제목·저널·공개일 메타데이터. 원문 검토/AI 요약 아님. 온라인/인쇄 메타데이터의 가장 이른 날짜를 사용하며 정밀도는 원본에 따름 |
| 채용 | Materials Science Jobs JSON Feed (https://materialssciencejobs.co.uk/feeds), 최신 50개 중 관련 후보 | 피드 기준 후보. 현재 공석·비자·마감은 공식 원문 확인. 전체 글로벌 채용시장 커버리지 아님 |
| 뉴스 | Google News 검색 RSS, 관련 키워드 | 검색 발견 후보, 기사 본문/사건일/신뢰성은 별도 확인 필요. 비공식 검색 RSS이므로 가용성 보장되지 않음 |
| LinkedIn | 키워드별 직접 검색 링크 | 로그인, 스크래핑, 개인 피드·메시지 접근 없음 |
| 학회·펀딩 | 공식 링크 및 기준 행사, 뉴스 탐색 후보 | 공식 날짜/마감은 직접 업데이트 및 확인. 자동 검증되지 않음 |
| 로드맵 | 기존 연구 방향을 공개해도 되는 일반적 연구 계획으로 정리 | 실험 데이터 미포함. 목표 및 순서는 제안 |
| 즐겨찾기·체크리스트 | 브라우저 localStorage | 해당 브라우저에만 저장. 계정 간 동기화 없음 |

채용 피드는 [Materials Science Jobs](https://materialssciencejobs.co.uk/) 제공 (CC BY 4.0), 제목과 링크 및 일부 구조화 메타데이터만 수집하며 사이트에 출처를 표시합니다. Crossref: https://www.crossref.org/documentation/retrieve-metadata/rest-api/ . 뉴스는 원문 제목 및 링크만 저장합니다. 자동 수집에 AI 서비스/토큰을 사용하지 않습니다. 검색 품질·관련성에는 제한이 있습니다.

## 수정

- `data/config.json`: 주제별 검색어, 논문 수집 범위, 뉴스 검색어, 피드 주소
- `data/seed.json`: 검토된 초기 논문·공고 사례·행사. 실제 지원 시 마감/상태 확인
- `site/template.html`: 화면, 연구 로드맵, 기관 및 사이트 링크
- `scripts/refresh.py`: 수집/중복 제거/실패 기록/HTML 생성
- `.github/workflows/publish.yml`: 월·목 자동 갱신 및 배포
- `data/cache.json`: 자동으로 생성·커밋되는 공개 메타데이터 (초기에는 없음)

공개되지 않은 실험 결과, 개인 신상, 계정 비밀번호, API 토큰 등을 소스·캐시에 넣지 마세요. GitHub Pages는 공개될 수 있습니다. 기존 Notion 페이지/자동화는 이 프로젝트와 무관합니다.
