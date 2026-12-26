import uuid
from datetime import datetime, timezone
from decimal import Decimal

import boto3
from boto3.dynamodb.conditions import Key


def _to_dynamo(value):
    if isinstance(value, dict):
        return {key: _to_dynamo(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_to_dynamo(item) for item in value]
    if isinstance(value, float):
        return Decimal(str(value))
    return value


def _from_dynamo(value):
    if isinstance(value, dict):
        return {key: _from_dynamo(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_from_dynamo(item) for item in value]
    if isinstance(value, Decimal):
        return float(value)
    return value


class DynamoState:
    def __init__(self, table_name, region_name=None):
        self.table = boto3.resource("dynamodb", region_name=region_name).Table(table_name)

    def get_account(self):
        item = self.table.get_item(Key={"pk": "ACCOUNT", "sk": "SUMMARY"}).get("Item")
        return _from_dynamo(item) if item else None

    def save_account(self, account):
        item = dict(account)
        item.update({"pk": "ACCOUNT", "sk": "SUMMARY"})
        self.table.put_item(Item=_to_dynamo(item))

    def _query(self, pk):
        response = self.table.query(KeyConditionExpression=Key("pk").eq(pk))
        return [_from_dynamo(item) for item in response.get("Items", [])]

    def get_positions(self):
        return {item["symbol"]: item for item in self._query("POSITION")}

    def save_position(self, symbol, position):
        item = dict(position)
        item.update({"pk": "POSITION", "sk": symbol, "symbol": symbol})
        self.table.put_item(Item=_to_dynamo(item))

    def delete_position(self, symbol):
        self.table.delete_item(Key={"pk": "POSITION", "sk": symbol})

    def get_option_positions(self):
        return {item["position_id"]: item for item in self._query("OPTION_POSITION")}

    def save_option_position(self, position):
        item = dict(position)
        item.update({
            "pk": "OPTION_POSITION",
            "sk": position["position_id"],
            "position_id": position["position_id"],
        })
        self.table.put_item(Item=_to_dynamo(item))

    def delete_option_position(self, position_id):
        self.table.delete_item(Key={"pk": "OPTION_POSITION", "sk": position_id})

    def get_orders(self):
        return {item["order_id"]: item for item in self._query("ORDER")}

    def save_order(self, order):
        item = dict(order)
        item.update({
            "pk": "ORDER",
            "sk": order["order_id"],
            "order_id": order["order_id"],
        })
        self.table.put_item(Item=_to_dynamo(item))

    def delete_order(self, order_id):
        self.table.delete_item(Key={"pk": "ORDER", "sk": order_id})

    def add_trade(self, trade):
        trade_id = trade.get("trade_id") or uuid.uuid4().hex
        item = dict(trade)
        item.update({"pk": "TRADE", "sk": trade_id, "trade_id": trade_id})
        self.table.put_item(Item=_to_dynamo(item))
        return trade_id

    def add_equity_snapshot(self, snapshot):
        timestamp = snapshot.get("timestamp") or datetime.now(timezone.utc).isoformat()
        item = dict(snapshot)
        item.update({"pk": "EQUITY", "sk": timestamp, "timestamp": timestamp})
        self.table.put_item(Item=_to_dynamo(item))

    def get_recent_trades(self, limit=20):
        trades = sorted(
            self._query("TRADE"),
            key=lambda item: item.get("timestamp", ""),
            reverse=True,
        )
        return trades[:limit]