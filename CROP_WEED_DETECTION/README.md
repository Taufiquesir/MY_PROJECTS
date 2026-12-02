# Crop and Weed Detection (YOLOv3)

An object-detection system that finds **crops** (sesame) and **weeds** in field images, so pesticide can be sprayed only where weeds are.

## Problem

Weeds compete with crops for water, light and nutrients, which lowers yield and quality. Spraying pesticide over the whole field is wasteful and can leave chemical residue on the crop and harm the environment. If weeds can be located automatically, spraying can be targeted and the amount of chemical used drops.

## Approach

| Step | Details |
|---|---|
| Dataset | Kaggle: [Crop and Weed Detection Data with Bounding Boxes](https://www.kaggle.com/datasets/ravirajsinh45/crop-and-weed-detection-data-with-bounding-boxes), about 1,300 images of sesame crops and weeds, labelled in YOLO format |
| Model | YOLOv3 (Darknet framework), 2 classes: `crop`, `weed` |
| Training | Transfer learning from the pretrained `darknet53.conv.74` convolutional weights, on Google Colab with a GPU |
| Inference | Darknet network loaded in Jupyter, using OpenCV (`cv2.dnn`) and a PyTorch re-implementation of the Darknet parser |
| Output | Bounding boxes with class name and confidence drawn on the image |

### Training settings (from `crop_weed.cfg`)

| Setting | Value |
|---|---|
| Input size | 512 x 512 |
| Batch / subdivisions | 32 / 16 |
| Learning rate | 0.001 (burn-in 1000 iterations) |
| Momentum / decay | 0.9 / 0.0005 |
| Max batches | 4000 (learning rate steps at 3200 and 3600) |
| Augmentation | saturation 1.5, exposure 1.5, hue 0.1 |
| Anchors | 9 standard YOLOv3 anchors, 3 detection scales, `classes=2` |

## Project structure

```
Crop-and-Weed-Detection-main/
├── README.md
├── Crop_weed_detection_training/        # Training side
│   ├── crop_weed_detection.ipynb        # Colab notebook: build Darknet, download data, train, evaluate
│   ├── crop_weed.cfg                    # YOLOv3 config for 2 classes
│   ├── obj.data                         # classes, train/valid lists, names, backup path
│   ├── obj.names                        # class names: crop, weed
│   ├── generate_train.py                # builds train.txt from the image folder
│   ├── backup/                          # trained weights are saved here
│   └── test/                            # 10 labelled test images (4 crop, 6 weed)
└── performing_detection/                # Inference side
    ├── requirements.txt
    ├── cv2/                             # PyTorch/Darknet version
    │   ├── darknet.py                   # Darknet model: cfg parser, weight loader, YOLO layers
    │   ├── utils.py                     # IoU, non-max suppression, box drawing
    │   └── performing_detection.ipynb   # run detection on images
    ├── opencv/                          # OpenCV DNN version
    │   └── detection_with_opencv.ipynb
    └── data/
        ├── cfg/crop_weed.cfg
        ├── names/obj.names
        ├── weights/                     # put the trained weights here
        ├── images/                      # sample input images
        └── detection/                   # sample output images
```

## Setup

You need Python 3 and Jupyter.

```bash
git clone <this repository>
cd Crop-and-Weed-Detection-main
pip install -r performing_detection/requirements.txt
```

### Download the weights

The trained weights file is too large for GitHub:
[download from Google Drive](https://drive.google.com/file/d/1-Aam2D-fqnwecbeHwa4rtzxtNjwcDkP6/view).

Save it as:

```
performing_detection/data/weights/crop_weed_detection.weights
```

You can use your own weights instead, as long as the file name matches the one in the notebook (or you change it there).

## Running detection

There are two notebooks. Both load the same config and weights.

**Option 1: PyTorch version**

```bash
cd performing_detection/cv2
jupyter notebook performing_detection.ipynb
```

The notebook loads the network with `Darknet` from `darknet.py` and shows the layer list. It then runs `detection(path)` on an image. This resizes the image to the network size, runs the network and applies non-max suppression. It then plots the boxes with labels. Two thresholds can be changed:
- `nms_thresh` (default 0.6): minimum confidence for a box to be kept
- `iou_thresh` (default 0.4): overlapping boxes above this IoU are merged

**Option 2: OpenCV version**

```bash
cd performing_detection/opencv
jupyter notebook detection_with_opencv.ipynb
```

This loads the network with `cv2.dnn.readNetFromDarknet`, runs one forward pass and applies `cv2.dnn.NMSBoxes`. It draws the boxes and saves the result image. The confidence and NMS thresholds are both 0.5 by default.

Sample inputs are in `performing_detection/data/images/` and sample results in `performing_detection/data/detection/`.

## Training your own model

Training was done in `Crop_weed_detection_training/crop_weed_detection.ipynb` on Google Colab (GPU runtime). The steps in the notebook are:

1. Clone [AlexeyAB/darknet](https://github.com/AlexeyAB/darknet) and build it with `GPU=1`, `CUDNN=1`, `OPENCV=1`.
2. Mount Google Drive, which holds the config files, the test images and the saved weights.
3. Download the dataset from Kaggle (you need a `kaggle.json` API key) and unzip it into `darknet/data/`.
4. Copy `crop_weed.cfg`, `obj.data` and `obj.names` into Darknet, then run `generate_train.py` to create `train.txt` (a list of image paths).
5. Download the pretrained weights: `darknet53.conv.74`.
6. Train:
   ```bash
   ./darknet detector train data/obj.data cfg/crop_weed.cfg darknet53.conv.74 -dont_show
   ```
7. Switch the config to test mode (`batch=1`, `subdivisions=1`), then run the detector on test images:
   ```bash
   ./darknet detector test data/obj.data cfg/crop_weed.cfg <weights> <image>
   ```
8. Evaluate on the test images:
   ```bash
   ./darknet detector map data/obj.data cfg/crop_weed.cfg <weights>
   ```

`obj.data` points to Colab paths (`/content/darknet/...` and `/mydrive/...`). Edit them if you train somewhere else.

## Test data

`Crop_weed_detection_training/test/` has 10 images (4 crop, 6 weed). Each has a `.txt` file in YOLO format, with one line per object:

```
<class_id> <x_center> <y_center> <width> <height>
```

All coordinates are relative to the image size (0 to 1). Class `0` is `crop` and class `1` is `weed`.

## Tech stack

- Python, Jupyter Notebook
- YOLOv3 and the Darknet framework
- OpenCV (`opencv-python`)
- PyTorch (weight loading and the model in `darknet.py`)
- NumPy, pandas, SciPy, matplotlib, seaborn, Pillow, tqdm
- Google Colab (GPU) for training

## Limitations and future work

- The model is trained on one crop (sesame), so other crops and fields may need new training data.
- No accuracy numbers (mAP, precision, recall) are included yet. Running `darknet detector map` on the test set and adding the results here would show how well it performs.
- Detection runs on single images in a notebook. A next step is a script for video or live camera, and possibly a link to a spraying system.
- Different lighting, soil and growth stages affect results, so more varied data would help.
