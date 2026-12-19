from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from azure.identity.aio import DefaultAzureCredential
from azure.storage.blob import ContentSettings
from azure.storage.blob.aio import BlobServiceClient

from hotel_management.core.config import Settings


class BlobStorageNotConfigured(Exception):
    pass


class AzureBlobMediaStorage:
    def __init__(self, settings: Settings, *, container: str | None = None) -> None:
        self._settings = settings
        self._container = container or settings.azure_storage_container

    @asynccontextmanager
    async def _service_client(self) -> AsyncIterator[BlobServiceClient]:
        if self._settings.azure_storage_connection_string:
            service = BlobServiceClient.from_connection_string(
                self._settings.azure_storage_connection_string
            )
            try:
                yield service
            finally:
                await service.close()
            return

        if not self._settings.azure_storage_account_url:
            raise BlobStorageNotConfigured
        credential = DefaultAzureCredential()
        service = BlobServiceClient(
            account_url=self._settings.azure_storage_account_url,
            credential=credential,
        )
        try:
            yield service
        finally:
            try:
                await service.close()
            finally:
                await credential.close()

    async def upload(self, blob_key: str, data: bytes, media_type: str) -> None:
        async with self._service_client() as service:
            blob = service.get_blob_client(
                container=self._container,
                blob=blob_key,
            )
            await blob.upload_blob(
                data,
                overwrite=False,
                content_settings=ContentSettings(content_type=media_type),
            )

    async def download(self, blob_key: str) -> bytes:
        async with self._service_client() as service:
            blob = service.get_blob_client(
                container=self._container,
                blob=blob_key,
            )
            downloader = await blob.download_blob()
            return await downloader.readall()

    async def delete(self, blob_key: str) -> None:
        async with self._service_client() as service:
            blob = service.get_blob_client(container=self._container, blob=blob_key)
            await blob.delete_blob(delete_snapshots="include")
