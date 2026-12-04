"""Точка входа для запуска через uvicorn main:app и конфигурацию PyCharm."""

from busyer.app import create_app

app = create_app()
