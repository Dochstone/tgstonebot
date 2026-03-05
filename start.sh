#!/bin/bash
# TG STONE — запуск бота + веб-панели + сайта одновременно

echo "🚀 Запуск TG STONE..."
echo "📊 Dashboard: порт ${DASHBOARD_PORT:-8080}"
echo "🌐 Website:   порт ${WEBSITE_PORT:-5000}"
echo "🤖 Bot: polling"

# Запускаем dashboard в фоне
python3 dashboard.py &
DASH_PID=$!

# Запускаем website в фоне
python3 website.py &
WEB_PID=$!

# Запускаем бота (основной процесс)
python3 bot.py
BOT_EXIT=$?

# Если бот упал — убиваем dashboard и website тоже
kill $DASH_PID 2>/dev/null
kill $WEB_PID 2>/dev/null
exit $BOT_EXIT
