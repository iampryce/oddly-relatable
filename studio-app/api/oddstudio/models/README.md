# Bundled models

`face_detection_yunet_2023mar.onnx` is YuNet, a small face detector (233 KB) from the OpenCV Zoo
(https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet), MIT licence, copyright (c) 2020 Shiqi Yu.
It runs on the CPU through OpenCV (`cv2.FaceDetectorYN`) and is used only to place the crop of a wide picture in a square or
tall video. Nothing is sent anywhere. SHA-256: 8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4.
