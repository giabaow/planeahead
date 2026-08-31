import json
from aiokafka import AIOKafkaProducer
from app.streaming.kafka_config import KAFKA_BOOTSTRAP_SERVERS, TOPIC_AIRCRAFT_POSITIONS
from app.services.opensky_client import get_live_states
from app.core.logging import log


async def stream_aircraft_positions(min_lat, max_lat, min_lon, max_lon):
    """Lay vi tri may bay tu OpenSky, day tung cai vao Kafka topic.
    Consumer o phia ben kia se doc va quyet dinh co can chay kiem tra khong."""
    producer = AIOKafkaProducer(
        bootstrap_servers=KAFKA_BOOTSTRAP_SERVERS,
        value_serializer=lambda v: json.dumps(v).encode("utf-8"),
    )
    await producer.start()
    try:
        states = await get_live_states(min_lat, max_lat, min_lon, max_lon)
        for state in states:
            await producer.send(TOPIC_AIRCRAFT_POSITIONS, value=state)
        log.info("kafka_produced", count=len(states))
    finally:
        await producer.stop()