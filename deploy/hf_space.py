"""Publish the assistant as a Hugging Face Docker Space (free CPU tier, no card needed).

  1. Sign in once:   hf auth login        (a token with Write permission)
  2. Run:            python deploy/hf_space.py

It creates the public Space, stores the model keys from app/.env as Space secrets (never in the repository),
and uploads the committed files with the front matter a Space needs at the top of its README.
"""
import io
import os
import subprocess
import sys
import tarfile
import tempfile

from huggingface_hub import HfApi

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
NAME = "fde-academy-hackathon-ragnarok"
FRONT = """---
title: LaneSure Claims Desk Assistant
emoji: 🚗
colorFrom: green
colorTo: blue
sdk: docker
app_port: 8000
pinned: false
short_description: Claims desk assistant that cites the deciding clause
---

"""


def main():
    api = HfApi()
    user = api.whoami()["name"]
    repo_id = f"{user}/{NAME}"
    api.create_repo(repo_id, repo_type="space", space_sdk="docker", private=False, exist_ok=True)
    env = os.path.join(ROOT, "app", ".env")
    names = []
    if os.path.exists(env):
        for line in open(env, encoding="utf-8-sig"):
            k, eq, v = line.strip().partition("=")
            if eq and not k.startswith("#") and v.strip() and k.strip().endswith("_API_KEY"):
                api.add_space_secret(repo_id, k.strip(), v.strip())
                names.append(k.strip())
    print("secrets set:", ", ".join(sorted(names)) or "none")
    with tempfile.TemporaryDirectory() as stage:
        # exactly what is committed: nothing untracked, no .env, no local answers
        tar = subprocess.run(["git", "-C", ROOT, "archive", "--format=tar", "HEAD"], check=True, capture_output=True).stdout
        tarfile.open(fileobj=io.BytesIO(tar)).extractall(stage)
        readme = os.path.join(stage, "README.md")
        body = open(readme, encoding="utf-8").read()
        open(readme, "w", encoding="utf-8").write(FRONT + body)
        head = subprocess.run(["git", "-C", ROOT, "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
        api.upload_folder(folder_path=stage, repo_id=repo_id, repo_type="space", commit_message=f"Deploy commit {head}",
                          delete_patterns=["*"] if "--clean" in sys.argv else None)
    host = repo_id.replace("/", "-").replace("_", "-").lower()
    print(f"Space:  https://huggingface.co/spaces/{repo_id}")
    print(f"Live:   https://{host}.hf.space/ask")


if __name__ == "__main__":
    main()
