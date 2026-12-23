import os
os.environ["STRIP_STAGE_PATH"] = "yes"

import serverless_wsgi
from app import app

def handler(event, context):
    return serverless_wsgi.handle_request(app, event, context)
