.PHONY: check run

check:
	python3 -m py_compile web_app.py desktop_app.py toeic_ota_loader.py packaging/windows/generate_ico.py packaging/android/stage_assets.py packaging/android/python/toeic_android_boot.py toeic_web/*.py tests/*.py toeic_plan/quick_study.py
	@if [ -f toeic_plan/qa_audit.py ]; then python3 -m py_compile toeic_plan/qa_audit.py; fi
	python3 -m unittest discover -s tests -v
	@if [ -f toeic_plan/qa_audit.py ]; then python3 toeic_plan/qa_audit.py; fi

run:
	python3 web_app.py
