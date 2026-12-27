"""Verify the worker against real RabbitMQ and PostgreSQL."""
import time
from uuid import uuid4

from telemetry_queue import Consumer, connect_broker, connect_db, declare, publish, queue_names, sample


def receive(channel, queue):
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        delivery, properties, body = channel.basic_get(queue, auto_ack=False)
        if delivery is not None:
            return delivery, properties, body
        time.sleep(0.1)
    raise RuntimeError("Expected an AMQP delivery")


def read_rows(event):
    with connect_db() as db:
        return db.execute(
            """SELECT t.id, d.serial_number, t.altitude_m, t.battery_percent
               FROM telemetry t JOIN drones d ON d.id = t.drone_id
               WHERE t.event_id = %s""",
            (event["event_id"],),
        ).fetchall()


def main():
    queue = f"uav.telemetry.verify.{uuid4().hex}"
    active, dead = queue_names(queue)
    worker = Consumer()
    valid = sample("UAV-001")
    delayed = sample("UAV-002", altitude=23.25, battery=69)
    try:
        with connect_broker() as connection:
            print(f"RabbitMQ {connection._impl.server_properties['version']}", flush=True)
            channel = connection.channel()
            declare(channel, queue)
            channel.confirm_delivery()
            publish(channel, queue, valid)
            delivered = receive(channel, queue)
            assert not delivered[0].redelivered
            worker.handle(channel, *delivered)
        first = read_rows(valid)
        assert len(first) == 1 and first[0][1:] == ("UAV-001", 12.50, 78)
        with connect_broker() as connection:
            channel = connection.channel()
            assert channel.basic_get(queue, auto_ack=False)[0] is None
            print("PASS ACK · row committed and delivery absent after reconnect", flush=True)
            channel.confirm_delivery()
            publish(channel, queue, delayed)
            # Force a real transient PostgreSQL error, SQLSTATE 55P03.
            with connect_db() as blocker:
                blocker.execute("LOCK TABLE telemetry IN ACCESS EXCLUSIVE MODE")
                delivered = receive(channel, queue)
                assert not delivered[0].redelivered
                worker.handle(channel, *delivered)
            assert read_rows(delayed) == []
            delivered = receive(channel, queue)
            assert delivered[0].redelivered
            assert delivered[1].headers["x-delivery-count"] == 1
            worker.handle(channel, *delivered)
            retried = read_rows(delayed)
            assert len(retried) == 1 and retried[0][1:] == ("UAV-002", 23.25, 69)
            print("PASS RETRY · no row on failure, redelivery inserted exactly one row", flush=True)
            publish(channel, queue, valid)
            worker.handle(channel, *receive(channel, queue))
            assert read_rows(valid) == first
        with connect_broker() as connection:
            channel = connection.channel()
            assert channel.basic_get(active, auto_ack=False)[0] is None
            assert channel.basic_get(dead, auto_ack=False)[0] is None
            print("PASS IDEMPOTENCY · replay acknowledged, original row unchanged, count=1", flush=True)
    finally:
        with connect_broker() as connection:
            channel = connection.channel()
            for name in (active, dead):
                channel.queue_delete(name)


if __name__ == "__main__":
    main()
