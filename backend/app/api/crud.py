from typing import TypeVar

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, SQLModel, select

from app.core.database import get_session

ModelT = TypeVar("ModelT", bound=SQLModel)


def build_crud_router(model: type[ModelT], prefix: str, tags: list[str]) -> APIRouter:
    router = APIRouter(prefix=prefix, tags=tags)

    @router.get("", response_model=list[model])  # type: ignore[valid-type]
    def list_items(session: Session = Depends(get_session)):
        return session.exec(select(model).order_by(model.id.desc())).all()  # type: ignore[attr-defined]

    @router.post("", response_model=model)  # type: ignore[valid-type]
    def create_item(payload: model, session: Session = Depends(get_session)):  # type: ignore[valid-type]
        session.add(payload)
        session.commit()
        session.refresh(payload)
        return payload

    @router.get("/{item_id}", response_model=model)  # type: ignore[valid-type]
    def get_item(item_id: int, session: Session = Depends(get_session)):
        item = session.get(model, item_id)
        if not item:
            raise HTTPException(status_code=404, detail="Item not found")
        return item

    @router.put("/{item_id}", response_model=model)  # type: ignore[valid-type]
    def update_item(
        item_id: int,
        payload: model,  # type: ignore[valid-type]
        session: Session = Depends(get_session),
    ):
        item = session.get(model, item_id)
        if not item:
            raise HTTPException(status_code=404, detail="Item not found")
        data = payload.model_dump(exclude_unset=True, exclude={"id"})
        for key, value in data.items():
            setattr(item, key, value)
        session.add(item)
        session.commit()
        session.refresh(item)
        return item

    @router.delete("/{item_id}")
    def delete_item(item_id: int, session: Session = Depends(get_session)):
        item = session.get(model, item_id)
        if not item:
            raise HTTPException(status_code=404, detail="Item not found")
        session.delete(item)
        session.commit()
        return {"message": "Deleted"}

    return router
