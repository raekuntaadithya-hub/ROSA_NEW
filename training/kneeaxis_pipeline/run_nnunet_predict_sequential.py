"""
Low-RAM sequential full-volume nnU-Net v2 inference (Fold 0 checkpoint_best.pth)
for the exact 24 validation cases and 103 held-out OAIZIB-CM test cases.
"""

import argparse
import gc
import json
import os
import time
from pathlib import Path
import torch

RAW = r"C:\data\kneeaxis_oaizib\nnUNet_raw"
PREP = r"C:\data\kneeaxis_oaizib\nnUNet_preprocessed"
RES = r"C:\data\kneeaxis_oaizib\nnUNet_results"

os.environ["nnUNet_raw"] = RAW
os.environ["nnUNet_preprocessed"] = PREP
os.environ["nnUNet_results"] = RES
os.environ["MPLCONFIGDIR"] = str(Path(RAW).parent / "mpl_cache")

from nnunetv2.inference.predict_from_raw_data import nnUNetPredictor


def predict_split(
    predictor: nnUNetPredictor,
    case_ids: list,
    img_dir: Path,
    out_dir: Path,
    tag: str,
    overwrite: bool = False,
    chunk_size: int = 16,
) -> float:
    out_dir.mkdir(parents=True, exist_ok=True)
    todo = [
        cid for cid in case_ids
        if overwrite or not (out_dir / f"{cid}.nii.gz").exists()
    ]
    print(f"[PREDICT:{tag}] Total={len(case_ids)} | Pending={len(todo)} -> {out_dir}", flush=True)
    if not todo:
        return 0.0

    t0 = time.time()
    for start in range(0, len(todo), chunk_size):
        chunk = todo[start : start + chunk_size]
        in_lists = [[str(img_dir / f"{cid}_0000.nii.gz")] for cid in chunk]
        out_trunc = [str(out_dir / cid) for cid in chunk]
        c_t0 = time.time()
        predictor.predict_from_files_sequential(
            list_of_lists_or_source_folder=in_lists,
            output_folder_or_list_of_truncated_output_files=out_trunc,
            save_probabilities=False,
            overwrite=overwrite,
        )
        gc.collect()
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
        done_n = start + len(chunk)
        elapsed = time.time() - t0
        c_dt = time.time() - c_t0
        eta_min = (elapsed / done_n) * (len(todo) - done_n) / 60.0
        print(
            f"[PREDICT:{tag}] {done_n}/{len(todo)} complete "
            f"(chunk {c_dt:.1f}s | avg {elapsed/done_n:.1f}s/vol | ETA {eta_min:.1f} min)",
            flush=True,
        )
    return (time.time() - t0) / 60.0


def main():
    parser = argparse.ArgumentParser(description="Sequential nnU-Net v2 inference without multiprocessing RAM bloat.")
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()

    base_out = Path(r"c:\Users\sanja\OneDrive\Desktop\ROSA_NEW\training\kneeaxis_pipeline\outputs")
    with open(base_out / "splits_380_24_103.json") as f:
        splits = json.load(f)

    model_dir = Path(RES) / "Dataset922_KneeOAIZIB" / "nnUNetTrainer_50epochs__nnUNetPlans__3d_fullres"
    ds_dir = Path(RAW) / "Dataset922_KneeOAIZIB"

    predictor = nnUNetPredictor(
        tile_step_size=0.5,
        use_gaussian=True,
        use_mirroring=True,
        perform_everything_on_device=True,
        device=torch.device("cuda" if torch.cuda.is_available() else "cpu"),
        verbose=False,
        verbose_preprocessing=False,
        allow_tqdm=False,
    )
    predictor.initialize_from_trained_model_folder(
        str(model_dir),
        use_folds=(0,),
        checkpoint_name="checkpoint_best.pth",
    )

    val_out = Path(RES) / "Dataset922_KneeOAIZIB" / "preds_val_best_50ep"
    test_out = Path(RES) / "Dataset922_KneeOAIZIB" / "preds_test_50ep"

    m_val = predict_split(predictor, splits["val"], ds_dir / "imagesTr", val_out, "VAL-24", overwrite=args.overwrite, chunk_size=8)
    m_test = predict_split(predictor, splits["test"], ds_dir / "imagesTs", test_out, "TEST-103", overwrite=args.overwrite, chunk_size=16)
    print(f"[PREDICT] Finished all Val-24 ({m_val:.2f} min) and Test-103 ({m_test:.2f} min).", flush=True)


if __name__ == "__main__":
    main()
