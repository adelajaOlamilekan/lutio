import json
from aio_pika import Message, connect_robust, RobustChannel, RobustConnection, IncomingMessage
from app.core.config import settings
import uuid
import asyncio

from typing import Optional, Callable,  Awaitable

async def _enable_publisher_confirms(channel) -> None:
    # aio-pika versions differ:
    # - some have channel.confirm_select()
    # - some have channel.publisher_confirms() (async)
    # - some expose channel.publisher_confirms as a bool property
    if hasattr(channel, "confirm_select") and callable(getattr(channel, "confirm_select")):
        await channel.confirm_select()
        return

    if hasattr(channel, "publisher_confirms"):
        attr = getattr(channel, "publisher_confirms")
        if callable(attr):
            # async method in some versions
            await attr()
            return

class RabbitMQ:

    def __init__(self) -> None:
        self.connection: Optional[RobustConnection] = None
        self.channel: Optional[RobustChannel] = None
        self._queue_name = settings.RABBITMQ_QUEUE_CREATE_CHAMBER

    async def connect(self) -> None:
        # One robust connection reused across requests
        self.connection = await connect_robust(settings.RABBITMQ_URL)

        # One channel (fine for moderate publish volume)
        self.channel = await self.connection.channel()

        await self.channel.set_qos(prefetch_count=1)
        await _enable_publisher_confirms(self.channel)

        await self.channel.declare_queue(self._queue_name, durable=True)

    async def close(self) -> None:
        try:
            if self.channel and not self.channel.is_closed:
                await self.channel.close()
        finally:
            if self.connection and not self.connection.is_closed:
                await self.connection.close()

    async def publish_create_chamber(self, job_id: uuid.UUID) -> None:

        if not self.channel:
            raise RuntimeError("RabbitMQ channel not initialized")

        payload = {"job_id": str(job_id)}

        msg = Message(
                body=json.dumps(payload).encode("utf-8"),
                delivery_mode=2, # persistent
                content_type="application/json",
            )
        
        await self.channel.default_exchange.publish(
            msg,
            routing_key=self._queue_name,
        )
    
    async def consume(
        self,
        handler: Callable[[IncomingMessage], Awaitable[None]],
    ) -> None:
        """
        Start consuming messages using the shared robust connection/channel.
        `handler` must be an async function that accepts aio_pika.IncomingMessage.
        """
        if not self.connection or not self.channel:
            raise RuntimeError("RabbitMQ not connected. Call connect() first.")

        queue = await self.channel.declare_queue(self._queue_name, durable=True)

        async with queue.iterator() as queue_iter:
            async for message in queue_iter:
                # Don't block the consumer loop: each message handled in its own task
                asyncio.create_task(handler(message))

rabbitmq = RabbitMQ()