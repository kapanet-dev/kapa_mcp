---
title: "유지관리자용 PyPI·MCPB 릴리스 체크리스트"
description: "유지관리자가 PyPI 패키지와 MCPB 번들의 배포 환경을 준비하고 릴리스 후보 검증, 공개 채널 점검과 롤백 절차를 확인하는 안내입니다."
---
<!-- SPDX-License-Identifier: AGPL-3.0-only -->
# 관리자 릴리스 체크리스트

- [ ] 저장소 루트의 `MAINTENANCE.md`에서 ‘연결 FAQ 위키 검토’를 수행하고 실제 연결 결과와 게시 승인 상태를 기록한다.

배포는 유지관리자의 명시적인 릴리스 작업이다. 패키지와 MCPB에 원본 데이터나
자격증명을 넣지 않으며, 설치된 MCP 서버는 계속 로컬 전용으로 실행된다.

배포 후 사용자 관점의 동작은 [설치 성공 확인](maintenance.md#verify-installation) 절차를 따른다.

## 한 번만 설정

1. GitHub 저장소 **Settings → Environments**에서 `pypi`와 `testpypi`를 각각
   생성한다. 두 환경 모두 승인된 릴리스 태그만 배포하도록 제한한다(Deployment
   branches and tags → Selected branches and tags → Tag 규칙 `v*`, 브랜치 허용
   없음). 가능하면 `pypi`에 필수 검토자를 지정하고 자기 승인과 관리자 우회를
   차단한다. `testpypi`도 팀의 승인 정책에 맞춰 검토자 규칙을 설정한다. 저장소
   태그 규칙으로 `v*` 태그의 생성·변경·삭제도 승인된 유지관리자로 제한한다.
2. PyPI에 프로젝트가 없으면 [Pending Publisher](https://pypi.org/manage/account/publishing/),
   이미 있으면 프로젝트 설정의 [Trusted Publisher](https://docs.pypi.org/trusted-publishers/adding-a-publisher/)에
   GitHub Actions 게시자를 추가한다. TestPyPI에서 리허설하려면
   [TestPyPI에도 별도로 등록](https://test.pypi.org/manage/account/publishing/)한다.

   | 항목 | PyPI | TestPyPI |
   | --- | --- | --- |
   | 프로젝트 이름 | `kapa-mcp` | `kapa-mcp` |
   | GitHub 소유자 | `kapanet-dev` | `kapanet-dev` |
   | 저장소 이름 | `kapa_mcp` | `kapa_mcp` |
   | 워크플로 파일명 | `publish-pypi.yml` | `publish-pypi.yml` |
   | GitHub 환경 이름 | `pypi` | `testpypi` |

   프로젝트 이름이 이미 다른 계정에 속해 있다면 그 이름으로 게시할 수 있는지 먼저
   확인한다. PyPI API 토큰이나 Registry PAT는 등록하지 않는다.
3. MCP Registry는 GitHub OIDC로 `io.github.kapanet-dev/kapa-mcp`에 게시한다.
   README의 `mcp-name:` 주석이 PyPI 설명에 포함되어야 한다. PyPI 게시 및 번들 확인을
   마친 뒤에만 Registry 등록이 실행되며, TestPyPI 리허설은 등록하지 않는다.

## 버전마다 확인

- [ ] 릴리스 커밋의 `pyproject.toml`, `uv.lock`, `manifest.json`, `server.json` 버전을
  맞춘다. 태그는 `vX.Y.Z` 또는 `vX.Y.Z-rc.N`이다. RC라면 Python 버전과
  `server.json`의 `pypi` 패키지 버전은 `X.Y.ZrcN`, MCPB 매니페스트와 서버 Registry
  버전은 `X.Y.Z-rc.N`이다. `uv lock` 후 변경을 검토한다.
- [ ] `python tools/changelog_fragments.py --collect`로 변경 이력을 정리한다.
- [ ] 테스트, 엄격한 문서 빌드, workflow lint를 실행한다. `uv build` 결과의 sdist와
  wheel을 확인하고 소스 체크아웃 밖에서 wheel의 stdio 초기화를 검사한다. sdist는
  TestPyPI 수동 경로에서만 올라간다. production PyPI에는 staging에서 한 번 빌드한
  B wheel 하나만 올라가며 sdist는 게시되지 않는다(`promote_candidate.py`, `publish-pypi.yml`).
- [ ] 필요하면 **Publish Python distributions** 워크플로를 해당 태그 ref에서 수동
  실행하고 `target: testpypi`를 선택한다. 환경 승인 후 TestPyPI에만 게시된다.
- [ ] 해당 릴리스 커밋에서 `python -I -B scripts/build_mcpb.py --tag vX.Y.Z --output dist/bundle`
  (RC는 실제 태그로 교체)를 실행한다. MCPB 자동 릴리스 워크플로는 여전히 비활성이다.
  초안 GitHub Release에 빌더가 만든 `.mcpb`, `.sha256`, `server.json`을 첨부한다.
  기존 파일명·해시를 새 릴리스에 재사용하지 않는다. 저장소 루트의 `server.json`은
  빌드 템플릿이므로 게시하지 않는다.
- [ ] 검토된 태그로 GitHub Release를 게시한다. `publish-pypi.yml`은 승인을 두 번 받는다.
  먼저 `build` job이 `candidate-approval` 환경 승인을 받은 뒤 `APPROVED_HANDOFF`로 승격
  검사를 다시 하고, 이어서 `publish` job이 `pypi` 환경 승인을 받아 OIDC로 올린다. 성공한
  프로덕션 PyPI 실행만 **Publish to MCP Registry**를 시작한다. 후속 작업은 동일한
  커밋에서 생성한 번들과 공개 릴리스 첨부 파일이 바이트 단위로 일치해야 OIDC 게시를
  진행한다. PyPI 전파 지연이나 누락된 첨부는 원인을 해결한 다음 Registry 실행만
  재실행한다. 이미 업로드된 PyPI 배포본은 덮어쓰지 않는다.
- [ ] PyPI의 버전, Registry의 버전과 설치 메타데이터, 릴리스 번들 SHA-256을 확인한다.

공식 문서: [PyPI Pending Publisher](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/),
[MCP Registry GitHub OIDC](https://modelcontextprotocol.io/registry/github-actions),
[Registry 패키지 형식과 소유권 검증](https://modelcontextprotocol.io/registry/package-types),
[`server.json` 스키마](https://static.modelcontextprotocol.io/schemas/2025-12-11/server.schema.json).

## 업데이트 후보 (staging만, production 차단)

관리자는 `v*` 보호 태그와 `candidate-staging` 환경의 `v*` 태그 제한을 먼저 설정한다(이 환경에는 reviewer가 없다). 설정이 확인되지 않으면 실행하지 않는다. 태그에서 **Stage update candidate**를 수동 실행한다. 오프라인 리허설은 runner 자신의 행(Linux x86-64/Python 3.12/stdio SDK)만 설치해 시험하므로 `MARKETPLACE_ROWS`에 `linux/x86_64`가 있어야 한다. B는 해당 태그에서 한 번 빌드한 wheel이다. A(롤백 기준)는 `kapa_exam` 3저장소 배치로 이미 게시된 이전 릴리스로, `tools/stage_candidate.py`의 `BASELINE`(버전·태그 커밋·PyPI wheel URL·SHA-256)에 지정한다. 현재 `BASELINE`은 계약 v2로 게시된 0.3.2(태그 `v0.3.2` 커밋, PyPI wheel URL, 불변 Release 자산과 같은 SHA-256)다. A는 고정 SHA-256의 PyPI wheel과 그 커밋의 의존성 lock을 쓰고 A→B→A를 확인한다. 릴리스를 게시할 때마다 다음 후보 전에 `BASELINE`을 방금 게시한 버전으로 갱신한다(`None`은 첫 게시 전에만 쓰며 그때는 B만 준비·확인한다). 각 슬롯은 세 Git bundle(`kapa_exam`, `kapa_skills`, `kapa_knowledge`)과 적용 플랫폼의 잠금 의존 wheel들을 저장한다. 이 결과는 호스트별 U4 승인을 대신하지 않는다.

### 보호 설정과 운영 순서

- 사람이 PyPI Owner 권한과 기존 `publish-pypi.yml`/`pypi` Trusted Publisher를 확인한다. U4 workflow와 승인 체계가 준비되기 전에는 **PyPI 환경에서 모든 production 배포를 차단**한다. 이미 옛 게시 코드가 있는 `v0.2.1` 등 과거 태그의 재실행도 환경에서 거절해야 한다. 이후 `v*` 중 검증된 신규 태그만 허용한다. 기존 태그를 바꾸지 않는다.
- GitHub admin: MCP `v*`·허브 `sync-*` 생성/변경/삭제 ruleset, immutable releases, `candidate-staging`과 `candidate-approval`의 `v*` tag-only 제한, Pages 소스 Actions·보호 main 배포·이전 workflow 재실행 차단을 설정한다. 현재 설정(2026-12-11 API 확인): `candidate-staging`·`candidate-approval`·`u4-authorization`·`candidate-u4`·`pypi`·`testpypi`는 모두 `v*` tag-only이고 브랜치는 허용하지 않는다. `candidate-approval`·`u4-authorization`·`candidate-u4`·`pypi`는 reviewer `kapanet-dev`의 승인이 필요하다. `candidate-staging`과 `testpypi`에는 reviewer가 없다. 어느 환경에도 wait timer는 없다. 이 프로젝트에는 별도 사람 계정이 없어 `prevent_self_review`는 꺼져 있다(단일 계정의 결정된 잔여 위험). 독립 모델 리뷰와 Codex 리뷰를 PR에 남기지만 동일 계정 장악 시 승인·설정을 함께 변조할 수 있다.
- 후보 `v0.3.0`은 새 태그에서만 빌드한다. producer `tools/comparisons.py --check`를 고정 커밋에서 수행한다. 네트워크 namespace 생성 또는 격리 확인 실패 시 리허설은 중단한다. 실제 부트스트랩은 후속 PR에서 추가한다.
- 관리자가 새 태그의 **draft**를 만들고 Registry용 기존 MCPB·sidecar·server.json을 준비한다. 보호 환경 `candidate-approval`의 `APPROVED_HANDOFF` JSON은 `candidate`(repo, workflow, tag, commit, run, attempt, artifact_id, artifact_sha256), `u4`(commit, run, attempt, artifact_id, artifact_sha256), `release_id`, 원본 `evidence.json`의 `evidence_sha256`과 아래 계약 v2 필드를 갖는다. 후보/증거 자신에서 승인값을 복사해 자동 승인하지 않는다. 향후 보호된 `update-u4.yml`이 같은 후보를 시험하여 `u4-<run>-<attempt>` zip에 `evidence.json` 하나를 넣어야 한다. 그 전에는 production을 열지 않는다.
- **Attach approved candidate**는 GitHub API에서 두 실행의 성공·시도·소유권과 다운로드 digest를 독립 확인한 후 승인된 draft에만 기존 바이트를 붙인다. 실패 시 draft를 공개하지 않는다. 같은 이름의 다른 자산을 덮어쓰지 않는다(`--clobber` 없음). 중단 후 재실행하면 첫 업로드 전에 draft의 기존 자산을 모두 대조해, 상태 `uploaded`·크기·GitHub `digest`(sha256)가 로컬 파일과 같은 자산은 건너뛰고 없는 자산만 올린다. 같은 이름인데 하나라도 다르거나 업로드가 끝나지 않은 자산이 있으면 아무것도 올리지 않고 `existing release asset differs`로 멈춘다. 이 재개는 draft에서만 적용되며 공개된 불변 Release에는 `attach`가 `attach requires draft`로 거부된다. 사람이 draft를 공개하면 `release.published`가 같은 검사를 다시 하고 **불변 Release**의 파일 digest를 확인한 뒤 B wheel만 원래 이름으로 PyPI OIDC job에 넘긴다. Registry는 종전의 publish 성공·MCPB 비교가 필요하다. TestPyPI는 별도 수동 경로다. 로컬 시험은 가짜 API만 쓰며 어떤 원격 Release나 PyPI도 수정하지 않는다.

### 마켓 계약 v2 (3핀 `kapa_exam` 배치 전용)

검증 정본은 허브 `tools/update_sync/marketplace_v2.py`이고, `tools/vendor/marketplace_v2.py`는 그 파일의 바이트 그대로의 사본이다. 해시 고정은 `tools/marketplace_stage.py`의 `VERIFIER_SHA256` 한 곳뿐이며(시험이 사본 바이트와 대조), 허브 파일이 바뀌면 사본과 이 상수를 함께 갱신한다. 병합 순서는 허브 PR 먼저 → 병합된 허브 main의 파일 SHA-256을 `VERIFIER_SHA256`과 다시 대조 → MCP PR이다. 구 4핀·v1 계약·0.2.1 기준선은 없으며, v2 실패 시 v1로 낮추지 않는다.

**게시 스위치:** `tools/promote_candidate.py`의 `V2_PUBLICATION`은 2026-12-11 검토 PR에서 `True`로 켰다. 병합된 세 구현 SHA 조합(허브 `f622ec5`의 `tools/update_sync/marketplace_v2.py` = 사본 = `VERIFIER_SHA256` `4e83a4f0…d94d`, MCP `e68952a`, U4 workflow #46)을 오프라인으로 다시 대조한 뒤다. `publish-pypi.yml`은 `release: published`에서 **태그 커밋의 코드**로 돌기 때문에 이 값은 태그를 달기 전에 그 커밋에 들어 있어야 한다. 켜져 있어도 보호 입력(`candidate-approval`의 `APPROVED_HANDOFF`), U4 증거와 `verify_reports`, 불변 Release와 자산 digest, 보호된 운영 기록 검사, `candidate-approval`·`pypi` 두 번의 승인은 그대로 적용된다. 실호스트 U4는 같은 태그에서 게시 전에 통과해야 한다. 다시 끄려면 검토된 PR로 `False`로 바꾸며(`publish`는 API 호출 전에 `v2 publication disabled`로 멈춘다), 환경변수·플래그 우회는 없다. `attach`는 draft에 바이트를 붙일 뿐 게시가 아니다.

**staging(producer):** `candidate-staging` 환경 변수 `REQUIRED_CLAUDE_VERSION`(시험할 실제 Claude Code 버전)과 `MARKETPLACE_ROWS`(공백 구분 `os/arch`, 예: `windows/x86_64 linux/x86_64`; 허용값은 허브 `HOSTS`와 같은 네 가지)가 필요하고, `STABLE_SHA256`(현재 운영 기록, 즉 직전 승격이 공개된 불변 Release에 붙인 `promotion.v2.json` 자산 바이트의 SHA-256. 첫 운영 세트 전에는 빈 값)을 둔다. `stage_candidate.py prepare --rows`는 각 슬롯의 `uv.lock`을 `uv export`(해시 포함)한 다음, **행마다** `uv pip compile --python-platform <행>`으로 그 행 플랫폼의 집합을 풀고(잠금 버전과 다르면 `row resolution`), 잠금 해시로 `pip download --no-deps --platform <행 태그> --python-version 3.12 --abi cp312`를 받는다. runner 플랫폼으로 풀지 않는다. 행별 파일 목록은 `closures.json`의 `rows`에 남는다. 이어서 `marketplace_stage.py`가 `payload.v2.json`(release identity, 세 핀, `knowledge_skills == vendor == pins.kapa_skills`, B 파일 전체, 행, `baseline_sha256`)을 만든다. `baseline_sha256`은 후보가 정하지 않고 `STABLE_SHA256`(보호 상태)을 그대로 쓴다. 첫 운영 세트 전에는 `null`이고 `rollback` 검사가 요구되지 않았다. 0.3.2 게시 후에는 `STABLE_SHA256`이 0.3.2 Release의 `promotion.v2.json` digest이므로 모든 행 보고에 `rollback`이 필요하다. 마지막으로 workflow가 허브 검증기 CLI(`python -I -B tools/vendor/marketplace_v2.py <payload> <B 디렉터리>`)를 실제 산출물에 돌린다. `tests/test_marketplace_roundtrip.py::test_workflow_producer_roundtrip`은 이 workflow 단계의 명령을 그대로 읽어 오프라인 합성 입력(루프백 PEP 503 색인, 합성 Git 미러)으로 실행하고 → 검증기 → MCP 운영 게이트(`attach`) → 허브 `serve`까지 게시 없이 왕복한다. producer나 검증기 호출을 workflow에서 지우면 실패한다.

**U4 승인 1회 사용:** `tools/u4_trial.py:rehearse`는 보호 입력(후보·issuer receipt, 승인 digest, 신뢰한 run/attempt, 시험 패키지 바이트, ledger)을 받아 허브 `consume_trial`로 `u4-<run>-<attempt>`를 시험 콜백 **이전에** 원자적으로 기록한다. 내구성 선택: 향후 보호 U4 workflow는 consume과 모든 행 시험을 **한 job**에서 수행하고, job 시작 시 trial/candidate 디렉터리 밖(예: `$RUNNER_TEMP/u4-ledger`)에 만든 `DirectoryLedger`를 쓴다. 같은 job 안의 재시도·새 디렉터리·동시 호출은 같은 O_EXCL 기록에 막힌다. 재실행은 attempt 번호가 바뀌어 run/attempt 결속 승인과 맞지 않는다. 같은 attempt의 두 번째 job은 `rehearse`를 부르면 안 되며, 한 run에는 같은 이름 `u4-<run>-<attempt>` 산출물을 한 번만 올릴 수 있다(승격은 그 산출물만 받는다). job을 나눠야 하면 같은 `claim(key, record) -> bool` 규약의 원격 기록(이미 있으면 실패하는 ref 생성 등)을 넘긴다. ledger가 trial 디렉터리 안에 있으면 `ledger inside trial directory`로 거부한다. U4 승인은 운영 권한이 아니다: `serve`에 넣으면 `setup_required`다.

**승격(MCP 운영 게이트):** `APPROVED_HANDOFF`에는 `candidate`, `u4`, `release_id`, `evidence_sha256`, `package_sha256`, `payload_sha256`, `required_rows`(행별 closure digest), `report_digests`(정렬 키·compact ASCII JSON 보고서별 digest), `sequence`, `withdrawn_sequences`, `stable_sha256`(현재 운영 기록 `promotion.v2.json` 자산 바이트의 SHA-256; 첫 세트(sequence 1)에서만 `null`), `stable_release_id`(현재 운영 세트를 게시한 Release의 숫자 ID; 첫 세트에서만 `null`)가 필요하며 후보가 아닌 보호 환경에서 온다. payload의 `baseline_sha256`이 이 값과 다르면 `protected baseline`으로 거부하고, 값이 있으면 모든 행 보고에 `rollback`이 필요하다. `promote_candidate.py`는 handoff로 바이트를 검증한 뒤 허브 `binding`(실제 B 파일로 `verify_assets`) → payload와 `closures.json` 일치(`untested closures`) → 승인 digest 일치 → `verify_reports`(보호 기준선, 행 누락·바꿔치기·다른 후보·자산·`launch` 증거) → `publication`(보호된 현재 운영 기록 원문 바이트)으로 `promotion.v2.json`을 만들어 draft에 함께 붙인다. **보호 기록의 출처:** 현재 운영 기록은 직전 승격이 만들어 **공개된 불변 Release**(`stable_release_id`)에 붙인 `promotion.v2.json` 자산 그대로다. `promote_candidate.py`는 그 Release가 draft가 아니고 immutable이며 승격 대상 Release와 다른지 확인하고(`stable release id`, `protected stable release`), 업로드 완료된 `promotion.v2.json` 자산 하나의 digest가 승인된 `stable_sha256`과 같을 때만(`stable record asset`) 내려받아, 받은 바이트의 SHA-256을 다시 `stable_sha256`과 대조한다(`stable record digest`). 후보 artifact나 U4 증거에서는 읽지 않는다. 신뢰의 근거는 보호 승인의 digest이며, Release는 그 digest를 가진 바이트를 찾는 위치일 뿐이다. 허브 `publication`은 이 바이트로 sequence가 보호 기록보다 엄격히 큰지(`sequence high-water`, 재사용·하강 거부), 철회 목록이 보호 기록의 철회를 모두 포함하는지(`withdrawal monotone`), 보호 기록보다 낮은 릴리스 태그로의 롤백이 보호 기록의 sequence를 철회하는지(`rollback withdrawal`)를 확인한다. 이 파이프라인에서 롤백은 이전 태그의 재승격이 아니라 이전 동작을 담은 **새 상위 버전**의 승격이다([롤백](#rollback)). 그래서 `rollback withdrawal`은 발동하지 않고, 대체된 세트의 철회는 `APPROVED_HANDOFF.withdrawn_sequences`에 승인자가 직접 넣은 값에만 의존한다. U4 `evidence.json`은 `{"reports": {"행 ID": {...}}}`이고, Claude 행 보고는 `contained_bootstrap` 불리언이 아니라 `launch`(선언 인수 `["-I","-B","${CLAUDE_PLUGIN_ROOT}/entry.py"]`, 호스트가 치환한 관측 argv, 절대 Python·플러그인 루트·entry 실제 경로와 digest, 프로젝트와 다른 cwd, allowlist 환경 키)를 담아야 한다. 운영 플러그인 기동은 별도로 인증한 `stable.lock` digest와 `promotion.v2.json`만 `serve`에 넘긴다(허브 `stable.lock`은 아직 구현되지 않았다). **U4 workflow(PR ④):** 발급 `authorize-u4.yml`(보호 환경 `u4-authorization`, 변수 `U4_CANDIDATE` = `{"candidate": 후보 receipt, "skills_ref": kapa_skills 40자리 커밋}`)은 먼저 dispatch해 둔 **대기 중** `update-u4.yml` run/attempt에 대해 후보·플러그인 패키지 digest(kapa_skills `packaging/packages.lock.json`의 `claude-code/kapa`)·run/attempt를 묶은 `authorization.json`을 만든다. 패키지의 `runtime.json`이 이 후보의 release identity와 payload SHA-256을 가리키지 않으면 발급하지 않는다. `update-u4.yml`의 `claim` job(보호 환경 `candidate-u4`, 변수 `U4_PROTECTED` = `candidate`·`issuer` receipt, `authorization_sha256`, `skills.{base_ref,candidate_ref}`(base A 패키지는 `claude-code/kapa`·`codex/kapa`를 모두 갖고 판이 B와 달라야 한다), `stable_sha256`, `claude_version`, `codex_version`)만 승인을 소비한다. 행마다 다른 runner가 필요하므로 runner 안 `DirectoryLedger` 대신 원격 `RefLedger`(`refs/u4-claims/u4-<run>-<attempt>` 생성, 이미 있으면 실패)를 쓰며 이 job만 `contents: write`를 갖고 후보 코드를 실행하지 않는다. `trial` 행 job(`linux-x86-64`, `windows-x86-64`)은 같은 attempt와 원격 claim을 확인하고 같은 binding을 다시 계산한 뒤, 깨끗한 HOME에서 Claude Code·Codex로 A(`base_ref`)→B(`candidate_ref`)→고정 A 재설치(Claude Code는 GitHub 마켓플레이스를 사용자 설정 `extraKnownMarketplaces`에 선언하고 다른 커밋의 재등록을 `declared`로 거부하므로, `marketplace remove`(옵션·데이터 삭제) 대신 선언된 커밋만 바꾼 뒤 다시 등록하고 `python` 옵션과 플러그인 데이터 디렉터리가 남는지 확인한다), 설치 사본 해시, `plugin:kapa:kapa` 하나와 실제 부트스트랩의 `launch` 증거, 동의 전 다운로드 없음, Codex 스킬 발견·MCP 0개, 검증 자산으로 오프라인 준비한 슬롯의 중단 복구·도구 probe를 확인한다. `evidence` job은 모든 행을 허브 `verify_reports`로 검사한 뒤에만 `u4-<run>-<attempt>`(`evidence.json` 하나)와 별도 `u4-codex-…`를 올린다. 실행 행이 없는 `linux/aarch64`·`macos/arm64`를 staging에 넣으면 evidence가 실패한다(미지원). 운영 `serve`는 그대로 닫혀 있다. 게시는 위 게시 스위치와 승격 게이트를 따른다.

### 롤백 (새 버전으로만) { #rollback }

태그와 Release는 되돌리지 않는다. `v*` ruleset이 태그 생성·변경·삭제를 막고 게시된 Release는 immutable이며, PyPI는 같은 버전을 다시 올릴 수 없다. 그래서 롤백은 **새 버전 번호**로 출시한다. 예를 들어 0.3.2를 되돌릴 때는 이전 동작을 다시 담은 0.3.3을 만들어 같은 경로(태그 → **Stage update candidate** → U4 → `candidate-approval` 승인 → 게시)를 그대로 거친다. 이전 태그(예: `v0.3.1`)를 다시 승격할 수는 없다: 승격은 그 태그의 Stage run과 같은 태그를 가리키는 **draft** Release를 요구하고(`promote_candidate.py`의 `staging ref`, `release identity`, `attach requires draft`), 게시된 Release는 immutable이라 `promotion.v2.json`을 더 붙일 수 없으며, PyPI wheel 이름도 버전마다 하나다(`release wheel`). 따라서 롤백 = 이전 소스(A)로 만든 새 버전의 새 Release·wheel·U4·**더 높은 sequence**다.

**대체된 세트 철회는 수동이다.** 허브 `publication`의 `rollback withdrawal`은 새 후보 태그가 보호 기록보다 **낮을 때만** 보호 세트의 철회를 요구한다. 롤백 버전(예: 0.3.3)은 태그가 더 높으므로 이 검사가 발동하지 않는다. 되돌리는 대상 세트(B)를 철회하려면 승인자가 `APPROVED_HANDOFF.withdrawn_sequences`에 B의 sequence를 직접 넣어야 한다. 허브 `stable_set.py handoff`는 기존 철회 목록만 그대로 이어 주며 B를 자동으로 더하지 않는다. 넣지 않으면 허브 세트 페이지에서 B는 "철회됨"(되돌리거나 새로 설치하지 말 것)이 아니라 "대체됨"으로만 표시되고, 이후 승격의 철회 목록에도 B가 남지 않는다. 첫 운영 세트(0.3.2, sequence 1)는 영향이 없다. 철회를 별도 승인 입력이나 검사로 강제할지는 아직 결정하지 않았다. 태그를 지우거나 다시 붙이지 않고, Release를 삭제하거나 자산을 바꾸지 않으며, PyPI 배포본을 지우지 않는다(필요하면 yank만 검토). 사용자는 `kapa-mcp==<버전>`으로 원하는 버전을 고정해 설치한다.

0.3.0~0.3.2 첫 게시에서 얻은 교훈:

- 태그는 바꿀 수 없으므로 태그를 만들기 전에 관련 workflow를 실제 모드(실제 환경·변수·호스트)로 리허설한다. 0.3.0과 0.3.1 태그는 workflow 오류로 게시되지 못한 채 남았고 그 draft는 삭제했다. 같은 번호를 재사용하지 않는다.
- GitHub 변수(`APPROVED_HANDOFF`, `U4_PROTECTED`, `STABLE_SHA256` 등)는 파일이나 stdin으로 BOM 없는 바이트를 넘겨 설정한다(예: `gh variable set NAME --env <환경> < value.json`). Windows PowerShell 5.1의 파이프·`Out-File`은 BOM이나 CRLF를 붙일 수 있다. 설정 후 `gh api`로 값을 다시 읽어 원본과 바이트 단위로 비교한다.

> **비공식 프로젝트입니다.** 한국산업인력공단(Q-Net), 국토교통부, 한국감정평가사협회와 무관하며, 이들 기관의 승인·후원을 받지 않았습니다. 공식 정답·법령 해석·감정평가 결과를 보증하지 않으니 중요한 판단은 원문과 공식 자료로 확인하세요.
>
> *Unofficial project — not affiliated with or endorsed by HRDK (Q-Net), the Ministry of Land, Infrastructure and Transport (MOLIT), or the Korea Association of Property Appraisers.*

## 공개 채널 유지보수

- [ ] 배포가 끝나면 저장소 루트에서 `python -IB tools/audit_channels.py`를 실행한다. 매주 화요일 11시 17분(KST)에도 같은 검사를 예약한다. Actions의 Published channel metadata에서 수동 재검사할 수 있다.
- [ ] 공식 MCP Registry의 최신 활성 판본과 GitHub 최신 정식 릴리스, PyPI 공개 판본을 대조한다. MCPB 주소와 SHA-256은 GitHub 자산 메타데이터 기준이다. 이 검사는 설치 시험과 실제 파일 검증을 대체하지 않는다.
- [ ] 실패하면 다른 채널로의 배포를 보류한다. 네트워크 장애와 반영 지연은 복구 후 재검사하고, 불일치가 지속되면 #5에 판본과 실패 항목을 기록한다. 직전 검증판을 안내하고 정정 릴리스 후 설치·조회 시험을 다시 수행한다. 기존 태그를 덮어쓰지 않는다.
