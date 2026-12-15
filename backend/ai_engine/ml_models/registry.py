from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any

import joblib


class ModelArtifactStore:
    """Manages versioned ML model persistence and real evaluation metadata on disk."""

    def __init__(self, base_dir: str | Path | None = None):
        if base_dir is None:
            # project_root/models
            self.base_dir = Path(__file__).resolve().parents[3] / "models"
        else:
            self.base_dir = Path(base_dir)
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def _next_version(self, model_name: str) -> int:
        model_root = self.base_dir / model_name
        if not model_root.exists():
            return 1
        versions = []
        for d in model_root.iterdir():
            if d.is_dir() and d.name.startswith("v") and d.name[1:].isdigit():
                versions.append(int(d.name[1:]))
        return (max(versions) + 1) if versions else 1

    def get_latest_version_dir(self, model_name: str) -> Path | None:
        model_root = self.base_dir / model_name
        if not model_root.exists():
            return None
        versions = [
            (int(d.name[1:]), d)
            for d in model_root.iterdir()
            if d.is_dir() and d.name.startswith("v") and d.name[1:].isdigit()
        ]
        if not versions:
            return None
        versions.sort(key=lambda x: x[0], reverse=True)
        return versions[0][1]

    def save_joblib_model(
        self,
        *,
        model_name: str,
        artifact: Any,
        algorithm: str,
        metrics: dict[str, float],
        feature_names: list[str],
        feature_importances: dict[str, float] | None = None,
        train_samples: int = 0,
        test_samples: int = 0,
    ) -> dict[str, Any]:
        version = self._next_version(model_name)
        ver_dir = self.base_dir / model_name / f"v{version}"
        ver_dir.mkdir(parents=True, exist_ok=True)

        artifact_path = ver_dir / "model.joblib"
        joblib.dump(artifact, artifact_path)

        metadata = {
            "model_name": model_name,
            "algorithm": algorithm,
            "version": version,
            "artifact_path": str(artifact_path),
            "metrics": metrics,
            "feature_names": feature_names,
            "feature_importances": feature_importances or {},
            "train_samples": train_samples,
            "test_samples": test_samples,
            "trained_at": datetime.now(timezone.utc).isoformat(),
        }
        (ver_dir / "metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
        return metadata

    def load_latest_joblib(self, model_name: str) -> tuple[Any, dict[str, Any]]:
        ver_dir = self.get_latest_version_dir(model_name)
        if ver_dir is None:
            raise FileNotFoundError(f"No trained artifact found for '{model_name}'.")
        artifact = joblib.load(ver_dir / "model.joblib")
        metadata = json.loads((ver_dir / "metadata.json").read_text(encoding="utf-8"))
        return artifact, metadata
