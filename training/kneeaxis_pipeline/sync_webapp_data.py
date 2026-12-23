"""
Synchronize verified 3D nnU-Net v2 metrics, Trimesh QA reports, and PNG figures
into ROSA_NEW frontend assets (frontend/src/data & frontend/public/models/nnunet-3d).
"""
import json
import shutil
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(REPO_ROOT))

from backend.app.services.model_registry import ModelRegistryService


def main():
    figs_src = REPO_ROOT / "training" / "kneeaxis_pipeline" / "outputs" / "figures"
    figs_dst = REPO_ROOT / "frontend" / "public" / "models" / "nnunet-3d"
    figs_dst.mkdir(parents=True, exist_ok=True)
    for png in figs_src.glob("*.png"):
        shutil.copy2(png, figs_dst / png.name)

    payload = {
        "model": ModelRegistryService.get_nnunet_3d_metadata(),
        "cohort": ModelRegistryService.get_verified_cohort_cases(),
    }
    out_json = REPO_ROOT / "frontend" / "src" / "data" / "verifiedNnUNetData.json"
    out_json.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"Synced verified data -> {out_json} ({len(payload['cohort']['cases'])} showcase cases)")


if __name__ == "__main__":
    main()
