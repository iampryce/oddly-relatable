# Bundled models

`face_detection_yunet_2023mar.onnx` is YuNet, a small face detector (233 KB) from the OpenCV Zoo
(https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet), MIT licence, copyright (c) 2020 Shiqi Yu.
It runs on the CPU through OpenCV (`cv2.FaceDetectorYN`) and is used only to place the crop of a wide picture in a square or
tall video. Nothing is sent anywhere. SHA-256: 8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4.

## yamnet.onnx, yamnet_class_map.csv
Google's YAMNet audio-event model (Apache 2.0; https://www.kaggle.com/models/google/yamnet), converted to ONNX by
https://huggingface.co/zeropointnine/yamnet-onnx (Apache 2.0). It takes 16 kHz mono audio and scores 521 sound classes every 0.48 s
(laughter, applause, screaming, crying, gunshots and so on). `audio_events.py` runs it on the server: no network, no cost.
SHA-256 of yamnet.onnx: 1510041dce24a2e9e84ec546807ac408ae496da6d1ed41bc3ccba649623f8e19
