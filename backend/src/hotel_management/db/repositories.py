from collections.abc import Mapping
from uuid import UUID

from sqlalchemy import delete, select, update

from hotel_management.db.models import Property, TenantOwnedColumns
from hotel_management.db.tenant import TenantDatabase


class TenantScopeViolation(Exception):
    pass


class TenantScopedRepository[ModelT: TenantOwnedColumns]:
    def __init__(self, database: TenantDatabase, model: type[ModelT]) -> None:
        self._database = database
        self._model = model

    async def get(self, record_id: UUID) -> ModelT | None:
        return await self._database.session.scalar(
            select(self._model).where(
                self._model.id == record_id,
                self._model.tenant_id == self._database.context.tenant_id,
            )
        )

    async def list(self, *, limit: int = 100) -> list[ModelT]:
        if not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500.")

        result = await self._database.session.scalars(
            select(self._model)
            .where(self._model.tenant_id == self._database.context.tenant_id)
            .limit(limit)
        )
        return list(result)

    async def add(self, entity: ModelT) -> ModelT:
        if entity.tenant_id != self._database.context.tenant_id:
            raise TenantScopeViolation("Entity tenant does not match verified tenant context.")

        self._database.session.add(entity)
        await self._database.session.flush()
        return entity

    async def update(self, record_id: UUID, values: Mapping[str, object]) -> bool:
        if "id" in values or "tenant_id" in values:
            raise TenantScopeViolation("Primary and tenant keys cannot be changed.")
        if not values:
            return False

        result = await self._database.session.execute(
            update(self._model)
            .where(
                self._model.id == record_id,
                self._model.tenant_id == self._database.context.tenant_id,
            )
            .values(**values)
        )
        return result.rowcount == 1

    async def delete(self, record_id: UUID) -> bool:
        result = await self._database.session.execute(
            delete(self._model).where(
                self._model.id == record_id,
                self._model.tenant_id == self._database.context.tenant_id,
            )
        )
        return result.rowcount == 1


class PropertyRepository(TenantScopedRepository[Property]):
    def __init__(self, database: TenantDatabase) -> None:
        super().__init__(database, Property)
