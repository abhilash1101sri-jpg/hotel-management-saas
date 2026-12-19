import asyncio
import logging

from hotel_management.db.session import get_worker_engine, get_worker_session_factory
from hotel_management.services.background_tasks import process_background_tasks


async def main() -> None:
    logging.basicConfig(level=logging.INFO)
    try:
        reports, notifications = await process_background_tasks(
            session_factory=get_worker_session_factory()
        )
        print(f"Processed {reports} report export(s) and {notifications} notification(s).")
    finally:
        await get_worker_engine().dispose()


if __name__ == "__main__":
    asyncio.run(main())
