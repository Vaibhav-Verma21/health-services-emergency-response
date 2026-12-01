import json
from channels.generic.websocket import AsyncWebsocketConsumer
from django.conf import settings


class QueueConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        institution_id = getattr(settings, "DEFAULT_INSTITUTION_ID", "campus-main")
        self.group_name = f"opd_queue_{institution_id}"
        await self.channel_layer.group_add(self.group_name, self.channel_name)
        await self.accept()

    async def disconnect(self, close_code):
        await self.channel_layer.group_discard(self.group_name, self.channel_name)

    async def queue_update(self, event):
        await self.send(
            text_data=json.dumps(
                {
                    "tokens": event["tokens"],
                    "updated_at": event["updated_at"],
                }
            )
        )
