"""실제 Maia-2 추론 백엔드.

공식 `maia2` 패키지(https://github.com/CSSLab/maia2, MIT)를 가져다 쓴다. 가중치는 이 저장소에 없으며,
공식 Google Drive 배포본(`rapid_model.pt` / `blitz_model.pt`)을 내려받거나 `MAIA_CHECKPOINT_PATH` 의 로컬 파일을 쓴다.

입력은 FEN 한 장이다. 공식 추론과 같이 흑 차례면 보드를 미러한 뒤 합법수 로짓을 원래 좌표로 되돌린다.
Elo 는 모델이 `<1100`, `1100-1199`, …, `1900-1999`, `>=2000` 의 11개 범주로 매핑한다.
"""

from __future__ import annotations

import threading
from importlib.resources import as_file, files
from pathlib import Path

import chess

from ..config import Settings
from .base import BackendInfo, RawPolicy

WEIGHTS_LICENSE = "MIT"
WEIGHTS_LICENSE_NOTE = (
    "Maia-2 코드와 배포 가중치(rapid_model.pt, blitz_model.pt)는 MIT License 입니다. "
    "상업적 이용이 허용됩니다. 코드나 가중치를 재배포하면 저작권 고지와 라이선스 문구를 유지하십시오."
)

# maia2.model._MODEL_ASSETS 와 동일한 공식 배포본. 패키지 내부 상수에 기대지 않고 파일명·해시를 고정한다.
MODEL_ASSETS = {
    "rapid": {
        "url": "https://drive.google.com/uc?id=1gbC1-c7c0EQOPPAVpGWubezeEW8grVwc",
        "filename": "rapid_model.pt",
        "sha256": "65aae8465eed5e65df66a24ea7370715579f9e5435098d06fe18bdb1e267e997",
    },
    "blitz": {
        "url": "https://drive.google.com/uc?id=1X-Z4J3PX3MQFJoa8gRt3aL8CIH0PWoyt",
        "filename": "blitz_model.pt",
        "sha256": "5090d5d0d49dc29787c08d13febbed5b2da81a18c2ddcd8a90070cd3b43c44b2",
    },
}


def resolve_device(requested: str) -> str:
    import torch

    if requested == "auto":
        if torch.cuda.is_available():
            return "cuda"
        if getattr(torch.backends, "mps", None) is not None and torch.backends.mps.is_available():
            return "mps"
        return "cpu"
    if requested == "cuda" and not torch.cuda.is_available():
        raise RuntimeError("MAIA_DEVICE=cuda 인데 CUDA 를 사용할 수 없습니다")
    return requested


def checkpoint_save_root(settings: Settings) -> Path:
    if settings.cache_dir:
        return Path(settings.cache_dir).expanduser()
    return Path("./maia2_models")


