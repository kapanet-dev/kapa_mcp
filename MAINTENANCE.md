<!-- SPDX-License-Identifier: AGPL-3.0-only -->
# MCP 어댑터 유지보수

> **비공식 프로젝트입니다.** 한국산업인력공단(Q-Net), 국토교통부, 한국감정평가사협회와 무관하며, 이들 기관의 승인·후원을 받지 않았습니다. 공식 정답·법령 해석·감정평가 결과를 보증하지 않으니 중요한 판단은 원문과 공식 자료로 확인하세요.
>
> *Unofficial project — not affiliated with or endorsed by HRDK (Q-Net), the Ministry of Land, Infrastructure and Transport (MOLIT), or the Korea Association of Property Appraisers.*

이 문서는 **로컬 전용 MCP 어댑터 `kapa_mcp`만** 대상으로 한다. 어댑터와 원본 저장소는 공개할 수 있지만 저장소 공개 여부는 접근 권한의 근거가 아니다. 기존 인증·loopback 경계를 유지하고 공개 endpoint·터널 배포나 어댑터를 통한 게시·패키지 업로드를 하지 않는다.
자격증명 파일을 읽거나 토큰·환경 전체를 출력하지 않는다. 개인 경로와 비밀값을 문서에 저장하지 않는다.

## 읽기·사용 입구

