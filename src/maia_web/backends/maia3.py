"""실제 Maia-3(Chessformer) 추론 백엔드.

`maia3` 패키지(https://github.com/CSSLab/maia3, AGPL-3.0)를 가져다 쓴다. 가중치는 이 저장소에 없으며,
Hugging Face(`UofTCSSLab/Maia3-{5M,23M,79M}`)에서 내려받거나 `MAIA_CHECKPOINT_PATH` 의 로컬 파일을 쓴다.

입력은 FEN 한 장뿐이므로 공식 UCI 엔진의 기본 모드(`--use-uci-history` 없음)와 같이 현재 국면을
이력 길이만큼 반복해 채운다.
"""

from __future__ import annotations

import re
import threading
from collections import deque
from pathlib import Path
from types import SimpleNamespace

import chess

from ..config import Settings
from .base import BackendInfo, RawPolicy

WEIGHTS_LICENSE_NOTE = (
    "Hugging Face 모델 카드: 'CC BY 4.0 (paper); see repo for code/weights license'. "
    "가중치 라이선스는 불명확하므로 상업적·외부 제공 전에 UofTCSSLab 에 확인하십시오."
)


class Maia3Backend:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._lock = threading.Lock()
        self._model = None
        self._cfg = None
        self._device = "cpu"
        self._vocab: dict[str, int] = {}
        self.info = BackendInfo(
            model=f"maia3-{settings.model_size}",
            version="unloaded",
            backend="maia3",
            weights_license="unknown",
            note=WEIGHTS_LICENSE_NOTE,
        )

    def load(self) -> None:
        try:
            import torch
            from maia3.model_registry import (
                apply_model_config,
                resolve_checkpoint_path,
                resolve_model_spec,
            )
            from maia3.models import MAIA3Model
            from maia3.utils import get_all_possible_moves
        except ImportError as exc:
            raise RuntimeError(
                "Maia-3 백엔드에는 torch 와 maia3 패키지가 필요합니다. "
                "`pip install -r requirements-model.txt` 를 실행하거나 MAIA_BACKEND=mock 을 사용하십시오."
            ) from exc

        settings = self._settings
        spec = resolve_model_spec(f"maia3-{settings.model_size}")
        cfg = SimpleNamespace()
        apply_model_config(cfg, spec)

        if settings.checkpoint_path:
            checkpoint = Path(settings.checkpoint_path).expanduser()
            if not checkpoint.is_file():
                raise FileNotFoundError(f"MAIA_CHECKPOINT_PATH 파일이 없습니다: {checkpoint}")
            checkpoint_path = str(checkpoint)
        else:
            checkpoint_path = resolve_checkpoint_path(
                spec,
                cache_dir=settings.cache_dir,
                revision=settings.hf_revision,
                local_files_only=settings.offline,
            )

        device = settings.device
        if device == "auto":
            device = "cuda" if torch.cuda.is_available() else "cpu"

        model = MAIA3Model(cfg).to(device)
        # weights_only=True: 피클 코드 실행을 막기 위해 텐서 state-dict 만 읽는다.
        checkpoint = torch.load(checkpoint_path, map_location=device, weights_only=True)
        state = checkpoint
        if isinstance(checkpoint, dict) and "model_state_dict" in checkpoint:
            state = checkpoint["model_state_dict"]
        renamed = {key.replace("smolgen", "gab"): value for key, value in state.items()}
        missing, unexpected = model.load_state_dict(renamed, strict=False)
        if missing or unexpected:
            raise RuntimeError(
                f"체크포인트가 모델 구조와 맞지 않습니다 (missing={list(missing)[:5]}, unexpected={list(unexpected)[:5]})"
            )
        model.eval()

        self._torch = torch
        self._model = model
        self._cfg = cfg
        self._device = device
        self._vocab = {uci: idx for idx, uci in enumerate(get_all_possible_moves())}
        self.info = BackendInfo(
            model=spec.name,
            version=_checkpoint_version(checkpoint_path, settings.hf_revision),
            backend="maia3",
            weights_license="unknown",
            note=WEIGHTS_LICENSE_NOTE,
        )

    def predict(self, board: chess.Board, elo_self: float, elo_oppo: float) -> RawPolicy:
        if self._model is None:
            raise RuntimeError("모델이 로드되지 않았습니다")
        from maia3.dataset import get_historical_tokens, tokenize_board
        from maia3.utils import mirror_move

        torch = self._torch
        history = deque([tokenize_board(board)], maxlen=self._cfg.history)
        tokens = get_historical_tokens(history, self._cfg, base=0.0, inc=0.0, clk_left_before=0.0, clk_ponder=0.0)
        tokens = tokens.unsqueeze(0).to(self._device)
        self_elos = torch.tensor([float(elo_self)], dtype=torch.float32, device=self._device)
        oppo_elos = torch.tensor([float(elo_oppo)], dtype=torch.float32, device=self._device)

        with self._lock, torch.no_grad():
            logits_move, logits_value, _ = self._model(tokens, self_elos, oppo_elos)
        move_logits = logits_move[0].float().cpu().tolist()
        # 라벨 순서는 [패, 무, 승] (착수 측 기준)
        loss, _draw, win = torch.softmax(logits_value[0].float(), dim=-1).cpu().tolist()

        flip = board.turn == chess.BLACK
        logits: dict[str, float] = {}
        for move in board.legal_moves:
            uci = move.uci()
            index = self._vocab.get(mirror_move(uci) if flip else uci)
            if index is not None:
                logits[uci] = move_logits[index]
        return RawPolicy(logits=logits, value=win - loss)


_SNAPSHOT_RE = re.compile(r"snapshots[/\\]([0-9a-f]{7,40})[/\\]")


def _checkpoint_version(path: str, revision: str | None) -> str:
    match = _SNAPSHOT_RE.search(path)
    if match:
        return match.group(1)
    if revision:
        return revision
    return "local"

