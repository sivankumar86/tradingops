from main import main


def handler(event, context):
    result = main()
    return {
        "statusCode": 200,
        "signals": len(result),
    }