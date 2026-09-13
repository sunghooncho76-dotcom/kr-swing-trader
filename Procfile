# Railway 서비스별 Start Command 참고용.
# Railway 대시보드에서 서비스를 추가하고 아래 명령을 Start Command 로 지정,
# 크론 서비스는 Settings → Cron Schedule 에 UTC 표현식을 입력한다.
web: streamlit run dashboard/app.py --server.port $PORT --server.address 0.0.0.0
scanner: python scripts/run_scanner.py
entry: python scripts/run_entry.py
monitor: python scripts/run_monitor.py
