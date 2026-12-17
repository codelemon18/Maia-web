# maia-web — Maia-3 분석 웹 서비스

[Maia-3](https://github.com/CSSLab/maia3)(Chessformer, 인간 수 예측 모델)를 HTTP API 와 분석 화면으로 감싼 **내부망 전용** 서비스입니다.
[체스 육성 시뮬레이션 모듈](https://github.com/codelemon18/chess)이 인간 확률 모델로 Maia-3 를 쓰되, Maia-3 코드가 AGPL-3.0 이므로
이 저장소로 분리해 **내부망 HTTP 로만** 호출하는 구조입니다. AGPL 소스는 이 저장소만 공개합니다.

- 입력: FEN + 착수 측/상대 Elo(연속값) → 출력: **합법수별 확률 분포**(+ 기대 점수)
- 모델: Maia-3 5M / 23M / 79M 중 설정으로 선택. 가중치는 저장소에 없고 실행 시 다운로드하거나 경로로 지정
- 가중치 없이 돌아가는 **결정적 목(mock) 모드** 제공 — 단위 테스트와 CI 에서 사용
- 분석 화면: 보드 표시, 양측 Elo 입력, 확률 막대 + 보드 화살표

> **라이선스 요약**: 이 저장소의 코드는 **GNU AGPL-3.0** 입니다(`LICENSE`). Maia-3 **가중치의 라이선스는 불명확**합니다(아래 참조).
> 인터넷에 직접 노출하지 마십시오(아래 "내부망 운영").

## 빠른 시작

요구 사항: Python 3.10+.

### 1) 가중치 없이 (목 모드)

```bash
python -m venv .venv && . .venv/bin/activate
pip install -e .
export MAIA_AUTH_TOKEN="$(openssl rand -hex 32)"
MAIA_BACKEND=mock python -m maia_web
# 브라우저: http://127.0.0.1:8080/  (상단 "공유 토큰"에 위 토큰 입력)
```

목 모드는 같은 입력에 항상 같은 분포를 내며(SHA-256 기반, 플랫폼 무관) Elo 가 높을수록 분포가 날카로워집니다.
**실제 Maia-3 의 품질을 흉내 내지 않습니다.** `/v1/meta` 의 `backend` 가 `mock` 으로 표시됩니다.

### 2) 실제 Maia-3 추론

```bash
pip install torch --index-url https://download.pytorch.org/whl/cpu   # GPU 면 일반 torch
pip install -r requirements-model.txt
pip install -e .
export MAIA_AUTH_TOKEN=...
MAIA_BACKEND=maia3 MAIA_MODEL=5m python -m maia_web
```

처음 시작할 때 Hugging Face 에서 체크포인트(`UofTCSSLab/Maia3-5M` 등)를 내려받아 캐시합니다(5M 은 수십 MB 수준, 79M 은 수백 MB).
이미 받아 둔 파일을 쓰려면 `MAIA_CHECKPOINT_PATH=/path/to/maia3-5m.pt`, 외부 접속이 막힌 환경이면 `MAIA_OFFLINE=1`(캐시만 사용)을 지정합니다.
모델은 백그라운드로 로드되며 로드 전에는 `/healthz` 가 `503` 입니다.

`maia3` 패키지는 `requirements-model.txt` 에서 **특정 커밋으로 고정**한 공식 저장소(AGPL-3.0) 아카이브를 설치합니다.
토큰화·모델 구조·체크포인트 형식을 직접 재구현하지 않고 공식 코드를 그대로 씁니다.

## 설정(환경 변수)

| 변수 | 기본값 | 설명 |
|---|---|---|
| `MAIA_AUTH_TOKEN` | (필수) | 공유 토큰. `Authorization: Bearer <token>` |
| `MAIA_ALLOW_NO_AUTH` | `0` | `1` 이면 토큰 없이 실행(**로컬 개발 전용**). 둘 다 없으면 서버가 시작하지 않음 |
| `MAIA_BACKEND` | `maia3` | `maia3`(실제) \| `mock` |
| `MAIA_MODEL` | `5m` | `5m` \| `23m` \| `79m` |
| `MAIA_CHECKPOINT_PATH` | – | 로컬 `.pt` 경로. 지정하면 다운로드하지 않음(모델 크기 설정은 구조 선택에 계속 쓰임) |
| `MAIA_CACHE_DIR` | HF 기본 캐시 | 다운로드 캐시 위치(Docker 는 `/models`) |
| `MAIA_HF_REVISION` | – | HF 리비전(커밋) 고정 |
| `MAIA_OFFLINE` | `0` | `1` 이면 HF 접속 없이 캐시만 사용 |
| `MAIA_DEVICE` | `auto` | `auto` \| `cpu` \| `cuda` |
| `MAIA_ELO_POLICY` | `clamp` | 범위 밖 Elo: `clamp`(자름) \| `reject`(422) |
| `MAIA_ELO_MIN` / `MAIA_ELO_MAX` | `600` / `2600` | 지원 Elo 구간 |
| `MAIA_LOAD_ON_STARTUP` | `1` | `0` 이면 첫 요청 때 로드 |
| `MAIA_SOURCE_URL` | `https://github.com/codelemon18/maia-web` | AGPL §13 소스 안내 위치(`/source`, `/v1/meta`) |
| `MAIA_HOST` / `MAIA_PORT` | `127.0.0.1` / `8080` | 바인딩. 컨테이너 이미지는 `0.0.0.0` |

`.env.example` 참고. `.env` 는 커밋하지 않습니다.

## API 계약

[체스 저장소](https://github.com/codelemon18/chess)의 `docs/maia3-service-api.md`(PR #5 브랜치 `cursor/selectmove-knobs-7321`)와 일치시켰습니다.
전송은 JSON/UTF-8, 오류 본문은 `{"error": "<메시지>"}` 입니다.

### `GET /healthz` (인증 없음)
`200 {"status":"ok"}`. 모델 로드 전/실패 시 `503`.

### `GET /v1/meta`
```json
{"model":"maia3-5m","version":"<체크포인트 커밋>","eloMin":600,"eloMax":2600,
 "license":{"code":"AGPL-3.0","weights":"unknown","note":"...","source":"https://github.com/codelemon18/maia-web"},
 "backend":"maia3","eloPolicy":"clamp"}
```

### `POST /v1/policy`
요청 `{fen, eloSelf, eloOppo, topK?, temperature?}`, 응답 `{moves:[{uci, prob}], value?, model, latencyMs}`.

```bash
curl -s -H "Authorization: Bearer $MAIA_AUTH_TOKEN" -H 'Content-Type: application/json' \
  -d '{"fen":"rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1","eloSelf":1500,"eloOppo":1500,"topK":3}' \
  http://127.0.0.1:8080/v1/policy
```

- 합법수만 반환하고(백엔드 출력은 서비스가 한 번 더 걸러 냄) 합이 1 이 되도록 정규화합니다. `moves` 는 확률 내림차순.
- `topK` 는 정규화 후 상위 k 만 자르므로 합이 ≤ 1 입니다(재정규화 없음).
- `temperature`: 소프트맥스 온도(기본 1, 범위 0~10). `0` 은 argmax(동률이면 균등 분할).
- `value`: 착수 측 기대 점수 −1..1 = P(승) − P(패) (Maia-3 value head 의 [패, 무, 승] 소프트맥스).

| 상태 | 의미 |
|---|---|
| 400 | 요청 형식 오류, 잘못된/불가능한 FEN, 합법수 없음(체크메이트·스테일메이트) |
| 401 | 토큰 없음/불일치 |
| 422 | `MAIA_ELO_POLICY=reject` 일 때 Elo 가 구간 밖 |
| 503 | 모델 로드 중/실패 |
| 5xx | 추론 오류 |

**계약에 더한 선택 필드**(기존 클라이언트는 무시해도 됨): 요청 `includeSan`(true 면 `moves[].san` 포함),
응답 `eloSelfUsed` / `eloOppoUsed` / `clamped`(실제 사용한 Elo), `/v1/meta` 의 `backend`·`eloPolicy`.

### Elo 처리
`eloSelf`/`eloOppo` 는 `[eloMin, eloMax]`(기본 600~2600)로 **클램프**한 뒤 모델에 넣습니다(기본 `clamp`).
계약 문서의 422 동작이 필요하면 `MAIA_ELO_POLICY=reject` 로 바꿉니다. 체스 저장소의 클라이언트는 보내기 전에 직접 클램프하므로 두 모드 모두 호환됩니다.
참고: Maia-3 모델 자체는 0~5000 입력을 받지만 학습 샘플링 구간이 600~2600 이라 그 밖은 외삽 영역입니다
(조사: `maia-rating-support.md`).

### 입력 이력 한계
API 입력은 FEN 한 장이므로 모델이 보는 최근 8수 이력은 현재 국면을 반복해 채웁니다(공식 UCI 엔진의 기본 모드와 동일).
`--use-uci-history` 로 실제 이력을 넣는 방식보다 정확도가 다소 낮을 수 있습니다.

## 분석 화면

`GET /` (같은 서버가 정적 파일로 제공, 외부 CDN 없음). 공유 토큰을 입력하면 브라우저 `sessionStorage` 에만 저장됩니다.
FEN 입력 → 보드 표시, 양측 Elo(숫자+슬라이더), 상위 k·온도 → 합법수별 확률 막대, 상위 5수 화살표, 행에 마우스를 올리면 해당 수를 보드에 강조.

## 내부망 운영 (중요)

이 서비스는 **내부망 전용**입니다. 공유 토큰 하나뿐인 단순한 인증이며 TLS·속도 제한·사용자 구분이 없습니다.

- 인터넷에 직접 노출하지 마십시오(공인 IP/포트포워딩/공개 로드밸런서 금지). 보안 그룹·방화벽으로 호출하는 서비스(체스 서버)만 허용하세요.
- 토큰은 평문 HTTP 헤더로 오갑니다. 같은 호스트/격리된 사설 네트워크에서만 쓰거나, 내부 게이트웨이에서 TLS 를 종단하세요.
- 토큰은 길고 무작위로(`openssl rand -hex 32`), 환경 변수나 시크릿 매니저로 주입하고 저장소에 넣지 마세요. 교체하려면 재시작합니다.
- 로컬 실행 기본 바인딩은 `127.0.0.1` 입니다. 컨테이너는 `0.0.0.0` 으로 듣지만 `docker run -p 127.0.0.1:8080:8080 ...`
  또는 내부 전용 Docker 네트워크처럼 **게시 범위를 직접 제한**해야 합니다(`-p 8080:8080` 은 모든 인터페이스에 공개됨).
- CORS 는 켜지 않았습니다(같은 출처 화면만 동작). `/docs`·OpenAPI 도 끕니다.
- `/healthz` 와 `/`(화면), `/source` 는 토큰 없이 열려 있습니다. 분석·메타 API(`/v1/*`)만 인증합니다.
- 입력 FEN 은 길이 제한과 python-chess 검증을 거치며, 체크포인트는 `torch.load(weights_only=True)` 로만 읽습니다(피클 코드 실행 차단).

### Docker

```bash
docker build -t maia-web .                                   # CPU torch 포함
docker run -d --name maia-web --env-file .env -p 127.0.0.1:8080:8080 -v maia-models:/models maia-web
# 가볍게(목 전용): docker build -t maia-web:mock --build-arg INSTALL_MODEL=0 --build-arg DEFAULT_BACKEND=mock .
```

가중치는 이미지에 포함되지 않고 `/models` 볼륨에 캐시됩니다(미리 받아 두고 `MAIA_OFFLINE=1` 로 돌릴 수도 있음).
`docker-compose.yml` 은 읽기 전용 루트, 권한 제거, 루프백 게시를 적용한 예시입니다. 컨테이너는 비루트(uid 10001)로 실행되고 `HEALTHCHECK` 가 `/healthz` 를 봅니다.
모델은 프로세스당 하나를 메모리에 올리므로 워커는 1개로 운영합니다(처리량이 필요하면 컨테이너를 늘리세요).

## 테스트와 CI

```bash
pip install -r requirements-dev.txt && pip install -e . --no-deps
pytest -q                                   # 목 모드, 가중치 불필요 (CI 에서 실행)
MAIA_RUN_REAL_MODEL=1 MAIA_MODEL=5m pytest -q -m real_model   # 선택: 실제 가중치 스모크
ruff check .
```

`.github/workflows/ci.yml` 은 Python 3.10/3.12 에서 린트+테스트를 돌리고, 목 전용 이미지를 빌드해 `/healthz`·`/v1/meta`·`/v1/policy` 를 확인합니다.

## 구조

```
src/maia_web/
  app.py            FastAPI 앱(인증 미들웨어, 엔드포인트, 오류 형식)
  policy.py         비합법수 제거 · 온도 소프트맥스 · 정규화 · topK
  elo.py            Elo 구간 클램프
  config.py         환경 변수 설정
  backends/mock.py  결정적 목 백엔드
  backends/maia3.py 공식 maia3 패키지로 추론(FEN → 토큰 → 로짓 → 착수 측 기준 합법수)
  static/           분석 화면(HTML/JS/CSS, 의존성 없음)
tests/              정책/Elo/목/API/설정 테스트 (+ 선택적 실모델 스모크)
```

## 라이선스와 소스 공개

### 이 저장소: AGPL-3.0
전체 조항은 [`LICENSE`](LICENSE)(GNU Affero General Public License v3). 이 서비스는 AGPL-3.0 인 Maia-3 추론 코드(`maia3`)를 불러 쓰므로
이 저장소 전체를 AGPL-3.0 으로 공개하는 방식으로 의무를 맞춥니다. 체스 육성 시뮬레이션 저장소는 이 서비스와 **네트워크(HTTP)로만** 통신하며 코드를 포함·링크하지 않습니다.

### 소스 공개 방법 (AGPL-3.0 §13)
AGPL 은 서비스를 네트워크로 이용하는 사용자에게 **실행 중인 버전의 대응 소스**를 받을 기회를 주라고 요구합니다. 이 서비스는 다음을 제공합니다.

- 화면 하단 "소스 코드" 링크와 `GET /source`(302)가 `MAIA_SOURCE_URL` 로 이동하고, `/v1/meta` 의 `license.source` 에도 같은 값이 있습니다.
- **수정했다면** `MAIA_SOURCE_URL` 을 수정본이 올라간 저장소(포크)와 해당 커밋/태그로 바꾸세요.
- Docker 이미지를 배포(전달)하면 이미지 안 `/usr/share/doc/maia-web/LICENSE` 와 라벨(`org.opencontainers.image.source`)로 소스 위치를 알립니다. 이미지에 들어간 `maia3` 는 고정 커밋(`requirements-model.txt`)의 AGPL 소스입니다.
- 이 저장소는 현재 **비공개**입니다. 서비스 사용자가 이 저장소에 접근할 수 있어야 §13 을 충족하므로, 사용자가 조직 밖에 있다면 저장소를 공개하거나 사용자에게 열람 권한을 주세요. 조직 내부 사용자만 쓰는 경우의 해석은 법무 확인을 권장합니다(이 문서는 법률 자문이 아닙니다).

### Maia-3 가중치: 라이선스 불확실
- `UofTCSSLab/Maia3-{5M,23M,79M}` 의 Hugging Face 모델 카드는 "CC BY 4.0 (paper); see repo for code/weights license" 로만 적혀 있어 **가중치 자체에 적용되는 라이선스가 명확하지 않습니다**(Maia3 저장소의 AGPL-3.0 이 가중치까지 포함하는지도 불명).
- 따라서 가중치는 이 저장소에 **포함·재배포하지 않고**, 사용자가 각자 환경에서 Hugging Face 에서 내려받도록 합니다. Docker 이미지에도 넣지 않습니다.
- 상업적 이용이나 서비스 외부 제공 전에는 UofTCSSLab 에 가중치 라이선스를 확인하세요. `/v1/meta` 의 `license.weights` 는 `unknown` 으로 표기됩니다.
- 논문 인용: Monroe et al., *Chessformer: A Unified Architecture for Chess Modeling*, ICLR 2026 (arXiv:2605.19091).

### 목 모드와 라이선스
목 백엔드는 가중치도 Maia-3 코드도 사용하지 않지만(순수 `python-chess` + 해시), 같은 저장소의 일부이므로 AGPL-3.0 아래 배포됩니다.
