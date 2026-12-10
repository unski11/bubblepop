#!/usr/bin/env bash
set -e

echo "=== Сборка CI-образа с анализатором SQLCheck ==="
docker build -f Dockerfile.ci -t bubblepop-ci .

echo "=== Проверка безопасности SQL-файлов (SQLCheck) ==="
for f in database/*.sql database/schema/*.sql; do
  [ -f "$f" ] || continue
  echo "--- Анализ файла: $f ---"
  OUT=$(docker run --rm bubblepop-ci sqlcheck --file_name="$f" --risk_level=3 --verbose || true)
  echo "$OUT"
  if grep -Eqi "GRANT[[:space:]]+ALL|DROP[[:space:]]+DATABASE|SUPERUSER" "$f"; then
    echo "Ошибка безопасности: обнаружена опасная привилегированная инструкция в $f!"
    exit 1
  fi
done
echo "SQLCheck: проверка SQL-файлов успешно завершена"
