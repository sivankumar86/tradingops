import uuid
from datetime import datetime, timezone
from decimal import Decimal

import boto3
from boto3.dynamodb.conditions import Key, Attr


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
    """
    Efficient DynamoDB schema for paper trading:

    PK: Entity type (ACCOUNT, POSITION, OPTION_POSITION, ORDER, TRADE, EQUITY)
    SK: Identifier or timestamp

    Queries always used except for reconciliation scan.
    GSI for date-based filtering (TRADE_DATE, EQUITY_DATE).
    """

    def __init__(self, table_name, region_name=None):
        self.table = boto3.resource("dynamodb", region_name=region_name).Table(table_name)

    def get_account(self):
        """Get singleton account record."""
        item = self.table.get_item(Key={"pk": "ACCOUNT", "sk": "SUMMARY"}).get("Item")
        return _from_dynamo(item) if item else None

    def save_account(self, account):
        """Save account summary."""
        item = dict(account)
        item.update({"pk": "ACCOUNT", "sk": "SUMMARY"})
        self.table.put_item(Item=_to_dynamo(item))

    def _query(self, pk, sk_prefix=None, limit=None, reverse=False):
        """Generic query operation (not scan)."""
        kwargs = {
            "KeyConditionExpression": Key("pk").eq(pk),
            "ScanIndexForward": not reverse,
        }
        if limit:
            kwargs["Limit"] = limit
        if sk_prefix:
            kwargs["KeyConditionExpression"] = Key("pk").eq(pk) & Key("sk").begins_with(sk_prefix)

        response = self.table.query(**kwargs)
        return [_from_dynamo(item) for item in response.get("Items", [])]

    def get_positions(self):
        """Query all active positions (PK=POSITION)."""
        return {item["symbol"]: item for item in self._query("POSITION")}

    def save_position(self, symbol, position):
        """Save equity position."""
        item = dict(position)
        item.update({"pk": "POSITION", "sk": symbol, "symbol": symbol})
        self.table.put_item(Item=_to_dynamo(item))

    def delete_position(self, symbol):
        """Delete closed position."""
        self.table.delete_item(Key={"pk": "POSITION", "sk": symbol})

    def get_option_positions(self):
        """Query all active option positions (PK=OPTION_POSITION)."""
        return {item["position_id"]: item for item in self._query("OPTION_POSITION")}

    def save_option_position(self, position):
        """Save option position."""
        item = dict(position)
        item.update({
            "pk": "OPTION_POSITION",
            "sk": position["position_id"],
            "position_id": position["position_id"],
        })
        self.table.put_item(Item=_to_dynamo(item))

    def delete_option_position(self, position_id):
        """Delete closed option position."""
        self.table.delete_item(Key={"pk": "OPTION_POSITION", "sk": position_id})

    def get_orders(self):
        """Query all active orders (PK=ORDER)."""
        return {item["order_id"]: item for item in self._query("ORDER")}

    def save_order(self, order):
        """Save order."""
        item = dict(order)
        item.update({
            "pk": "ORDER",
            "sk": order["order_id"],
            "order_id": order["order_id"],
        })
        self.table.put_item(Item=_to_dynamo(item))

    def delete_order(self, order_id):
        """Delete completed order."""
        self.table.delete_item(Key={"pk": "ORDER", "sk": order_id})

    def add_trade(self, trade):
        """Add trade record with timestamp-based SK for efficient querying."""
        trade_id = trade.get("trade_id") or uuid.uuid4().hex
        timestamp = trade.get("timestamp") or datetime.now(timezone.utc).isoformat()
        item = dict(trade)
        # SK format: YYYY-MM-DD#HH:MM:SS#trade_id for chronological order + uniqueness
        date_part = timestamp[:10]  # YYYY-MM-DD
        time_part = timestamp[11:19]  # HH:MM:SS
        item.update({
            "pk": "TRADE",
            "sk": f"{date_part}#{time_part}#{trade_id}",
            "trade_date": date_part,
            "trade_id": trade_id,
            "timestamp": timestamp,
        })
        self.table.put_item(Item=_to_dynamo(item))
        return trade_id

    def add_equity_snapshot(self, snapshot):
        """Add equity snapshot with timestamp-based SK for efficient querying."""
        timestamp = snapshot.get("timestamp") or datetime.now(timezone.utc).isoformat()
        item = dict(snapshot)
        # SK format: YYYY-MM-DD#HH:MM:SS for chronological order
        date_part = timestamp[:10]  # YYYY-MM-DD
        time_part = timestamp[11:19]  # HH:MM:SS
        item.update({
            "pk": "EQUITY",
            "sk": f"{date_part}#{time_part}",
            "equity_date": date_part,
            "timestamp": timestamp,
        })
        self.table.put_item(Item=_to_dynamo(item))

    def get_recent_trades(self, limit=20):
        """Query recent trades (most recent first) using reverse sort."""
        return self._query("TRADE", limit=limit, reverse=True)

    def get_trades_by_date(self, date_str, limit=100):
        """
        Query trades by specific date (YYYY-MM-DD) using SK prefix.
        This uses the GSI for efficient date-based filtering.
        """
        return self._query("TRADE", sk_prefix=date_str, limit=limit, reverse=True)

    def get_recent_equity_snapshots(self, limit=20):
        """Query recent equity snapshots (most recent first)."""
        return self._query("EQUITY", limit=limit, reverse=True)

    def get_equity_snapshots_by_date(self, date_str, limit=100):
        """Query equity snapshots by specific date using SK prefix."""
        return self._query("EQUITY", sk_prefix=date_str, limit=limit, reverse=True)

    def reconcile_all(self):
        """
        ONLY operation that uses scan - for reconciliation/audit.
        Returns all items grouped by entity type.
        """
        response = self.table.scan()
        items = [_from_dynamo(item) for item in response.get("Items", [])]

        reconciliation = {
            "ACCOUNT": [],
            "POSITION": [],
            "OPTION_POSITION": [],
            "ORDER": [],
            "TRADE": [],
            "EQUITY": [],
        }

        for item in items:
            pk = item.get("pk")
            if pk in reconciliation:
                reconciliation[pk].append(item)

        return reconciliation