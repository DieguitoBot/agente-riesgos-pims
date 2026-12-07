import os

bind = '0.0.0.0:8180'
# Un proceso mantiene la admisión global; threads permite salud/lecturas durante IA.
workers = 1
worker_class = 'gthread'
threads = int(os.getenv('PIMS_HTTP_THREADS', '4'))
timeout = int(os.getenv('PIMS_WEB_TIMEOUT', '2100'))
graceful_timeout = int(os.getenv('PIMS_WEB_GRACEFUL_TIMEOUT', '2100'))
accesslog = '-'
errorlog = '-'
# No registrar rutas/query, cabeceras, cuerpo, normativa ni credenciales.
access_log_format = '%(m)s %(s)s %(L)s'