- [README: 설치·실행과 도구 계약](README.md)
- [AGENTS: 변경 작업 규칙과 소스 계약](AGENTS.md)
- [PyPI 기반 stdio 설치·등록](docs/install.md)
- [선택적 인증 loopback HTTP](examples/private-http.md)
- [README: 검증과 테스트 명령](README.md#검증), [현재 CI](.github/workflows/ci.yml)

업무 조회는 `kapa_route_task(task)`부터 시작하고 반환된 `entry_documents`를
`kapa_read_document(document_id)`로 읽는다. resources 지원 시 `kapa://entry`와
`kapa://catalog/repositories`도 입구다. 문항은 `kapa_read_question(question_id)`로 읽는다.

## 원본 저장소와의 경계

3저장소 배치(`kapa_exam`, `kapa_skills`, `kapa_knowledge`)의 checkout은 읽기 전용 입력이다. `kapa_edu_1`·`kapa_edu_2`는 checkout이 아니라 `kapa_exam/first`·`kapa_exam/second`를 가리키는 논리 별칭(문서·문항 ID 체계)이다.
각 저장소의 갱신은 **각자의 지침·승인 정책에 따르는 별도 작업**이다.
실행 중인 서버는 원본 저장소의 pull/update, 수집, 색인 갱신, 검토 상태 변경을 자동화하지 않는다.
별도 `kapa-mcp-setup`은 사용자가 명시적으로 실행할 때만 전용 설치 workspace를
생성하고 `--update`로 깨끗한 installer-managed detached snapshot을 bundled pin으로
옮긴다. 기존 연구 checkout에는 사용하지 않는다. [설치 유지보수](docs/maintenance.md)를 따른다.
아래 Git 명령도 어댑터 저장소에서만 실행한다. 재귀 갱신이나 일괄 upstream 갱신은 하지 않는다.
일반 검색·발견·읽기는 현재 로컬 checkout을 읽으며 원격 최신본을 자동으로 가져오지 않는다.
이미 고정된 evidence bundle과 render plan은 원본 변경 후 stale 상태일 수 있다.

## 운영자 업데이트 순서

아래는 Windows PowerShell 예시다. 모든 `<...>`는 승인된 값으로 교체한다.
기존 등록의 Python·workspace·jobs 경로를 로컬에서 확인하되 비밀값은 출력하지 않는다.
이 절차는 안정된 신뢰 호스트의 Windows 저장소 `.venv` 전용이며 sandbox를 제공하지 않는다.
기존 등록의 실제 인터프리터가 다르면 중단하고 별도 승인된 환경별 절차를 준비한다.
자동 재등록이나 사용자 설정 변경은 하지 않는다. 모든 Git 명령은 replacement object를 무시한다.

1. 현재 커밋과 깨끗한 작업 트리를 확인하고 승인된 배포 대상 커밋을 확보한다.
   이전 exact-head 리뷰·CI 및 병합 기록에서 별도로 확보한 `PREVIOUS_APPROVED_COMMIT_SHA`와
   현재 HEAD가 일치해야 한다. 현재 HEAD 자체를 승인 근거로 삼지 않는다.
   변경·미추적 파일, 예상 밖 브랜치, 확인되지 않은 커밋이 있으면 중단한다.
   로컬 작업은 담당자와 별도로 보존·정리하며 reset/clean으로 버리지 않는다.

```powershell
Set-Location -LiteralPath '<ABSOLUTE_ADAPTER_DIRECTORY>' -ErrorAction Stop
$pending = git --no-replace-objects status --porcelain --untracked-files=all
if ($LASTEXITCODE -ne 0 -or $pending) { throw '변경·미추적 파일이 있거나 상태 확인 실패: 중단' }
$branch = git --no-replace-objects branch --show-current
if ($LASTEXITCODE -ne 0 -or $branch -ne 'main') { throw '운영 main checkout 필요: 중단' }
$previousApproved = '<PREVIOUS_APPROVED_COMMIT_SHA>'
$baseline = git --no-replace-objects rev-parse HEAD
if ($LASTEXITCODE -ne 0 -or $baseline -ne $previousApproved) { throw '이전 승인 SHA와 현재 HEAD 불일치 또는 확인 실패: 중단' }
$baseline
$registeredPython = (Resolve-Path -LiteralPath '<ABSOLUTE_REGISTERED_PYTHON>' -ErrorAction Stop).ProviderPath
$projectVenv = Join-Path (Get-Location).ProviderPath '.venv'
$expectedPython = (Resolve-Path -LiteralPath (Join-Path $projectVenv 'Scripts/python.exe') -ErrorAction Stop).ProviderPath
if ($registeredPython -ne $expectedPython) { throw '기존 등록이 저장소 .venv Python과 다름: 중단' }
```

2. 새 조판·bundle·plan 생성 요청을 멈춘다. 소유한 모든 서버의 알려진 job ID를
   `kapa_get_job(job_id)`로 조회해 `preparing`, `queued`, `running`이 없어질 때까지 기다린다.
   성공 또는 실패 등 종료 상태를 확인한 다음 클라이언트의 정상 종료 기능으로
   소유한 stdio 서버를 종료한다. 자동 재접속도 업데이트 동안 멈춘다.
   선택적 HTTP는 직접 소유한 서버의 실행 콘솔·관리자에서 정상 종료한다.
   프로세스 이름으로 일괄 강제 종료하거나 다른 사용자의 서버를 종료하지 않는다.
   어댑터에는 drain/shutdown MCP 도구가 없으므로 이 순서는 운영자가 조율한다.

3. 서버가 멈춘 뒤 작업 트리를 다시 확인하고 승인된 `main`만 fast-forward한다.
   아래 블록은 깨끗한 운영용 `main` checkout에서만 사용한다.
   개발 브랜치라면 중단하고 운영 checkout을 별도로 준비한다.

```powershell
$pending = git --no-replace-objects status --porcelain --untracked-files=all
if ($LASTEXITCODE -ne 0 -or $pending) { throw '변경이 있거나 상태 확인 실패: 중단' }
$branch = git --no-replace-objects branch --show-current
if ($LASTEXITCODE -ne 0 -or $branch -ne 'main') { throw '운영 main checkout 필요' }
git --no-replace-objects fetch --no-recurse-submodules origin main
if ($LASTEXITCODE -ne 0) { throw 'fetch 실패' }
$approved = '<APPROVED_MAIN_COMMIT_SHA>'
$fetched = git --no-replace-objects rev-parse refs/remotes/origin/main
if ($LASTEXITCODE -ne 0 -or $fetched -ne $approved) { throw '승인 SHA와 원격 main 불일치' }
git --no-replace-objects merge-base --is-ancestor HEAD $approved
if ($LASTEXITCODE -ne 0) { throw '분기 또는 로컬 선행 커밋: 중단' }
git --no-replace-objects merge --ff-only $approved
if ($LASTEXITCODE -ne 0) { throw '분기 또는 갱신 실패: 중단' }
$updated = git --no-replace-objects rev-parse HEAD
if ($LASTEXITCODE -ne 0 -or $updated -ne $approved) { throw '최종 HEAD 불일치: 중단' }
$updated
$pending = git --no-replace-objects status --porcelain --untracked-files=all
if ($LASTEXITCODE -ne 0 -or $pending) { throw 'merge 후 변경 또는 상태 확인 실패: 중단' }
```

   divergence·로컬 선행 커밋·승인 SHA 불일치가 있으면 중단한다.
   최종 HEAD가 승인 SHA와 같은지 확인한다. 강제 reset, rebase, 자동 병합으로 우회하지 않는다.

4. 해당 revision의 lockfile로 설치하고 격리된 가상환경 Python으로 버전을 확인한다.

```powershell
$env:UV_PROJECT_ENVIRONMENT = $projectVenv
uv sync --locked --python 3.12
if ($LASTEXITCODE -ne 0) { throw 'lock 설치 실패: 재시작 중단' }
& $registeredPython -I -B -c 'import kapa_mcp; print(kapa_mcp.__version__)'
if ($LASTEXITCODE -ne 0) { throw '설치 버전 확인 실패' }
```

   출력 버전은 승인된 소스의 `src/kapa_mcp/__init__.py`와 비교한다.
   버전 문자열만으로 커밋 일치를 판단하지 말고 위 HEAD도 함께 기록한다.
   `--locked` 실패 시 운영 중 `uv lock`으로 해결하지 않는다.

5. 기존 등록을 유지하고 **실제 클라이언트/세션이 소유한 stdio 프로세스**를 다시 시작한다.
   클라이언트의 재연결·세션 재시작 기능을 사용하고 필요하면 클라이언트를 정상 재실행한다.
   재등록만으로 이미 실행 중인 서버 코드가 교체된다고 가정하지 않는다.
   기존 등록의 가상환경 Python과 명시적 `KAPA_WORKSPACE`, `KAPA_JOBS_DIR`를 사용한다.
   HTTP 사용자는 소유한 서버를 새 환경으로 재실행하고 기존 클라이언트를 재연결한다.
   HTTP는 opt-in `streamable-http`, `127.0.0.1` 전용이며 토큰은 안전한 로컬 환경으로 공급한다.
   명령·URL·로그에 토큰을 남기지 않는다. 자세한 실행 조건은 위 HTTP 안내를 따른다.

## 재시작 후 읽기 전용 확인

- 실제 사용하는 클라이언트에서 초기화와 도구 발견을 확인한다. 토지 비교 파일럿을 포함한 현재 소스 트리는 **22개 도구**다.
- `kapa_list_repositories()`로 저장소의 revision, dirty, warnings를 확인한다.
  기대한 승인 원본 SHA와 비교하고 불명확한 revision·dirty·경고를 성공으로 숨기지 않는다.
- `kapa_route_task(task='<READ_ONLY_CHECK_TASK>')`와 반환된 입구 문서 읽기를 확인한다.
  필요한 문항 읽기·검색·관계 조회도 기존 ID로 확인한다. 조판은 기본 점검에 포함하지 않는다.
- `kapa_get_comparisons(task='공익사업 보상 취득 토지')`로 후보와 두 커밋을 확인한다.
  `kapa_read_skill_page(page_id=…, revision=…)`와 `kapa_read_skill_evidence(evidence_id='act70.version.effective', revision=…)`에는 skills 리비전을 전달한다.
  호출마다 두 HEAD를 한 번씩 확정하며 Git 커밋 객체만 읽는다. 작업 트리 변경은 무시하고 별도 상태 경고를 붙이지 않는다.
  knowledge 결합은 확정된 knowledge 커밋의 잠금이 확정된 skills 리비전과 일치할 때만 허용한다.
  비교 리더는 파싱 전에 승인된 색인·페이지 SHA-256을 확인한다. 기존 `ad46a72` 승인값과 원문 동일성 검사는 유지한다.
  Skills `e0ec78ef9916fef441ee034053eaafc9330809e1`에서만 Knowledge `b4859499ab0e2da007e0966526510f26f1f1b4c2`용 새 색인 검사를 적용한다. 후속 커밋에 승인을 상속하지 않는다.
  동결 원문 `4d1412d9d9d29d06a034277097264b2c65193de5`을 기존 승인본과 대조하고, 달라진 원문이 보상원칙·토지보상·물건보상의 source.md 세 개와 법률 부칙 act.addenda.txt인지 확인한다. 경로 추가·누락 또는 파일별 SHA-256 불일치 시 조회를 보류한다.
  토지보상법 제70조 관계는 판본 `286797`을 사용하고 동결 인용은 `289333`을 유지한다. 비교·페이지·근거에서 `frozen_evidence` 경고와 동결 SHA를 확인한다. 현행 적용 여부를 추론하지 않는다.
  갱신 전에는 두 Skills 커밋에서 `python tools/comparisons.py --check`를 실행하고 색인·페이지·원문 차이와 해시를 독립 검토한다. 승인 후 두 설치 조합에서 조회와 변조 차단을 재검증한다.
  비교 도구는 Git 출력 전체(트리의 미선택 항목 포함)를 읽기 한도에 포함한다. JSON 파싱 전 크기 한도는 비교 색인 512 KiB, 관계 색인 2 MiB, 잠금 64 KiB다.
  `Settings.skill_response_bytes`는 80–1,048,576바이트(기본 1 MiB)다. 이 한도는 도구 결과 JSON에 적용하며 MCP 전송 봉투는 포함하지 않는다.
  실패나 한도 초과는 항상 같은 `withheld` 결과와 `comparison_withheld` 경고를 반환한다. 조회 실패 시 기존 라우팅·검색을 사용할 수 있다.
- 읽은 원문의 revision·sha256·head_verified와 경고를 보존한다.
  어댑터 HEAD와 원본 revision은 서로 다른 값이다. SDK 점검만으로 실제 제품 연결을 단정하지 않는다.

## 고정 근거·계획과 보존 파일

원본이나 어댑터 변경 후 기존 bundle은 `kapa_validate_evidence_bundle(bundle_id)`로
`valid`, `stale`, `checks`를 확인한다. `valid=true`, `stale=false`가 아니면 재사용하지 않는다.
`kapa_get_evidence_bundle`도 변경된 입력이나 불변 출처 부족을 거부한다.
현재 원문을 다시 읽고 새 bundle과 새 plan을 만든다. 기존 고정 파일을 수정하지 않는다.
`kapa_get_render_plan` 조회 성공만으로 현재 원문과 일치한다고 판단하지 않는다.
시작 시 plan 원문 해시와 연결 근거를 다시 검사하며, 변경된 plan은 새로 생성한다.
연구 근거가 필요한 plan에는 `require_evidence=true`와 해당 bundle을 명시한다.
재현성은 법적 검증이 아니며 coverage/gaps와 법적 미검증 경고를 유지한다.

재시작은 중단된 조판을 이어 실행하지 않는다. job/PDF/plan 파일을 보존한다.
job·plan 각 128개는 registry 조회 창이며 평생 실행 할당량이나 디스크 quota가 아니다.
퇴출된 job·plan ID는 다시 조회·시작할 수 없지만 파일은 자동 삭제하지 않는다.
bundle은 활성 128개 창에서 오래된 디렉터리를 archive로 옮기고 정확한 ID로 계속 검증한다.
이 역시 파일 자동 삭제나 디스크 quota를 뜻하지 않는다. 정리 작업은 별도 승인 범위다.

## 롤백

이 절은 로컬 어댑터 체크아웃을 이전 승인 커밋으로 되돌리는 절차다. 게시된 릴리스(태그·GitHub Release·PyPI)는
불변이므로 지우거나 다시 태그하지 않고, 이전 동작을 담은 새 버전으로 같은 후보 → U4 → 승인 → 게시 경로를 거친다
([docs/RELEASING.md](docs/RELEASING.md)의 "롤백" 절). PyPI 사용자는 `kapa-mcp==<버전>`으로 버전을 고정한다.

아래 사전 점검 후 새 요청을 멈추고 위와 같이 job 종료·소유 서버 정상 종료를 확인한다.
작업 트리가 깨끗할 때 1단계에서 독립된 리뷰·CI·병합 기록과 대조한 **동일한 이전 승인 SHA**로
새 로컬 rollback 브랜치를 만든다. 임의의 현재 HEAD나 미검토 조상 커밋으로 대체하지 않는다.
새 PowerShell 세션에서는 이전 승인 기록을 다시 확보·검증해 `$previousApproved`를 설정하고,
실제 기존 등록 경로도 다시 확인해 `$registeredPython`에 설정한다. 현재 HEAD에서 추정하지 않는다.

```powershell
Set-Location -LiteralPath '<ABSOLUTE_ADAPTER_DIRECTORY>' -ErrorAction Stop
if (-not (Get-Variable previousApproved -ErrorAction SilentlyContinue) -or [string]::IsNullOrWhiteSpace($previousApproved)) { throw '이전 승인 기록 재확보·검증 필요' }
$rollbackTarget = git --no-replace-objects rev-parse --verify "$previousApproved^{commit}"
if ($LASTEXITCODE -ne 0 -or $rollbackTarget -ne $previousApproved) { throw '이전 승인 전체 SHA 확인 실패' }
if (-not (Get-Variable registeredPython -ErrorAction SilentlyContinue) -or [string]::IsNullOrWhiteSpace($registeredPython)) { throw '실제 기존 등록 Python 재확인 필요' }
$registeredPython = (Resolve-Path -LiteralPath $registeredPython -ErrorAction Stop).ProviderPath
$projectVenv = Join-Path (Get-Location).ProviderPath '.venv'
$expectedPython = (Resolve-Path -LiteralPath (Join-Path $projectVenv 'Scripts/python.exe') -ErrorAction Stop).ProviderPath
if ($registeredPython -ne $expectedPython) { throw '기존 등록이 저장소 .venv Python과 다름: 중단' }
$pending = git --no-replace-objects status --porcelain --untracked-files=all
if ($LASTEXITCODE -ne 0 -or $pending) { throw '변경이 있거나 상태 확인 실패: 중단' }
```

위 사전 점검에 통과하면 새 요청 차단·job 종료·소유 서버 정상 종료를 완료한다.
그다음 같은 PowerShell 세션에서 아래 전환·설치를 실행한다.

```powershell
git --no-replace-objects switch -c '<NEW_ROLLBACK_BRANCH>' $previousApproved
if ($LASTEXITCODE -ne 0) { throw '롤백 전환 실패' }
$restored = git --no-replace-objects rev-parse HEAD
if ($LASTEXITCODE -ne 0 -or $restored -ne $previousApproved) { throw '롤백 HEAD 불일치: 중단' }
$pending = git --no-replace-objects status --porcelain --untracked-files=all
if ($LASTEXITCODE -ne 0 -or $pending) { throw 'checkout 후 변경 또는 상태 확인 실패: 중단' }
$env:UV_PROJECT_ENVIRONMENT = $projectVenv
uv sync --locked --python 3.12
if ($LASTEXITCODE -ne 0) { throw '롤백 lock 설치 실패' }
& $registeredPython -I -B -c 'import kapa_mcp; print(kapa_mcp.__version__)'
if ($LASTEXITCODE -ne 0) { throw '롤백 버전 확인 실패: 재시작 중단' }
```

이후 기존 클라이언트의 실제 서버를 재시작하고 같은 읽기 전용 확인을 수행한다.
코드 롤백이 registry·bundle·plan 저장 형식의 하위 호환성을 보장하지는 않는다.
호환되지 않으면 기존 jobs를 보존하고 별도의 빈 격리 `KAPA_JOBS_DIR`로 실행한다.
필요한 로컬 실행 설정만 명시적으로 조정하며 기존 registry를 덮어쓰거나 파일을 삭제하지 않는다.

## 공개 저장소 traffic 운영

[Daily traffic](.github/workflows/traffic.yml)는 공통 재사용 워크플로를 호출한다.
기본 브랜치 `main`에 반영한 뒤 매일 03:17 UTC 실행하거나 수동 실행한다.
GitHub 조회수와 clone 수의 누적치이며 uniques는 일별 합계로, 평생 중복 제거한 인원수가 아니다.
첫 성공 실행 전과 raw/Shields 캐시 갱신 전에는 README 배지가 없거나 오류로 보일 수 있다.

운영자가 이 저장소의 Actions repository secret으로 `TRAFFIC_TOKEN`을 등록한다.
fine-grained token은 `kapanet-dev`의 선택 저장소에 대한 **Administration: read-only**와
자동 Metadata read만 필요하며 토큰 소유자의 traffic 관리자 접근도 필요하다.
토큰을 파일·문서·로그에 넣지 않는다. 집계 API에만 이 secret을 사용하고 브랜치
checkout/push에는 `GITHUB_TOKEN`만 사용한다. Actions 정책은 `contents: write`를,
`traffic` 보호 규칙은 정상 push를 허용해야 한다. 강제 push나 보호 규칙 우회는 하지 않는다.

`traffic`은 main 전체 내용에 `.traffic/` 집계 데이터만 추가하고 매일 main을 동기화하는
counting 브랜치다. 수동 개발·main 역병합을 하지 않는다. API는 최근 14일만 제공하므로
최초 실행 이전 이력과 14일 넘는 수집 중단 구간은 복원할 수 없다.
caller는 중앙 재사용 워크플로를 검토된 full commit SHA로 고정한다. 중앙 워크플로는 같은 commit(`job.workflow_sha`)의 scripts를 쓴다. 중앙 변경을 받아들일 때는 해당 commit을 검토한 뒤 이 저장소의 SHA를 명시적으로 올린다. `@main` 같은 가변 참조로 되돌리지 않는다.
이 workflow는 GitHub 저장소 통계 집계이며 MCP endpoint나 어댑터의 게시 기능이 아니다.

## 개발자 변경

feature 브랜치에서 범위를 좁혀 변경하고 `main`에 직접 커밋하지 않는다.
PR에서는 `CHANGELOG.md`를 직접 고치지 말고 [`changes/<slug>.md` 조각](changes/README.md)을 추가한다.
릴리스 때 `python tools/changelog_fragments.py --collect`로 조각을 모은 뒤 기존 릴리스 절차를 따른다.
작은 synthetic fixture의 의미 있는 테스트와 [README 검증 절차](README.md#검증)를 수행한다.
PR 최종 HEAD에 대해 전체 Ubuntu/Windows CI와 리뷰를 확인하고 변경 후 다시 확인한다.
의존성 변경은 명시적 작업에서만 `uv lock`을 실행해 `pyproject.toml`·`uv.lock` diff를 리뷰한다.
현재 고정 SDK `mcp==2.3.0`의 API·초기화·도구·전송 호환성을 검증하며 임의 업그레이드하지 않는다.

## 법령·실무기준 탐색과 판본 확인

kapa_search_knowledge에서 법령명·주제 또는 실무기준 번호로 찾고 반환된 id로 kapa_read_document를 호출한다. 목차 검색 결과의 excerpt_offset을 offset으로 전달한다. 원문 문자 기준이며 max_chars=600이면 발췌와 같은 범위를 읽는다. 다음 페이지는 next_offset을 따른다. 본문 일치가 없으면 첫 부분을 표시한다. Skills의 laws/README.md, laws/by-name.md, appraisal-practice-standards/README.md와 Knowledge의 docs/NAVIGATION.md는 navigation_only인 탐색 자료다. 이전 체크아웃에 없는 파일은 건너뛴다. 복수 분류와 조문 없는 법령, 독립 ID 없는 장은 목차 그대로 확인하며 누락된 ID를 만들지 않는다.

기준일 후보는 Knowledge deps.lock과 vendor 해시를 검증한 pinned_catalog.date_candidates에서 확인한다. name, collection, level은 고정 색인에 있는 경우만 제공하며 전체 주제 배정은 Skills 목차에서 별도로 확인한다. source_document_id는 고정 이력 파일이다. version_ids를 각각 kapa_read_material에 전달하고 관계는 원래 조문·기준 ID로 kapa_get_relations에서 검토한다. 목차와 시행일은 적용 근거가 아니다. dependency 미해결 시 서로 다른 판본을 연결하지 않는다. Skills #88 후보나 현행 본문으로 고정판을 대체하지 않는다.

갱신 시 네 경로와 고정 색인 스키마를 대조하고 uv run --locked --extra test python -m pytest tests/test_workflow.py 를 실행한다.

## 연결 FAQ 위키 검토

[개정 초안](CONNECTION-FAQ.md)은 [위키](https://github.com/kapanet-dev/kapa_mcp/wiki)의 ‘클라이언트 연결 FAQ’와 ‘연결 문제 해결’에 반영할 보조 안내다. 설치 명령과 보안 경계는 저장소와 Pages에서 관리한다.

- 편집은 쓰기 권한이 있는 유지관리자에게만 맡긴다. 저장소 소유자(@kapanet-dev)가 위키 편집 제한 설정과 편집자 권한을 확인하고 공개 여부를 결정한다. PR 병합만으로 게시하지 않는다.
- 릴리스 담당자는 매 릴리스와 등록 방식 변경 때 Home, 두 대상 글, ‘도구 사용 사례’를 함께 읽는다. 설치 안내의 기본 패키지와 소스 설치를 구분하고 등록 방식, 이전 주소에서 이전하는 절차, 링크와 확인일을 점검한다.
- 새 세션에서 설치 확인 예시를 실행한다. 등록만 되고 도구가 없거나 문항 읽기에 실패하면 통과로 기록하지 않는다. 버전 경고는 원본 리비전과 잠금 파일 출처를 확인할 때까지 남긴다.
- 검토자는 예시와 첨부물에서 비밀값·개인정보·비공개 자료가 제거됐는지, 인용·이미지의 재사용 권리와 AGPL-3.0-only 표기가 적절한지 확인한다. 불명확한 자료는 제외한다.
- 연결 이슈에 확인일, 릴리스, 위키 리비전, 클라이언트와 실제 결과, 편집자·검토자 및 승인 또는 보류 사유를 기록한다. 승인 후 게시할 때 Home의 확인일과 각 글의 정본 링크도 다시 확인한다.

## 추가 MCP 디렉터리 검토

[검토 이력 #5](https://github.com/kapanet-dev/kapa_mcp/issues/5)의 초기 전제는 후속 기록과 함께 읽는다. v0.3.2 기준 GitHub·Pages 외에도 [PyPI 설치 안내](docs/install.md)와 [공식 Registry 배포 절차](docs/RELEASING.md)가 있다. 기존 Registry 식별자는 `io.github.kapanet-dev/kapa-mcp`다. 중복 제출하지 않는다. 추가 등록 여부는 미결이며 이 문서는 제출 승인이 아니다.

| 선택지 | 효과와 확인할 조건 |
| --- | --- |
| 기존 채널 유지 | GitHub와 Pages에서 설치 안내를 관리한다. 추가 운영 계정은 필요 없지만 자동 수집된 소개는 별도로 확인한다. |
| MCP Market 등에서 일반 GitHub 저장소로 소개 | 검색 경로가 늘어난다. 각 후보에서 저장소 URL과 Registry ID로 기존 항목을 먼저 찾는다. 이미 있으면 신규 제출 대신 정정 가능성을 검토한다. 설명·설치 예시가 오래될 수 있어 관리 담당자가 필요하다. |

### 제출 전 대조

- [server.json](server.json)의 저장소는 https://github.com/kapanet-dev/kapa_mcp 이다. 비공식 KAPANET-DEV 도구로 소개하고 외부 목록에는 로컬 stdio만 표시한다. 인증된 loopback HTTP는 사용자 로컬 설정이다. 공개 주소, 터널, 원격 실행, 호스팅, 결제나 유료 전환이 필요하면 중단한다.
- [pyproject.toml](pyproject.toml)의 Python 3.12 이상과 [설치 안내](docs/install.md)를 함께 확인한다. v0.3.2의 기본 명령은 `uvx --python 3.12 kapa-mcp==0.3.2`다. 먼저 `KAPA_WORKSPACE` 아래에 `kapa_exam`, `kapa_skills`, `kapa_knowledge`를 준비하고 별도 출력 경로 `KAPA_JOBS_DIR`를 지정한다. 준비 단계가 빠지는 원클릭 예시는 싣지 않는다.
- 자체 코드·문서는 [AGPL-3.0-only](LICENSE)다. 배포 wheel의 METADATA, 프로젝트 선언, README와 후보의 표시를 대조한다. 원본 자료의 이용 조건은 각 출처에서 확인한다. 자료 재배포 권한까지 일괄 표시하거나 다른 라이선스로 대체하지 않는다.
- [#6](https://github.com/kapanet-dev/kapa_mcp/issues/6)에서 대상 태그의 배포물·체크섬, 새 환경 설치와 두 클라이언트의 연결 결과를 확인한다. main 설치 결과는 별도 기록한다. 판본 변경 시 다시 대조한다.
- 후보별로 확인일, 약관·요금 근거 URL, 자동 수집 여부, 소유권 확인 방식, 수정·삭제 창구와 재수집 제외 가능성, 담당자, 제출 문안을 기록한다. MCP Market의 비용과 철회 경로는 미확인이다. 무료·무호스팅 조건이나 정정·철회 수단이 불분명하면 제출하지 않는다. 선행 검증 후 결정권자의 선택과 날짜, 승인 대상·범위를 기록하고 해당 범위에서만 진행한다.

### 정정과 철회

1. 담당자가 항목 URL·ID, 발견일, 잘못된 표시와 비교한 원본 판본을 기록한다. 자동 수집이면 원본 오류와 수집 지연을 구분한다.
2. 정정은 기존 항목의 관리 화면 또는 확인한 지원 창구에서 승인된 교체 문안과 공개 근거 링크로 요청한다. 원본 오류는 먼저 별도 변경으로 바로잡는다. 공개 서버로 오인시키거나 권리를 잘못 표시하면 노출 중단 필요성도 즉시 결정권자에게 알린다.
3. 철회 승인 시 해당 항목의 비공개·삭제와 자동 재수집 제외를 요청한다. GitHub 저장소나 PyPI·공식 Registry 배포물은 변경하지 않는다. 인증 정보나 로컬 설정 파일은 전달하지 않는다.
4. 접수 번호와 재확인일을 기록한다. 로그아웃 상태에서 직접 링크와 검색 결과를 확인하고 다음 수집 후 재노출 여부를 확인한다. 미반영·거절·재노출은 미해결로 남겨 같은 접수 건으로 후속 확인하고 담당자에게 알린다.
