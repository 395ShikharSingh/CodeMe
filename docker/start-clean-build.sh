#!/bin/bash
# build before up, since compose by default will not rebuild cached images
docker compose -f ./docker/docker-compose.yml build

docker compose -f ./docker/docker-compose.yml up -d --wait

# Run database migrations (from the project root using Alembic or Prisma)
# Update this path to your local devforces project root:
cd "$(dirname "$0")/.." && echo "Services are up and running."
