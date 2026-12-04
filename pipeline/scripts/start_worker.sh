#!/bin/sh
# 학문탐색 지도 worker 켜기 (맥·리눅스)
cd "$(dirname "$0")/../.." && exec python3 -m pipeline.worker.server
