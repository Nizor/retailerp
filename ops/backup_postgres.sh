#!/usr/bin/env bash
set -euo pipefail

if [[ $# -ne 1 ]]; then
    echo "Usage: $0 <s3-bucket-name>" >&2
    exit 2
fi

timestamp="$(date -u +%Y%m%dT%H%M%SZ)"
docker compose --env-file .env.production exec -T db \
    pg_dump -Fc -U retail_erp retail_erp |
    aws s3 cp - "s3://$1/retail-erp/$timestamp.dump" --sse AES256
