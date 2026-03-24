# #!/usr/bin/env bash

# set -euo pipefail

# APP_DIR="/home/ubuntu/lutio_be/lutio_api"
# BRANCH="staging"

# cd "$APP_DIR"

# test -f .env || { echo "Missing $APP_DIR/.env"; exit 1; }

# echo "Fetching latest code from $BRANCH..."
# git fetch origin "$BRANCH"
# git reset --hard "origin/$BRANCH"

# echo "Docker info..."
# sudo docker version
# sudo docker network ls

# echo "Ensuring external network exists..."
# if ! sudo docker network inspect traefik-public >/dev/null 2>&1; then
#   sudo docker network create traefik-public
# fi

# echo "Stopping old stack..."
# sudo docker compose \
#   -f docker-compose.yml \
#   -f docker-compose.traefik.yml \
#   --env-file .env \
#   down --remove-orphans || true

# echo "Building and starting staging stack..."
# sudo docker compose \
#   -f docker-compose.yml \
#   -f docker-compose.traefik.yml \
#   --env-file .env \
#   up -d --build

# echo "Container status..."
# sudo docker compose \
#   -f docker-compose.yml \
#   -f docker-compose.traefik.yml \
#   --env-file .env \
#   ps

# echo "Recent logs..."
# sudo docker compose \
#   -f docker-compose.yml \
#   -f docker-compose.traefik.yml \
#   --env-file .env \
#   logs --tail=100 prestart backend worker traefik || true

# echo "Deployment completed."

#!/usr/bin/env bash

# Exit immediately if a command exits with a non-zero status
set -euo pipefail

APP_DIR="/home/ubuntu/lutio_be/lutio_api"
BRANCH="staging"

cd "$APP_DIR"

# Ensure env is on server
test -f .env || { echo "Error: Missing $APP_DIR/.env file"; exit 1; }

echo "--- Fetching latest code from $BRANCH ---"
git fetch origin "$BRANCH"
git reset --hard "origin/$BRANCH"

echo "--- Docker Cleanup ---"
# Optional: Clean up unused images to save disk space on EC2
sudo docker system prune -f || true

echo "--- Building and starting stack (NGINX Mode) ---"
# We no longer use traefik.yml. Docker Compose will use docker-compose.yml 
# and automatically ignore the override file because we aren't calling it.
sudo docker compose --env-file .env up -d --build --remove-orphans

echo "--- Showing running containers ---"
sudo docker compose ps

echo "--- Recent logs for Backend & Worker ---"
# We removed traefik from the logs list since it's no longer a service here
sudo docker compose logs --tail=50 prestart backend worker || true

echo "--- Deployment completed ---"
echo "Note: Ensure host Nginx is pointing to http://127.0.0.1:8000"