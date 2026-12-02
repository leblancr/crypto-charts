#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKEND="$ROOT/backend"
FRONTEND="$ROOT/frontend"

TARGET=/opt/crypto-charts/backend
WEBROOT=/var/www/crypto-charts
ENV_FILE=/etc/crypto-charts/backend.env

for file in "$BACKEND/pyproject.toml" "$BACKEND/uv.lock" \
            "$BACKEND/backend/main.py" \
            "$FRONTEND/package.json" "$FRONTEND/package-lock.json"; do
    test -f "$file" || {
        echo "ERROR: Missing $file"
        exit 1
    }
done

test -f "$ENV_FILE" || {
    echo "ERROR: Missing $ENV_FILE; refusing to deploy without configuration."
    exit 1
}

command -v uv >/dev/null
command -v npm >/dev/null
command -v rsync >/dev/null

echo "Building Crypto Charts frontend..."
cd "$FRONTEND"
npm ci
npm run build
test -f dist/index.html

echo "Installing Crypto Charts backend..."
sudo install -d -o ilya -g ilya "$TARGET"
sudo rsync -a --delete \
    --exclude='.venv/' \
    --exclude='.env' \
    --exclude='__pycache__/' \
    "$BACKEND/" "$TARGET/"

sudo chown -R ilya:ilya "$TARGET"

echo "Synchronizing production Python environment..."
sudo -u ilya env \
    UV_PROJECT_ENVIRONMENT="$TARGET/.venv" \
    uv sync --project "$TARGET" --locked --no-dev --no-editable

echo "Deploying frontend to $WEBROOT..."
sudo install -d -o root -g root "$WEBROOT"
sudo rsync -a --delete "$FRONTEND/dist/" "$WEBROOT/"

echo "Restarting Crypto Charts backend..."
sudo systemctl restart crypto-charts
sudo systemctl is-active --quiet crypto-charts

echo "Checking backend..."
for attempt in {1..30}; do
    if curl -fsS http://127.0.0.1:9000/openapi.json >/dev/null; then
        break
    fi
    if [[ "$attempt" -eq 30 ]]; then
        sudo systemctl status crypto-charts --no-pager -l
        sudo journalctl -u crypto-charts -n 50 --no-pager
        exit 1
    fi
    sleep 2
done

echo "Checking Nginx frontend and API..."
curl -fsS http://127.0.0.1/crypto-charts/ >/dev/null
curl -fsS http://127.0.0.1/crypto-charts/api/openapi.json >/dev/null

echo "Crypto Charts local deployment successful."
echo "Frontend: http://127.0.0.1/crypto-charts/"
echo "Backend:  http://127.0.0.1:9000/"
