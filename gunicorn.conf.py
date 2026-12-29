import multiprocessing
import os


bind = os.environ.get('GUNICORN_BIND', '0.0.0.0:8000')
workers = int(os.environ.get('GUNICORN_WORKERS', multiprocessing.cpu_count() * 2 + 1))
accesslog = '-'
errorlog = '-'
loglevel = os.environ.get('LOG_LEVEL', default='info')
control_socket_disable = True
