"""
Prepare OAIZIB-CM dataset for nnU-Net v2 (Dataset922_KneeOAIZIB) and 2D Attention U-Net baseline.
- Inspects every NIfTI image & mask pair for integrity, shapes, spacings, and label values.
- Verifies strict SubjectID non-overlap across Train (380), Val (24), and Official Test (103).
- Saves splits_380_24_103.json and dataset_integrity_report.json.
"""

import json
import shutil
import zipfile
import io
from pathlib import Path
import numpy as np
import nibabel as nib
import openpyxl

RAW_DATA_ROOT = Path(r"C:\data\kneeaxis_oaizib")
NNUNET_RAW = RAW_DATA_ROOT / "nnUNet_raw"
DATASET_DIR = NNUNET_RAW / "Dataset922_KneeOAIZIB"
INFO_ZIP = Path(r"c:\Users\sanja\OneDrive\Desktop\ROSA_NEW\training\oaizib_info.zip")
OUT_META_DIR = Path(r"c:\Users\sanja\OneDrive\Desktop\ROSA_NEW\training\kneeaxis_pipeline\outputs")


def load_subject_table(zip_path: Path, inner_xlsx: str) -> dict:
    """Return mapping from case_id (e.g. 'oaizib_001') to SubjectID and metadata."""
    zf = zipfile.ZipFile(zip_path)
    wb = openpyxl.load_workbook(io.BytesIO(zf.read(inner_xlsx)))
    ws = wb.active
    rows = list(ws.iter_rows(values_only=True))
    mapping = {}
    for r in rows[1:]:
        if r[0] is None or r[1] is None:
            continue
        cmt_num = int(str(r[1]).strip())
        cid = f"oaizib_{cmt_num:03d}"
        mapping[cid] = {
            "subject_id": str(r[0]),
            "cmt_id": f"{cmt_num:03d}",
            "kl_grade": r[5],
            "gender": r[6],
            "age": r[7],
            "bmi": r[8],
        }
    return mapping


def inspect_split_pairs(img_dir: Path, lbl_dir: Path, limit_check: int = None) -> list:
    """Validate NIfTI image/mask pairs and collect geometry metadata."""
    lbl_files = sorted(lbl_dir.glob("*.nii.gz"))
    if limit_check:
        lbl_files = lbl_files[:limit_check]

    records = []
    errors = []
    for lf in lbl_files:
        cid = lf.name.replace(".nii.gz", "")
        imf = img_dir / f"{cid}_0000.nii.gz"
        if not imf.exists():
            errors.append(f"Missing image for {cid}: {imf}")
            continue
        try:
            img_nii = nib.load(str(imf))
            lbl_nii = nib.load(str(lf))
            if img_nii.shape != lbl_nii.shape:
                errors.append(f"Shape mismatch {cid}: {img_nii.shape} vs {lbl_nii.shape}")
                continue
            arr = np.asarray(img_nii.dataobj, dtype=np.float32)
            if not np.all(np.isfinite(arr)):
                errors.append(f"Non-finite intensities in {cid}")
                continue
            lbl_arr = np.asarray(lbl_nii.dataobj, dtype=np.int16)
            uniq = [int(x) for x in np.unique(lbl_arr)]
            if any(u < 0 or u > 5 for u in uniq):
                errors.append(f"Unexpected labels in {cid}: {uniq}")
                continue
            zooms = [round(float(z), 4) for z in img_nii.header.get_zooms()[:3]]
            axcodes = "".join(nib.aff2axcodes(img_nii.affine))
            records.append({
                "case_id": cid,
                "shape": list(img_nii.shape),
                "spacing_mm": zooms,
                "axcodes": axcodes,
                "labels": uniq,
                "img_min": float(arr.min()),
                "img_max": float(arr.max()),
            })
        except Exception as exc:
            errors.append(f"Corrupt NIfTI {cid}: {exc}")

    if errors:
        print(f"[WARN] {len(errors)} validation errors:")
        for e in errors[:10]:
            print("  ", e)
    return records, errors


