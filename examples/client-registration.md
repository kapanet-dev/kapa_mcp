<!-- SPDX-License-Identifier: AGPL-3.0-only -->
# 로컬 stdio 등록

기본 설치는 PyPI 최신 릴리스의 `uvx --python 3.12 kapa-mcp`입니다.
[운영체제별 준비·설치·클라이언트 등록](../docs/install.md) 블록을 순서대로 붙여 넣고,
[버전·도구 22개·실제 문항 조회](../docs/maintenance.md#verify-installation)를 확인하세요.
설치 안내는 Claude Code, Codex, Claude Desktop JSON과 Windows MCPB를 다룹니다.
사용을 마치면 [클라이언트 등록을 제거](../docs/maintenance.md#uninstall)할 수 있습니다.

별도로 제공하는 [인증 loopback HTTP](private-http.md)는 stdio 기본 설치에 필요하지 않습니다.
어댑터는 클라이언트 설정을 직접 수정하지 않으며 공개 엔드포인트나 터널을 지원하지 않습니다.
