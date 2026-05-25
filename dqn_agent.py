from __future__ import annotations

import json
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from random import sample
from typing import Any

_TORCH_MODULE: Any | None = None
_NN_MODULE: Any | None = None
_TORCH_IMPORT_ERROR: Exception | None = None


class PolicyLoadError(RuntimeError):
    pass


@dataclass
class LoadedPolicy:
    model: Any
    metadata: dict[str, Any]


class ReplayBuffer:
    def __init__(self, capacity: int) -> None:
        self.capacity = capacity
        self._items: deque[tuple[list[float], int, float, list[float], bool]] = deque(maxlen=capacity)

    def __len__(self) -> int:
        return len(self._items)

    def append(
        self,
        state: list[float],
        action: int,
        reward: float,
        next_state: list[float],
        done: bool,
    ) -> None:
        self._items.append((state, action, reward, next_state, done))

    def sample(self, batch_size: int) -> list[tuple[list[float], int, float, list[float], bool]]:
        return sample(list(self._items), batch_size)


def require_torch() -> Any:
    global _TORCH_MODULE, _NN_MODULE, _TORCH_IMPORT_ERROR
    if _TORCH_MODULE is None and _NN_MODULE is None and _TORCH_IMPORT_ERROR is None:
        try:
            import torch as torch_module
            from torch import nn as nn_module
        except (ImportError, OSError) as exc:  # pragma: no cover - depends on local environment
            _TORCH_IMPORT_ERROR = exc
        else:
            _TORCH_MODULE = torch_module
            _NN_MODULE = nn_module
    if _TORCH_MODULE is None or _NN_MODULE is None:
        raise RuntimeError("PyTorch is required for DQN training and runtime model loading.")
    return _TORCH_MODULE


def DQNPolicyNetwork(
    input_dim: int,
    output_dim: int,
    hidden_dims: tuple[int, int] = (128, 64),
) -> Any:
    require_torch()
    assert _NN_MODULE is not None

    class _DQNPolicyNetwork(_NN_MODULE.Module):
        def __init__(self) -> None:
            super().__init__()
            self.layers = _NN_MODULE.Sequential(
                _NN_MODULE.Linear(input_dim, hidden_dims[0]),
                _NN_MODULE.ReLU(),
                _NN_MODULE.Linear(hidden_dims[0], hidden_dims[1]),
                _NN_MODULE.ReLU(),
                _NN_MODULE.Linear(hidden_dims[1], output_dim),
            )

        def forward(self, inputs: Any) -> Any:
            return self.layers(inputs)

    return _DQNPolicyNetwork()


def metadata_path_for_model(model_path: Path) -> Path:
    return model_path.with_suffix(".json")


def save_policy_artifacts(
    model: Any,
    model_path: Path,
    *,
    metadata: dict[str, Any],
) -> tuple[Path, Path]:
    torch_module = require_torch()
    model_path.parent.mkdir(parents=True, exist_ok=True)
    metadata_path = metadata_path_for_model(model_path)
    torch_module.save(model.state_dict(), model_path)
    payload = dict(metadata)
    payload.setdefault("saved_at_utc", datetime.now(timezone.utc).isoformat())
    metadata_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return model_path, metadata_path


def load_policy_bundle(
    model_path: Path,
    *,
    expected_actions: list[str],
    expected_feature_hash: str,
    device: str = "cpu",
) -> LoadedPolicy:
    model_path = Path(model_path)
    metadata_path = metadata_path_for_model(model_path)
    if not model_path.exists():
        raise PolicyLoadError(f"Model file not found: {model_path}")
    if not metadata_path.exists():
        raise PolicyLoadError(f"Model metadata file not found: {metadata_path}")

    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    action_names = list(metadata.get("action_names") or [])
    if action_names != list(expected_actions):
        raise PolicyLoadError("Model action list does not match runtime action list.")
    if metadata.get("feature_schema_hash") != expected_feature_hash:
        raise PolicyLoadError("Model feature schema hash does not match runtime feature builder.")

    input_dim = int(metadata.get("input_dim") or 0)
    output_dim = int(metadata.get("output_dim") or 0)
    if input_dim <= 0 or output_dim != len(expected_actions):
        raise PolicyLoadError("Model metadata contains invalid input/output dimensions.")

    torch_module = require_torch()
    model = DQNPolicyNetwork(input_dim, output_dim)
    state_dict = torch_module.load(model_path, map_location=device)
    model.load_state_dict(state_dict)
    model.eval()
    return LoadedPolicy(model=model, metadata=metadata)


def select_greedy_action(loaded_policy: LoadedPolicy, state_vector: list[float], *, device: str = "cpu") -> int:
    torch_module = require_torch()
    with torch_module.no_grad():
        state_tensor = torch_module.tensor(state_vector, dtype=torch_module.float32, device=device).unsqueeze(0)
        q_values = loaded_policy.model(state_tensor)
    return int(q_values.argmax(dim=1).item())
