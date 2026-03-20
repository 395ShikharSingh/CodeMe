"""
Worker entry point — waits for jobs on the Redis queue then runs them.
Replaces apps/worker/src/index.ts.
"""
import asyncio
import json
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path

import redis.asyncio as aioredis
from dotenv import load_dotenv
from sqlalchemy import select
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker

from logs_manager import LogsManager
from utils import download_and_unzip_file, run_shell, WORK_DIR

load_dotenv()

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379")
REDIS_QUEUE_NAME = "submission_queue"

DATABASE_URL = os.getenv("DATABASE_URL", "")
if DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = DATABASE_URL.replace("postgresql://", "postgresql+asyncpg://", 1)
elif DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql+asyncpg://", 1)

engine = create_async_engine(DATABASE_URL, echo=False)
DBSession = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


async def main():
    redis_client = aioredis.from_url(REDIS_URL, decode_responses=True)
    pub_sub = aioredis.from_url(REDIS_URL, decode_responses=True)

    await redis_client.ping()
    print("Connected to Redis (queue)")
    await pub_sub.ping()
    print("Connected to Redis (pubsub)")

    while True:
        raw = await redis_client.brpop(REDIS_QUEUE_NAME, timeout=0)
        if not raw:
            continue

        _, payload_str = raw
        payload = json.loads(payload_str)
        submission_id = payload["id"]
        challenge_id = payload["challengeId"]
        url = payload["url"]

        start_time = time.time()
        logs = LogsManager(pub_sub, submission_id)
        number_of_errors = 0

        await logs.add_log(" Starting submission processing...")
        await logs.add_log(f" Submission ID: {submission_id}")
        await logs.add_log(f" Challenge ID: {challenge_id}")
        await logs.add_log(f" Downloading submission from: {url}")

        try:
            project_path = await download_and_unzip_file(url, submission_id, logs)
            await logs.add_log(f" Project extracted successfully: {project_path}")

            await logs.add_log(" Building Docker container (this may take a few minutes)...")
            await logs.add_log(" Step 1/2: Building Docker image...")

            build_out, build_err = await run_shell("docker compose build --no-cache", project_path)
            for line in (build_out or build_err).splitlines():
                if line.strip():
                    await logs.add_log(f"   {line.strip()}")
            await logs.add_log(" Docker image built successfully")

            await logs.add_log(" Step 2/2: Starting Docker containers...")
            up_out, up_err = await run_shell("docker compose up -d", project_path)
            for line in (up_out or up_err).splitlines():
                if line.strip():
                    await logs.add_log(f"   {line.strip()}")
            await logs.add_log(" Docker containers started successfully")

            # Fetch test file from DB
            async with DBSession() as db:
                # lazy import to avoid circular
                from sqlalchemy import text
                result = await db.execute(
                    text('SELECT "testFile", "totalTestCases" FROM "Challenge" WHERE id = :id'),
                    {"id": challenge_id}
                )
                row = result.one_or_none()

            if not row:
                await logs.add_log(" Error: Test file not found for challenge", "error")
                raise RuntimeError("Test file not found")

            test_file_content, total_test_cases = row[0], row[1]
            test_file_path = WORK_DIR / "index.test.ts"
            test_file_path.write_text(test_file_content)

            await logs.add_log(f" Preparing test suite ({total_test_cases} test cases expected)")
            await logs.add_log(" Test file written successfully")
            await logs.add_log(" Waiting for service to be ready (health check)...")

            health_attempts = 0
            max_attempts = 30
            import httpx
            while True:
                try:
                    async with httpx.AsyncClient(timeout=2) as client:
                        resp = await client.get("http://localhost:8000/health")
                    if resp.status_code < 500:
                        if health_attempts > 0:
                            await logs.add_log(f" Service is healthy (after {health_attempts} attempt(s))")
                        else:
                            await logs.add_log(" Service is ready")
                        await logs.add_log(" Starting test execution...")
                        break
                except Exception:
                    number_of_errors += 1
                    health_attempts += 1
                    if health_attempts >= max_attempts:
                        await logs.add_log(f" Service health check failed after {max_attempts} attempts", "error")
                        raise RuntimeError("Service failed to become healthy")
                    if health_attempts % 5 == 0:
                        await logs.add_log(f" Still waiting for service... (attempt {health_attempts}/{max_attempts})")
                    await asyncio.sleep(2)

            # Run tests
            try:
                await logs.add_log(f" Executing {total_test_cases} test cases...")
                stdout, stderr = await run_shell(
                    f'npx vitest "{test_file_path}" --run',
                    WORK_DIR,
                )
                output = stdout or stderr
                clean = re.sub(r"\x1B\[[0-9;]*m", "", output)

                passed_match = re.search(r"Tests\s+(\d+)\s+passed", clean, re.IGNORECASE)
                failed_match = re.search(r"(\d+)\s+failed", clean, re.IGNORECASE)
                test_match = re.search(r"(\d+)\s+test", clean, re.IGNORECASE)

                if test_match:
                    await logs.add_log(f"   Running {test_match.group(1)} test(s)...")

                for line in clean.splitlines():
                    if any(k in line for k in ("PASS", "FAIL", "✓", "✗")) or (
                        "test" in line and ("passed" in line or "failed" in line)
                    ):
                        if line.strip() and len(line) < 200:
                            await logs.add_log(f"   {line.strip()}")

                n_passed = int(passed_match.group(1)) if passed_match else 0
                n_failed = int(failed_match.group(1)) if failed_match else (total_test_cases - n_passed)

                result = {"passed": n_passed, "total": total_test_cases, "failed": n_failed}

                if n_passed == total_test_cases:
                    await logs.add_log(f" All tests passed! ({n_passed}/{total_test_cases})")
                else:
                    await logs.add_log(f"  Tests completed: {n_passed} passed, {n_failed} failed ({total_test_cases} total)")

                await logs.publish_result(result)

            except Exception as err:
                await logs.add_log(" Test execution encountered errors", "error")
                err_str = re.sub(r"\x1B\[[0-9;]*m", "", str(err))

                failed_m = re.search(r"(\d+)\s+failed", err_str, re.IGNORECASE)
                passed_m = re.search(r"(\d+)\s+passed", err_str, re.IGNORECASE)
                n_failed = int(failed_m.group(1)) if failed_m else 0
                n_passed = int(passed_m.group(1)) if passed_m else (total_test_cases - n_failed)

                for line in err_str.splitlines():
                    if any(k in line for k in ("FAIL", "Error", "failed")):
                        if line.strip() and len(line) < 200:
                            await logs.add_log(f"   {line.strip()}", "error")

                result = {"passed": n_passed, "total": total_test_cases, "failed": n_failed}
                await logs.add_log(f"  Test results: {n_passed} passed, {n_failed} failed ({total_test_cases} total)", "error")
                await logs.publish_result(result)

        finally:
            await logs.add_log(" Cleaning up resources...")
            await logs.add_log("   Stopping Docker containers...")
            try:
                await run_shell("docker compose down --rmi all", project_path)
                await logs.add_log("   Docker containers stopped and removed")
            except Exception:
                await logs.add_log("     Warning: Some Docker cleanup steps may have failed", "error")

            await logs.add_log("   Removing temporary files...")
            try:
                extracted = WORK_DIR / "extracted"
                zip_f = WORK_DIR / f"{submission_id}.zip"
                test_f = WORK_DIR / "index.test.ts"
                for p in (extracted, zip_f, test_f):
                    if p.exists():
                        if p.is_dir():
                            import shutil
                            shutil.rmtree(p)
                        else:
                            p.unlink()
                await logs.add_log("    Temporary files cleaned up")
            except Exception:
                await logs.add_log("     Warning: Some file cleanup steps may have failed", "error")

            total_time = time.time() - start_time
            minutes = int(total_time // 60)
            seconds = total_time % 60
            if minutes > 0:
                await logs.add_log(f"  Total processing time: {minutes}m {seconds:.0f}s")
            else:
                await logs.add_log(f"  Total processing time: {total_time:.1f}s")

            if number_of_errors > 0:
                await logs.add_log(f"ℹ️  Health check retries: {number_of_errors}")

            await logs.add_log(" Submission processing completed")


if __name__ == "__main__":
    asyncio.run(main())
