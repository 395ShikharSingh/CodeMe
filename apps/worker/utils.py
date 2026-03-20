"""
Utilities for the worker: download + unzip submission zips from S3.
Replaces apps/worker/src/lib/utils.ts.
"""
import os
import shutil
import subprocess
import zipfile
from pathlib import Path

import httpx

WORKER_ROOT = Path(__file__).parent
WORK_DIR = WORKER_ROOT / "work"


async def download_and_unzip_file(url: str, submission_id: str, logs_manager=None) -> Path:
    """Download a zip from S3 and extract it; returns path to the project folder."""
    WORK_DIR.mkdir(parents=True, exist_ok=True)

    zip_path = WORK_DIR / f"{submission_id}.zip"
    extracted_dir = WORK_DIR / "extracted"
    extracted_dir.mkdir(parents=True, exist_ok=True)

    if logs_manager:
        await logs_manager.add_log(f"Initiating download from S3: {url}")

    async with httpx.AsyncClient(timeout=120) as client:
        async with client.stream("GET", url) as response:
            total = int(response.headers.get("content-length", 0))
            size_mb = f"{total / (1024*1024):.2f}" if total else "unknown"
            if logs_manager:
                await logs_manager.add_log(f"File size: {size_mb} MB")
                await logs_manager.add_log("Downloading submission archive...")

            downloaded = 0
            last_logged = -1
            with open(zip_path, "wb") as f:
                async for chunk in response.aiter_bytes(chunk_size=65536):
                    f.write(chunk)
                    downloaded += len(chunk)
                    if total and logs_manager:
                        pct = int(downloaded / total * 100)
                        if pct != last_logged and pct <= 100:
                            last_logged = pct
                            await logs_manager.add_log(f"Download progress: {pct}%")

    if logs_manager:
        await logs_manager.add_log(" Download completed successfully")
        await logs_manager.add_log(" Extracting files from archive...")

    # Clear previously extracted artefacts
    if extracted_dir.exists():
        shutil.rmtree(extracted_dir)
    extracted_dir.mkdir(parents=True)

    with zipfile.ZipFile(zip_path, "r") as zf:
        file_count = len(zf.namelist())
        if logs_manager:
            await logs_manager.add_log(f"   Found {file_count} files/directories in archive")
        zf.extractall(extracted_dir)
        if logs_manager:
            await logs_manager.add_log(f" Successfully extracted {file_count} files")

    # Find the top-level project folder
    entries = list(extracted_dir.iterdir())
    if len(entries) == 1 and entries[0].is_dir():
        project_path = entries[0]
    else:
        project_path = extracted_dir

    if logs_manager:
        await logs_manager.add_log(f" Project identified: {project_path.name}")

    return project_path


async def run_shell(cmd: str, cwd: Path) -> tuple[str, str]:
    """Run a shell command asynchronously, returning (stdout, stderr)."""
    proc = await __import__("asyncio").create_subprocess_shell(
        cmd,
        cwd=str(cwd),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    stdout, stderr = await proc.communicate()
    return stdout.decode(), stderr.decode()
