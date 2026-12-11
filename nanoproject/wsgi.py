"""WSGI kirish nuqtasi. Asl loyihadagi wsgi.py bilan bir xil vazifa."""
import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "nanoproject.settings")

application = get_wsgi_application()
