# ROSA Knee Attention U-Net GPU Training Package

This package contains everything needed to train the 4-class Knee Bone Segmentation model on GPU.

## Contents:
- `ROSA_Attention_UNet_Training.ipynb` — Interactive Jupyter Notebook (run on JupyterHub, Colab, or Kaggle)
- `train_unet_standalone.py` — Python CLI script for running training from terminal
- `dataset/images/` — 500 knee slice images (grayscale PNG)
- `dataset/masks/` — 500 ground truth masks (0=BG, 1=Femur, 2=Tibia, 3=Patella)
- `outputs/` — Where trained weights `best_model.pth`, plots, and metrics are saved

## Option A: Run via Jupyter Notebook (JupyterHub / Colab / Kaggle)
1. Upload this entire folder (or `ROSA_Knee_GPU_Training.zip`) to your GPU environment.
2. Open `ROSA_Attention_UNet_Training.ipynb`.
3. Select "Run All Cells".

## Option B: Run via Terminal (College GPU / SSH)
```bash
python train_unet_standalone.py --data_dir ./dataset --batch_size 16 --epochs 30
```

## After Training:
Take the generated `best_model.pth` from `outputs/` and place it in your ROSA frontend models folder:
`ROSA_NEW/models/attention-unet/outputs/best_model.pth`
