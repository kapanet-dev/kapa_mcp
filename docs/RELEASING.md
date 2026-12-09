<!-- SPDX-License-Identifier: AGPL-3.0-only -->
# 관리자 릴리스 체크리스트

배포는 유지관리자의 명시적인 릴리스 작업이다. 패키지와 MCPB에 원본 데이터나
자격증명을 넣지 않으며, 설치된 MCP 서버는 계속 로컬 전용으로 실행된다.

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
  wheel을 확인하고 소스 체크아웃 밖에서 wheel의 stdio 초기화를 검사한다.
- [ ] 필요하면 **Publish Python distributions** 워크플로를 해당 태그 ref에서 수동
  실행하고 `target: testpypi`를 선택한다. 환경 승인 후 TestPyPI에만 게시된다.
- [ ] 해당 릴리스 커밋에서 `python -I -B scripts/build_mcpb.py --tag vX.Y.Z --output dist/bundle`
  (RC는 실제 태그로 교체)를 실행한다. MCPB 자동 릴리스 워크플로는 여전히 비활성이다.
  초안 GitHub Release에 빌더가 만든 `.mcpb`, `.sha256`, `server.json`을 첨부한다.
  기존 파일명·해시를 새 릴리스에 재사용하지 않는다. 저장소 루트의 `server.json`은
  빌드 템플릿이므로 게시하지 않는다.
- [ ] 검토된 태그로 GitHub Release를 게시하고 `pypi` 환경 승인을 확인한다. 성공한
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

관리자는 `v*` 보호 태그와 `candidate-staging` 환경의 태그 제한·승인을 먼저 설정한다. 설정이 확인되지 않으면 실행하지 않는다. 태그에서 **Stage update candidate**를 수동 실행한다. Linux x86-64/Python 3.12/stdio SDK 하나를 시험한다. A는 기존 PyPI wheel의 고정 SHA-256과 v0.2.1 커밋의 의존성 lock, B는 해당 태그에서 한 번 빌드한 wheel을 쓴다. A와 B 각각 네 Git bundle과 적용 플랫폼의 잠금 의존 wheel들을 저장한다. 실제 로컬 stdio 클라이언트로 A→B→A를 확인한다. 이 결과는 호스트별 U4 승인을 대신하지 않는다.

선택한 실행의 저장소·workflow 경로·run ID·attempt·tag·peeled commit·artifact ID·archive SHA-256을 보호 승인 레코드에 보존한다. 만료·재실행은 다른 후보이며 재시험한다. 이후 승격 작업에서 승인 레코드와 별개로 Actions API의 성공 실행/시도 및 소속 artifact 메타데이터를 확인한 뒤 `tools/staged_handoff.py EXPECTED.json OBSERVED.json ARTIFACT.zip NEW_DIRECTORY`에 전달한다(두 JSON 모두 후보 zip에서 받지 않는다). 이 도구는 검증 후 파일별로 복사만 한다. 출시 담당 workflow는 향후 그 디렉터리의 `A-`/`B-` 자산과 `closures.json`을 같은 태그의 불변 Release에 **바이트 그대로** 첨부하고, PyPI에는 B wheel 원래 파일명으로 동일 바이트를 전달해야 한다. 이 PR에는 게시 권한도 stable 포인터도 없다. 기존 수동 TestPyPI 경로는 별도이고 Registry 게이트/MCPB 비교는 그대로다. 실제 부트스트랩은 PR ③에서 추가·동결하며, PR ④의 익명 다운로드/U4 검증까지 production을 열지 않는다.
> **비공식 프로젝트입니다.** 한국산업인력공단(Q-Net), 국토교통부, 한국감정평가사협회와 무관하며, 이들 기관의 승인·후원을 받지 않았습니다. 공식 정답·법령 해석·감정평가 결과를 보증하지 않으니 중요한 판단은 원문과 공식 자료로 확인하세요.
>
> *Unofficial project — not affiliated with or endorsed by HRDK (Q-Net), the Ministry of Land, Infrastructure and Transport (MOLIT), or the Korea Association of Property Appraisers.*
