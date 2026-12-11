# -*- coding: utf-8 -*-
"""从 hf-mirror 下载 faster-whisper 模型快照"""
import os, sys
os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
from huggingface_hub import snapshot_download

repo, local = sys.argv[1], sys.argv[2]
p = snapshot_download(repo_id=repo, local_dir=local, allow_patterns=[
    "config.json", "model.bin", "tokenizer.json", "vocabulary.*",
    "preprocessor_config.json", "*.txt", "*.md"])
print("OK", p)
