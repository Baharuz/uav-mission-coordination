"""Publish and consume telemetry events over AMQP."""
import argparse
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import json
import os
import time
from uuid import UUID, uuid4

import pika
import psycopg

DEFAULT_QUEUE = "uav.telemetry.v1"
MAX_RETRIES = 3
TRANSIENT_STATES = {"40001", "40P01", "55P03"}

INSERT_SAMPLE = """
INSERT INTO telemetry (event_id, drone_id, recorded_at, latitude, longitude, altitude_m, battery_percent)
SELECT %(event_id)s, id, %(recorded_at)s, %(latitude)s, %(longitude)s, %(altitude_m)s, %(battery_percent)s
FROM drones WHERE serial_number = %(serial_number)s
ON CONFLICT (event_id) DO NOTHING
RETURNING id
"""


def connect_db():
    dsn = os.getenv("DATABASE_URL")
    options = {"connect_timeout": 5, "options": "-c lock_timeout=500 -c statement_timeout=5000"}
    if dsn:
        return psycopg.connect(dsn, **options)
    return psycopg.connect(host=os.getenv("POSTGRES_HOST", "127.0.0.1"),
                           dbname=os.getenv("POSTGRES_DB", "uav_missions"),
                           user=os.getenv("POSTGRES_USER", "uav_app"),
                           password=os.getenv("POSTGRES_PASSWORD"), **options)


def connect_broker():
    credentials = pika.PlainCredentials(os.getenv("RABBITMQ_USER", "guest"),
                                        os.getenv("RABBITMQ_PASSWORD", "guest"))
    return pika.BlockingConnection(pika.ConnectionParameters(
        host=os.getenv("RABBITMQ_HOST", "127.0.0.1"),
        port=int(os.getenv("RABBITMQ_PORT", "5672")),
        virtual_host=os.getenv("RABBITMQ_VHOST", "/"),
        credentials=credentials, heartbeat=30, blocked_connection_timeout=15
    ))


def queue_names(queue):
    return queue, f"{queue}.dead"


def declare(channel, queue):
    active, dead = queue_names(queue)
    channel.queue_declare(queue=dead, durable=True)
    channel.queue_declare(queue=active, durable=True, arguments={
        "x-queue-type": "quorum",
        "x-delivery-limit": MAX_RETRIES,
        "x-dead-letter-exchange": "",
        "x-dead-letter-routing-key": dead,
    })


def decimal_field(event, key, minimum, maximum, optional=False):
    value = event.get(key)
    if optional and value is None:
        return None
    try:
        number = Decimal(str(value))
    except InvalidOperation as error:
        raise ValueError(f"invalid {key}") from error
    if not number.is_finite() or not minimum <= number <= maximum:
        raise ValueError(f"out-of-range {key}")
    return number


def decode(data, message_id):
    if len(data) > 16384:
        raise ValueError("event exceeds size limit")
    event = json.loads(data)
    if not isinstance(event, dict) or type(event.get("schema_version")) is not int or event["schema_version"] != 1:
        raise ValueError("unsupported telemetry event schema")
    event_id = UUID(event["event_id"])
    if str(event_id) != message_id:
        raise ValueError("AMQP message_id and event_id differ")
    serial = event["serial_number"]
    battery = event["battery_percent"]
    stamp = datetime.fromisoformat(event["recorded_at"])
    if not isinstance(serial, str) or not serial.strip() or len(serial) > 128:
        raise ValueError("invalid serial_number")
    if type(battery) is not int or not 0 <= battery <= 100:
        raise ValueError("invalid battery_percent")
    if stamp.utcoffset() is None:
        raise ValueError("recorded_at requires a timezone")
    return {
        "event_id": event_id, "serial_number": serial, "recorded_at": stamp,
        "battery_percent": battery,
        "latitude": decimal_field(event, "latitude", -90, 90, optional=True),
        "longitude": decimal_field(event, "longitude", -180, 180, optional=True),
        "altitude_m": decimal_field(event, "altitude_m", 0, Decimal("999999.99")),
    }


def publish(channel, queue, event):
    data = json.dumps(event, allow_nan=False).encode("utf-8")
    decode(data, event["event_id"])
    channel.basic_publish(
        exchange="", routing_key=queue, body=data, mandatory=True,
        properties=pika.BasicProperties(content_type="application/json", delivery_mode=2,
                                        message_id=event["event_id"], type="telemetry.v1"),
    )
    print(f"PUBLISH_CONFIRMED event_id={event['event_id']}", flush=True)


def persist(event):
    with connect_db() as connection:
        cursor = connection.execute(INSERT_SAMPLE, event)
        inserted = cursor.fetchone()
        if inserted is None:
            if connection.execute("SELECT 1 FROM telemetry WHERE event_id = %s",
                                  (event["event_id"],)).fetchone() is None:
                raise ValueError("unknown drone serial_number")
    return "INSERT_COMMITTED" if inserted is not None else "DUPLICATE_IGNORED"


class Consumer:
    def handle(self, channel, delivery, properties, body):
        tag = delivery.delivery_tag
        event_id = properties.message_id
        attempt = (properties.headers or {}).get("x-delivery-count", 0)
        try:
            result = persist(decode(body, event_id))
        except psycopg.Error as error:
            retry = (error.sqlstate in TRANSIENT_STATES or
                     isinstance(error, psycopg.OperationalError) and error.sqlstate is None)
            if retry and attempt < MAX_RETRIES:
                time.sleep(0.2)
                channel.basic_nack(delivery_tag=tag, requeue=True)
                print(f"NACK_RETRY event_id={event_id} attempt={attempt + 1} sqlstate={error.sqlstate}", flush=True)
                return
            channel.basic_nack(delivery_tag=tag, requeue=False)
            print(f"NACK_DEAD_LETTER event_id={event_id} sqlstate={error.sqlstate}", flush=True)
            return
        except (ValueError, TypeError, KeyError, AttributeError):
            channel.basic_nack(delivery_tag=tag, requeue=False)
            print(f"NACK_DEAD_LETTER event_id={event_id} invalid_event", flush=True)
            return

        print(f"{result} event_id={event_id} attempt={attempt + 1} redelivered={delivery.redelivered}", flush=True)
        channel.basic_ack(delivery_tag=tag)
        print(f"ACK event_id={event_id} attempt={attempt + 1}", flush=True)


def sample(serial_number, event_id=None, altitude=12.50, battery=78):
    return {
        "schema_version": 1, "event_id": str(event_id or uuid4()), "serial_number": serial_number,
        "recorded_at": datetime.now(timezone.utc).isoformat(),
        "altitude_m": altitude, "battery_percent": battery,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("consume")
    producer = commands.add_parser("publish")
    producer.add_argument("--serial", default="UAV-001")
    producer.add_argument("--event-id", type=UUID)
    producer.add_argument("--altitude", type=float, default=12.50)
    producer.add_argument("--battery", type=int, default=78)
    args = parser.parse_args()
    queue = os.getenv("TELEMETRY_QUEUE", DEFAULT_QUEUE)
    with connect_broker() as connection:
        channel = connection.channel()
        declare(channel, queue)
        if args.command == "publish":
            channel.confirm_delivery()
            publish(channel, queue, sample(args.serial, args.event_id, args.altitude, args.battery))
        else:
            channel.basic_qos(prefetch_count=1)
            channel.basic_consume(queue, Consumer().handle, auto_ack=False)
            print(f"Listening on {queue}", flush=True)
            try:
                channel.start_consuming()
            except KeyboardInterrupt:
                channel.stop_consuming()


if __name__ == "__main__":
    main()
