"""
Shared Redis clients (read/write + pub/sub).
Replaces the redisClient and pubSub exports from apps/backend/src/index.ts.
"""
import os
import redis.asyncio as aioredis
from dotenv import load_dotenv

load_dotenv()

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379")

# General-purpose Redis client (LPUSH, ZADD, etc.)
redis_client: aioredis.Redis = aioredis.from_url(REDIS_URL, decode_responses=True)

# Dedicated pub/sub client (subscribe blocks the connection)
pubsub_client: aioredis.Redis = aioredis.from_url(REDIS_URL, decode_responses=True)
