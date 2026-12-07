from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.modules.mobile.database import get_db
from app.modules.mobile.models import Favourite, Product, User
from app.modules.mobile.security import current_user
router = APIRouter(prefix='/favourites', tags=['Favourites'])

@router.get('')
def list_favourites(user: User=Depends(current_user), db: Session=Depends(get_db)):
    rows = db.query(Favourite).filter(Favourite.user_id == user.id).all()
    return {'items': [{'product_id': r.product_id} for r in rows]}

@router.post('/{product_id}')
def add_favourite(product_id: str, user: User=Depends(current_user), db: Session=Depends(get_db)):
    if not db.get(Product, product_id):
        raise HTTPException(404, 'Product not found')
    row = db.query(Favourite).filter_by(user_id=user.id, product_id=product_id).first()
    if not row:
        db.add(Favourite(user_id=user.id, product_id=product_id))
        db.commit()
    return {'success': True, 'product_id': product_id}

@router.delete('/{product_id}')
def remove_favourite(product_id: str, user: User=Depends(current_user), db: Session=Depends(get_db)):
    db.query(Favourite).filter_by(user_id=user.id, product_id=product_id).delete()
    db.commit()
    return {'success': True, 'product_id': product_id}
