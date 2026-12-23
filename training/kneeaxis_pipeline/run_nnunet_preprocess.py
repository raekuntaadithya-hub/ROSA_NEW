"""
Step 1 & 2 for nnU-Net v2 (Dataset922_KneeOAIZIB):
- Runs nnUNetv2_plan_and_preprocess -d 922 -c 3d_fullres --verify_dataset_integrity -np 4
- Writes exact deterministic Fold 0 split (380 train / 24 val) into splits_final.json
- Prints the generated 3d_fullres plans summary (patch size, batch size, spacing).
"""

import json
import os
import subprocess
import sys
from pathlib import Path

RAW = r"C:\data\kneeaxis_oaizib\nnUNet_raw"
PREP = r"C:\data\kneeaxis_oaizib\nnUNet_preprocessed"
RES = r"C:\data\kneeaxis_oaizib\nnUNet_results"

os.environ["nnUNet_raw"] = RAW
os.environ["nnUNet_preprocessed"] = PREP
os.environ["nnUNet_results"] = RES
os.environ["MPLCONFIGDIR"] = str(Path(RAW).parent / "mpl_cache")
Path(os.environ["MPLCONFIGDIR"]).mkdir(parents=True, exist_ok=True)
Path(PREP).mkdir(parents=True, exist_ok=True)
Path(RES).mkdir(parents=True, exist_ok=True)


def main():
    cmd = [
        sys.executable, "-m", "nnunetv2.experiment_planning.plan_and_preprocess_api",
    ]
    # Use the official CLI executable script via python -c or nnUNetv2_plan_and_preprocess
    cli = Path(sys.executable).parent / "Scripts" / "nnUNetv2_plan_and_preprocess.exe"
    if not cli.exists():
        cli = "nnUNetv2_plan_and_preprocess"
    proc_cmd = [str(cli), "-d", "922", "-c", "3d_fullres", "--verify_dataset_integrity", "-np", "4"]
    print("[NNUNET] Running:", " ".join(proc_cmd), flush=True)
    subprocess.run(proc_cmd, check=True)

    # Enforce exact 380 / 24 split in splits_final.json for Fold 0
    splits_src = Path(r"c:\Users\sanja\OneDrive\Desktop\ROSA_NEW\training\kneeaxis_pipeline\outputs\splits_380_24_103.json")
    with open(splits_src) as f:
        sp = json.load(f)

    prep_ds = Path(PREP) / "Dataset922_KneeOAIZIB"
    splits_final = [{"train": sp["train"], "val": sp["val"]}]
    with open(prep_ds / "splits_final.json", "w") as f:
        json.dump(splits_final, f, indent=2)
    print(f"[NNUNET] Wrote exact 380/24 Fold-0 split to {prep_ds / 'splits_final.json'}", flush=True)

    plans_path = prep_ds / "nnUNetPlans.json"
    if plans_path.exists():
        with open(plans_path) as f:
            plans = json.load(f)
        cfg = plans.get("configurations", {}).get("3d_fullres", {})
        print("[NNUNET] 3d_fullres config:", json.dumps({
            "spacing": cfg.get("spacing"),
            "patch_size": cfg.get("patch_size"),
            "batch_size": cfg.get("batch_size"),
            "median_image_size_in_voxels": cfg.get("median_image_size_in_voxels"),
        }, indent=2), flush=True)


if __name__ == "__main__":
    main()
