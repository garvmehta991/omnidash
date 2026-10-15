#!/usr/bin/env bash
# OmniDash Kiosk Launch Wrapper
# Waits for localhost:5000 to become responsive before opening Firefox in kiosk mode,
# preventing "Unable to connect" race conditions on boot.

TIMEOUT=30
ELAPSED=0

while [ $ELAPSED -lt $TIMEOUT ]; do
    HTTP_CODE=$(curl -s -o /dev/null -w "%{http_code}" http://127.0.0.1:5000/api/v1/status 2>/dev/null || true)
    if [ "$HTTP_CODE" = "200" ]; then
        break
    fi
    sleep 1
    ELAPSED=$((ELAPSED + 1))
done

exec firefox --kiosk http://localhost:5000
