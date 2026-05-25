from __future__ import annotations

from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import train_dqn


class FakeModel:
    def __init__(self, name: str) -> None:
        self.name = name
        self.loaded_state_dict = None
        self.eval_called = False

    def state_dict(self) -> dict[str, str]:
        return {"name": self.name}

    def load_state_dict(self, state_dict) -> None:
        self.loaded_state_dict = state_dict

    def eval(self) -> None:
        self.eval_called = True


def test_initialize_policy_networks_starts_fresh_when_no_existing_model(tmp_path, monkeypatch) -> None:
    created_models: list[FakeModel] = []

    def fake_network(input_dim: int, output_dim: int):
        model = FakeModel(f"{input_dim}-{output_dim}-{len(created_models)}")
        created_models.append(model)
        return model

    monkeypatch.setattr(train_dqn, "DQNPolicyNetwork", fake_network)

    policy_net, target_net, resumed, previous_metadata = train_dqn.initialize_policy_networks(
        input_dim=4,
        output_dim=3,
        model_path=tmp_path / "policy.pt",
    )

    assert resumed is False
    assert previous_metadata == {}
    assert policy_net is created_models[0]
    assert target_net is created_models[1]
    assert target_net.loaded_state_dict == policy_net.state_dict()
    assert target_net.eval_called is True


def test_initialize_policy_networks_resumes_existing_model(tmp_path, monkeypatch) -> None:
    model_path = tmp_path / "policy.pt"
    model_path.write_bytes(b"stub")
    model_path.with_suffix(".json").write_text("{}", encoding="utf-8")

    created_models: list[FakeModel] = []

    def fake_network(input_dim: int, output_dim: int):
        model = FakeModel(f"target-{len(created_models)}")
        created_models.append(model)
        return model

    loaded_model = FakeModel("loaded")

    class LoadedBundle:
        def __init__(self) -> None:
            self.model = loaded_model
            self.metadata = {"training_runs": 2}

    monkeypatch.setattr(train_dqn, "DQNPolicyNetwork", fake_network)
    monkeypatch.setattr(train_dqn, "load_policy_bundle", lambda *args, **kwargs: LoadedBundle())

    policy_net, target_net, resumed, previous_metadata = train_dqn.initialize_policy_networks(
        input_dim=4,
        output_dim=3,
        model_path=model_path,
    )

    assert resumed is True
    assert previous_metadata == {"training_runs": 2}
    assert policy_net is loaded_model
    assert target_net is created_models[0]
    assert target_net.loaded_state_dict == loaded_model.state_dict()
    assert target_net.eval_called is True
