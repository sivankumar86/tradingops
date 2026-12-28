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
    Optimized DynamoDB schema for paper trading - NO HOT PARTITIONS:

    PK: Date-based partition (YYYY-MM-DD) - distributes across time
        - Today's data: "TODAY"
        - Historical: specific dates
        - Prevents hot partitions

    SK: Entity type and ID (TYPE#ID or TYPE#ID#TIMESTAMP)
        - Examples: "ACCOUNT#SUMMARY", "POSITION#NIFTYBEES", "TRADE#abc123"
        - Allows prefix queries by entity type within a partition
        - Maintains order within partition

    GSI (EntityType-Date): For querying all active entities regardless of date
        - Query all POSITIONS, ORDERS across any date
        - Used for session initialization

    Queries always used except for reconciliation scan.
    No hot partitions - writes distributed by date.
    """

    def __init__(self, table_name, region_name=None):
        self.table = boto3.resource("dynamodb", region_name=region_name).Table(table_name)
        self._today = datetime.now(timezone.utc).date().isoformat()

    def _get_today(self):
        """Get current date for PK."""
        return datetime.now(timezone.utc).date().isoformat()

    def _query_gsi(self, gsi_name, pk, sk_prefix=None, limit=None, reverse=False):
        """Query using GSI to retrieve active entities across dates."""
        kwargs = {
            "IndexName": gsi_name,
            "KeyConditionExpression": Key("entity_type").eq(pk),
            "ScanIndexForward": not reverse,
        }
        if limit:
            kwargs["Limit"] = limit
        if sk_prefix:
            kwargs["KeyConditionExpression"] = Key("entity_type").eq(pk) & Key("entity_id").begins_with(sk_prefix)

        response = self.table.query(**kwargs)
        return [_from_dynamo(item) for item in response.get("Items", [])]

    def _query_table(self, pk, sk_prefix=None, limit=None, reverse=False):
        """Query main table (partition + sort key)."""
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

    def get_account(self):
        """Get singleton account record (always in TODAY partition)."""
        item = self.table.get_item(Key={"pk": "TODAY", "sk": "ACCOUNT#SUMMARY"}).get("Item")
        return _from_dynamo(item) if item else None

    def save_account(self, account):
        """Save account summary to TODAY partition."""
        item = dict(account)
        item.update({
            "pk": "TODAY",
            "sk": "ACCOUNT#SUMMARY",
            "entity_type": "ACCOUNT",
            "entity_id": "SUMMARY",
        })
        self.table.put_item(Item=_to_dynamo(item))

    def get_positions(self):
        """Query all active positions using GSI (entity_type=POSITION)."""
        items = self._query_gsi("EntityTypeIndex", "POSITION")
        return {item["symbol"]: item for item in items}

    def save_position(self, symbol, position):
        """Save equity position to TODAY partition."""
        item = dict(position)
        item.update({
            "pk": "TODAY",
            "sk": f"POSITION#{symbol}",
            "entity_type": "POSITION",
            "entity_id": symbol,
            "symbol": symbol,
        })
        self.table.put_item(Item=_to_dynamo(item))

    def delete_position(self, symbol):
        """Delete closed position."""
        self.table.delete_item(Key={"pk": "TODAY", "sk": f"POSITION#{symbol}"})

    def get_option_positions(self):
        """Query all active option positions using GSI."""
        items = self._query_gsi("EntityTypeIndex", "OPTION_POSITION")
        return {item["position_id"]: item for item in items}

    def save_option_position(self, position):
        """Save option position to TODAY partition."""
        item = dict(position)
        item.update({
            "pk": "TODAY",
            "sk": f"OPTION_POSITION#{position['position_id']}",
            "entity_type": "OPTION_POSITION",
            "entity_id": position["position_id"],
            "position_id": position["position_id"],
        })
        self.table.put_item(Item=_to_dynamo(item))

    def delete_option_position(self, position_id):
        """Delete closed option position."""
        self.table.delete_item(Key={"pk": "TODAY", "sk": f"OPTION_POSITION#{position_id}"})

    def get_orders(self):
        """Query all active orders using GSI."""
        items = self._query_gsi("EntityTypeIndex", "ORDER")
        return {item["order_id"]: item for item in items}

    def save_order(self, order):
        """Save order to TODAY partition."""
        item = dict(order)
        item.update({
            "pk": "TODAY",
            "sk": f"ORDER#{order['order_id']}",
            "entity_type": "ORDER",
            "entity_id": order["order_id"],
            "order_id": order["order_id"],
        })
        self.table.put_item(Item=_to_dynamo(item))

    def delete_order(self, order_id):
        """Delete completed order."""
        self.table.delete_item(Key={"pk": "TODAY", "sk": f"ORDER#{order_id}"})

    def add_trade(self, trade):
        """Add trade record to date partition."""
        trade_id = trade.get("trade_id") or uuid.uuid4().hex
        timestamp = trade.get("timestamp") or datetime.now(timezone.utc).isoformat()
        date_part = timestamp[:10]  # YYYY-MM-DD
        time_part = timestamp[11:19]  # HH:MM:SS

        item = dict(trade)
        item.update({
            "pk": date_part,  # Partition by date - distributes load
            "sk": f"TRADE#{time_part}#{trade_id}",  # Sort by time, then ID
            "entity_type": "TRADE",
            "entity_id": trade_id,
            "trade_id": trade_id,
            "timestamp": timestamp,
        })
        self.table.put_item(Item=_to_dynamo(item))
        return trade_id

    def add_equity_snapshot(self, snapshot):
        """Add equity snapshot to date partition."""
        timestamp = snapshot.get("timestamp") or datetime.now(timezone.utc).isoformat()
        date_part = timestamp[:10]  # YYYY-MM-DD
        time_part = timestamp[11:19]  # HH:MM:SS

        item = dict(snapshot)
        item.update({
            "pk": date_part,  # Partition by date
            "sk": f"EQUITY#{time_part}",  # Sort by time
            "entity_type": "EQUITY",
            "entity_id": time_part,
            "timestamp": timestamp,
        })
        self.table.put_item(Item=_to_dynamo(item))

    def get_recent_trades(self, limit=20):
        """Query recent trades from today (most recent first)."""
        return self._query_table("TODAY", sk_prefix="TRADE#", limit=limit, reverse=True)

    def get_trades_by_date(self, date_str, limit=100):
        """Query trades for specific date (YYYY-MM-DD)."""
        return self._query_table(date_str, sk_prefix="TRADE#", limit=limit, reverse=True)

    def get_recent_equity_snapshots(self, limit=20):
        """Query recent equity snapshots from today."""
        return self._query_table("TODAY", sk_prefix="EQUITY#", limit=limit, reverse=True)

    def get_equity_snapshots_by_date(self, date_str, limit=100):
        """Query equity snapshots for specific date."""
        return self._query_table(date_str, sk_prefix="EQUITY#", limit=limit, reverse=True)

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
            entity_type = item.get("entity_type")
            if entity_type in reconciliation:
                reconciliation[entity_type].append(item)

        return reconciliation