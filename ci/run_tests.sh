#!/usr/bin/env bash
set -e

NET="bp-test-net-$$"
DB_CONT="bp-test-pg-$$"
TEST_CONT="bp-pytest-$$"

cleanup() {
  docker rm -f "$TEST_CONT" "$DB_CONT" >/dev/null 2>&1 || true
  docker network rm "$NET" >/dev/null 2>&1 || true
}
trap cleanup EXIT

echo "=== Сборка CI-образа для тестирования ==="
docker build -f Dockerfile.ci -t bubblepop-ci .

echo "=== Запуск временного контейнера PostgreSQL для интеграционных тестов ==="
docker network create "$NET" >/dev/null
docker run -d --name "$DB_CONT" --network "$NET" \
  -e POSTGRES_DB=bubble_pop_test \
  -e POSTGRES_USER=postgres \
  -e POSTGRES_PASSWORD=postgres \
  postgres:18 >/dev/null

for i in $(seq 1 25); do
  if docker exec "$DB_CONT" pg_isready -U postgres -d bubble_pop_test >/dev/null 2>&1; then
    break
  fi
  sleep 1
done

mkdir -p report
echo "=== Запуск юнит- и интеграционных тестов (pytest) ==="
set +e
docker run --name "$TEST_CONT" --network "$NET" \
  -e DB_HOST="$DB_CONT" \
  -e DB_PORT=5432 \
  -e DB_NAME=bubble_pop_test \
  -e DB_USER=postgres \
  -e DB_PASSWORD=postgres \
  bubblepop-ci python -m pytest -v -W ignore::DeprecationWarning --junitxml=/tmp/junit.xml
EXIT_CODE=$?
set -e

docker cp "$TEST_CONT":/tmp/junit.xml report/junit.xml 2>/dev/null || true
exit $EXIT_CODE
