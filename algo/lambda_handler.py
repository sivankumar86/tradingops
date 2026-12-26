import json

from trader import run


def handler(event, context):
    result = run()
    return {
        "statusCode": 200,
        "body": json.dumps(result, default=str),
    }