class Maia2Backend:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._lock = threading.Lock()
        self._model = None
        self._prepared = None
        self.info = BackendInfo(
            model=f"maia2-{settings.model_size}",
            version="unloaded",
            backend="maia2",
            weights_license=WEIGHTS_LICENSE,
            note=WEIGHTS_LICENSE_NOTE,
        )

    def load(self) -> None:
        try:
            import torch
            from maia2.inference import prepare
            from maia2.main import MAIA2Model
            from maia2.train import load_model_state_dict
            from maia2.utils import (
                create_elo_dict,
                download_google_drive_file,
                get_all_possible_moves,
                parse_args,
                sha256_file,
            )
        except ImportError as exc:
            raise RuntimeError(
                "Maia-2 백엔드에는 torch 와 maia2 패키지가 필요합니다. "
                "`pip install -r requirements-model.txt` 를 실행하거나 MAIA_BACKEND=mock 을 사용하십시오."
            ) from exc

        settings = self._settings
        asset = MODEL_ASSETS[settings.model_size]
        if settings.checkpoint_path:
            checkpoint = Path(settings.checkpoint_path).expanduser()
            if not checkpoint.is_file():
                raise FileNotFoundError(f"MAIA_CHECKPOINT_PATH 파일이 없습니다: {checkpoint}")
            checkpoint_path = checkpoint
            version = "local"
        else:
            save_root = checkpoint_save_root(settings)
            save_root.mkdir(parents=True, exist_ok=True)
            checkpoint_path = save_root / asset["filename"]
            if settings.offline:
                if not checkpoint_path.is_file():
                    raise FileNotFoundError(
                        f"MAIA_OFFLINE=1 인데 캐시된 가중치가 없습니다: {checkpoint_path}"
                    )
                actual = sha256_file(checkpoint_path)
                if actual.lower() != asset["sha256"]:
                    raise RuntimeError(
                        f"캐시된 가중치 SHA-256 이 공식 배포본과 다릅니다: {checkpoint_path}"
                    )
            else:
                download_google_drive_file(
                    asset["url"],
                    str(checkpoint_path),
                    sha256=asset["sha256"],
                    quiet=True,
                )
            version = asset["sha256"][:12]

        device = resolve_device(settings.device)
        config_resource = files("maia2.configs").joinpath("maia2-training.yaml")
        with as_file(config_resource) as cfg_path:
            cfg = parse_args(cfg_path)

        model = MAIA2Model(len(get_all_possible_moves()), create_elo_dict(), cfg)
        # weights_only=True: 피클 코드 실행을 막기 위해 텐서 state-dict 만 읽는다.
        checkpoint = torch.load(checkpoint_path, map_location="cpu", weights_only=True)
        if not isinstance(checkpoint, dict) or "model_state_dict" not in checkpoint:
            raise RuntimeError("Maia-2 체크포인트에 model_state_dict 가 없습니다")
        load_model_state_dict(model, checkpoint["model_state_dict"])
        model = model.to(device)
        model.eval()

        self._torch = torch
        self._model = model
        self._device = device
        self._prepared = prepare()
        self.info = BackendInfo(
            model=f"maia2-{settings.model_size}",
            version=version,
            backend="maia2",
            weights_license=WEIGHTS_LICENSE,
            note=WEIGHTS_LICENSE_NOTE,
        )

    def predict(self, board: chess.Board, elo_self: float, elo_oppo: float) -> RawPolicy:
        if self._model is None or self._prepared is None:
            raise RuntimeError("모델이 로드되지 않았습니다")
        from maia2.inference import preprocessing
        from maia2.utils import mirror_move

        torch = self._torch
        # 기본 fen() 은 당장 잡을 수 없는 앙파상 칸을 빼 버린다. 요청 FEN 의 앙파상 칸을 유지해야
        # 공식 inference_each 와 같은 입력이 된다.
        fen = board.fen(en_passant="fen")
        all_moves_dict, elo_dict, all_moves_dict_reversed = self._prepared
        board_input, elo_self_cat, elo_oppo_cat, legal_moves = preprocessing(
            fen, elo_self, elo_oppo, elo_dict, all_moves_dict
        )

        board_input = board_input.unsqueeze(0).to(self._device)
        elo_self_t = torch.tensor([elo_self_cat], device=self._device)
        elo_oppo_t = torch.tensor([elo_oppo_cat], device=self._device)
        legal_moves = legal_moves.unsqueeze(0).to(self._device)

        with self._lock, torch.no_grad():
            logits_maia, _, logits_value = self._model(board_input, elo_self_t, elo_oppo_t)

        move_logits = logits_maia[0].float().cpu()
        # 공식 추론과 같이 값 헤드를 [0, 1] 기대 점수로 옮긴다. 미러된 보드는 항상 백 차례이므로
        # 이 값은 착수 측 기대 점수다. API 계약은 착수 측 기준 승−패(−1..1) 이다.
        stm_expected = float((logits_value[0] / 2 + 0.5).clamp(0, 1).cpu())
        value = 2.0 * stm_expected - 1.0

        black_to_move = board.turn == chess.BLACK
        logits: dict[str, float] = {}
        for move_idx in legal_moves[0].nonzero(as_tuple=True)[0].cpu().tolist():
            uci = all_moves_dict_reversed[move_idx]
            if black_to_move:
                uci = mirror_move(uci)
            logits[uci] = float(move_logits[move_idx])
        return RawPolicy(logits=logits, value=value)
