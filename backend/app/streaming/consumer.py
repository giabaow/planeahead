import json
from aiokafka import AIOKafkaConsumer
from app.streaming.kafka_config import KAFKA_BOOTSTRAP_SERVERS, TOPIC_AIRCRAFT_POSITIONS
from app.core.logging import log

_last_ground_status: dict[str, bool] = {}  # icao24 -> on_ground, luu tam trong memory


async def consume_aircraft_positions():
    """Doc lien tuc tu Kafka, phat hien khi may bay DOI trang thai
    (vd tu dang bay sang da ha canh) — day la loai su kien dang de
    kich hoat kiem tra, khong phai kiem tra moi may bay moi lan poll."""
    consumer = AIOKafkaConsumer(
        TOPIC_AIRCRAFT_POSITIONS,
        bootstrap_servers=KAFKA_BOOTSTRAP_SERVERS,
        value_deserializer=lambda v: json.loads(v.decode("utf-8")),
    )
    await consumer.start()
    try:
        async for msg in consumer:
            state = msg.value
            icao24 = state["icao24"]
            on_ground = state["on_ground"]

            previous = _last_ground_status.get(icao24)
            if previous is not None and previous != on_ground:
                log.info("aircraft_status_changed", icao24=icao24, now_on_ground=on_ground)
                # TODO: trigger pipeline_graph.ainvoke(...) o day khi can

            _last_ground_status[icao24] = on_ground
    finally:
        await consumer.stop()