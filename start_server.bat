@echo off
chcp 65001 > nul
title DocConvert Studio - 문서 변환 서버
cd /d "%~dp0"
echo ======================================================
echo   DocConvert Studio (PC · 아이폰 통합 문서 변환기)
echo ======================================================
echo.
echo [PC 접속]     http://localhost:8000
echo [아이폰 접속] 같은 Wi-Fi에서 앱 내 "설치 · 보안 안내" 주소 확인
echo [종료 방법]   이 창을 닫거나 Ctrl + C 를 누르세요.
echo.
python -m uvicorn server.app:app --host 0.0.0.0 --port 8000
pause
