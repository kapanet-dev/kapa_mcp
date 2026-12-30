---
title: "시도별 공시가격 집계 대조"
description: "검증된 로컬 공시가격 집계와 허브 또는 Skills 결과를 한 시도씩 대조하는 방법과 JSON 입력 형식, 결과 상태를 설명합니다."
---
<!-- SPDX-License-Identifier: AGPL-3.0-only -->
# 공시가격 단일 시도 대조

[KAPA MCP 시작 안내](index.md)에서 설치와 사용 범위를 확인할 수 있다.

공시가격을 준비한 로컬 작업공간에서 설치된 패키지로 실행한다.
공개 집계만 사용한다. 거래 ACTIVE, 사건 자료, 원천 키는 입력 대상에서 제외한다.

```sh
python -m kapa_mcp.compare_price /workspace apartment 2026 서울특별시 < peer.json
```

허브 또는 Skills 결과를 아래 합성 예시와 같은 단일 JSON 객체로 변환한다.
판본과 해시는 비교 대상이 직접 제공한 값으로 채운다. 시도명은 원문 그대로 사용한다.
지역코드는 현재 MCP 집계에 없어 검증하지 않는다. 기준은 해당 연도 1월이다.

```json
{"status":"ok","repo_id":"kapanet-dev/kapa-official-prices-apartment","revision":"예시판본","train_sha256":"예시해시","year":2026,"category":"apartment","sido":"가도","unit":"원","records":2,"mean_price":150}
```

정수와 실수 표기까지 일치해야 한다. match 또는 명시적 0건인 match_zero만 종료 코드 0이다.
unsupported는 미지원 종류, outside_coverage는 미수록, unavailable은 로컬 자료 부재나 읽기 실패,
invalid_snapshot은 검증 실패, ambiguous는 복수 행이다. mismatch는 필드 또는 값 차이,
invalid_input은 파싱 실패나 중복 키, 크기 초과 등이다. 입력은 최대 64 KiB이며 결과 상태만 출력한다.