def main():
    OUT_META_DIR.mkdir(parents=True, exist_ok=True)
    DATASET_DIR.mkdir(parents=True, exist_ok=True)

    # Move extracted directories into nnUNet_raw/Dataset922_KneeOAIZIB if present at RAW_DATA_ROOT
    for sub in ["imagesTr", "labelsTr", "imagesTs", "labelsTs"]:
        src = RAW_DATA_ROOT / sub
        dst = DATASET_DIR / sub
        if src.exists() and not dst.exists():
            print(f"[SETUP] Moving {src} -> {dst}")
            shutil.move(str(src), str(dst))
        elif not dst.exists():
            raise FileNotFoundError(f"Expected folder {src} or {dst} not found.")

    # Write nnUNet v2 dataset.json
    dataset_json = {
        "channel_names": {"0": "DESS_MRI"},
        "labels": {
            "background": 0,
            "Femur": 1,
            "Femoral_Cartilage": 2,
            "Tibia": 3,
            "Medial_Tibial_Cartilage": 4,
            "Lateral_Tibial_Cartilage": 5,
        },
        "numTraining": 404,
        "file_ending": ".nii.gz",
        "name": "Dataset922_KneeOAIZIB",
        "reference": "OAIZIB-CM v1.0 (Zenodo 14934086 / CartiMorph)",
        "licence": "CC-BY-NC-4.0",
    }
    with open(DATASET_DIR / "dataset.json", "w") as f:
        json.dump(dataset_json, f, indent=2)
    print(f"[OK] Wrote {DATASET_DIR / 'dataset.json'}")

    # Load subject metadata
    tr_meta = load_subject_table(INFO_ZIP, "info/subInfo_train.xlsx")
    ts_meta = load_subject_table(INFO_ZIP, "info/subInfo_test.xlsx")

    print("[CHECK] Verifying all 404 training and 103 testing volumes...")
    tr_records, tr_errs = inspect_split_pairs(DATASET_DIR / "imagesTr", DATASET_DIR / "labelsTr")
    ts_records, ts_errs = inspect_split_pairs(DATASET_DIR / "imagesTs", DATASET_DIR / "labelsTs")
    print(f"[CHECK] Valid TrainPool={len(tr_records)} (errs={len(tr_errs)}), Valid Test={len(ts_records)} (errs={len(ts_errs)})")

    if tr_errs or ts_errs:
        raise RuntimeError("Dataset integrity check found errors; inspect above output.")

    # Strict deterministic Subject-Level split: 380 train / 24 validation
    rng = np.random.default_rng(42)
    tr_cases = sorted([r["case_id"] for r in tr_records])
    tr_subjects = sorted(list({tr_meta[c]["subject_id"] for c in tr_cases}))
    assert len(tr_subjects) == len(tr_cases) == 404, "Expected 1:1 unique subjects in train pool"

    perm = rng.permutation(len(tr_cases))
    val_cases = sorted([tr_cases[i] for i in perm[:24]])
    train_cases = sorted([tr_cases[i] for i in perm[24:]])
    test_cases = sorted([r["case_id"] for r in ts_records])

    s_train = {tr_meta[c]["subject_id"] for c in train_cases}
    s_val = {tr_meta[c]["subject_id"] for c in val_cases}
    s_test = {ts_meta[c]["subject_id"] for c in test_cases}
    assert len(s_train & s_val) == 0, "Train/Val subject overlap!"
    assert len(s_train & s_test) == 0, "Train/Test subject overlap!"
    assert len(s_val & s_test) == 0, "Val/Test subject overlap!"

    splits_payload = {
        "seed": 42,
        "counts": {"train": len(train_cases), "val": len(val_cases), "test": len(test_cases)},
        "train": train_cases,
        "val": val_cases,
        "test": test_cases,
        "subject_overlap_verified_zero": True,
    }
    with open(OUT_META_DIR / "splits_380_24_103.json", "w") as f:
        json.dump(splits_payload, f, indent=2)

    integrity_payload = {
        "train_pool_shapes_sample": tr_records[:5],
        "test_shapes_sample": ts_records[:5],
        "unique_shapes_train": sorted(list({tuple(r["shape"]) for r in tr_records})),
        "unique_spacings_train": sorted(list({tuple(r["spacing_mm"]) for r in tr_records})),
        "unique_axcodes_train": sorted(list({r["axcodes"] for r in tr_records})),
        "unique_shapes_test": sorted(list({tuple(r["shape"]) for r in ts_records})),
        "unique_axcodes_test": sorted(list({r["axcodes"] for r in ts_records})),
    }
    with open(OUT_META_DIR / "dataset_integrity_report.json", "w") as f:
        json.dump(integrity_payload, f, indent=2)

    print("[OK] Split 380 / 24 / 103 saved with 0 subject overlap.")
    print("     Unique train shapes:", integrity_payload["unique_shapes_train"])
    print("     Unique train spacings:", integrity_payload["unique_spacings_train"])
    print("     Unique train axcodes:", integrity_payload["unique_axcodes_train"])
    print("     First 5 val cases:", val_cases[:5])


if __name__ == "__main__":
    main()
