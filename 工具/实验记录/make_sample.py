# -*- coding: utf-8 -*-
"""切出测试样本并测量转写速度"""
import os, sys, time, subprocess
import imageio_ffmpeg

HERE = os.path.dirname(os.path.abspath(__file__))
FF = imageio_ffmpeg.get_ffmpeg_exe()

src = os.path.join(r"D:\3学习类\亲密关系视频资料",
                   "VIP16课掌握下切聊天术让女生想方设法跟你聊",
                   "VIP16课掌握下切聊天术让女生想方设法跟你聊.mp3")
dst = os.path.join(HERE, "sample3min.wav")
if not os.path.exists(dst):
    subprocess.run([FF, "-y", "-hide_banner", "-loglevel", "error",
                    "-ss", "600", "-t", "180", "-i", src,
                    "-ar", "16000", "-ac", "1", dst], check=True)
print("sample:", dst, os.path.getsize(dst), "bytes")
