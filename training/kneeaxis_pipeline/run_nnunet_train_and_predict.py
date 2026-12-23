"""
Train 3D full-resolution nnU-Net v2 (50 epochs, Fold 0 = exact 380/24 split)
and run full-volume prediction on the 103 held-out OAIZIB-CM test volumes.
"""

import os
import subprocess
import sys
import time
from pathlib import Path

RAW = r"C:\data\kneeaxis_oaizib\nnUNet_raw"
PREP = r"C:\data\kneeaxis_oaizib\nnUNet_preprocessed"
RES = r"C:\data\kneeaxis_oaizib\nnUNet_results"

os.environ["nnUNet_raw"] = RAW
os.environ["nnUNet_preprocessed"] = PREP
os.environ["nnUNet_results"] = RES
os.environ["MPLCONFIGDIR"] = str(Path(RAW).parent / "mpl_cache")
os.environ["nnUNet_n_proc_DA"] = "2"  # Fit comfortably in 16 GB host RAM on Windows

SCRIPTS_DIR = Path(sys.executable).parent / "Scripts"


def find_exe(name: str) -> str:
    p = SCRIPTS_DIR / f"{name}.exe"
    return str(p) if p.exists() else name


def main():
    t0 = time.time()
    train_cmd = [
        find_exe("nnUNetv2_train"),
        "922",
        "3d_fullres",
        "0",
        "-tr",
        "nnUNetTrainer_50epochs",
        "--npz",
    ]
    print("[NNUNET TRAIN] Running:", " ".join(train_cmd), flush=True)
    subprocess.run(train_cmd, check=True)
    t_train_min = (time.time() - t0) / 60.0
    print(f"[NNUNET TRAIN] Completed 50 epochs + Fold-0 validation in {t_train_min:.2f} min", flush=True)

    # Predict on 103 held-out official test cases
    images_ts = Path(RAW) / "Dataset922_KneeOAIZIB" / "imagesTs"
    preds_ts = Path(RES) / "Dataset922_KneeOAIZIB" / "preds_test_50ep"
    preds_ts.mkdir(parents=True, exist_ok=True)

    t1 = time.time()
    pred_cmd = [
        find_exe("nnUNetv2_predict"),
        "-i", str(images_ts),
        "-o", str(preds_ts),
        "-d", "922",
        "-c", "3d_fullres",
        "-f", "0",
        "-tr", "nnUNetTrainer_50epochs",
        "-chk", "checkpoint_best.pth",
        "-npp", "1",
        "-nps", "1",
    ]
    print("[NNUNET PREDICT] Running:", " ".join(pred_cmd), flush=True)
    subprocess.run(pred_cmd, check=True)
    t_pred_min = (time.time() - t1) / 60.0
    print(f"[NNUNET PREDICT] Completed 103 test predictions in {t_pred_min:.2f} min", flush=True)


if __name__ == "__main__":
    main()
