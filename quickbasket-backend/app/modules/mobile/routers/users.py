from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.modules.mobile.database import get_db
from app.modules.mobile.models import User, Neighbourhood
from app.modules.mobile.schemas import ProfileUpdate, NeighbourhoodSelect
from app.modules.mobile.security import current_user
router = APIRouter(tags=['Customer profile and service areas'])

@router.get('/neighbourhoods')
def list_neighbourhoods(db: Session=Depends(get_db)):
    return db.query(Neighbourhood).filter(Neighbourhood.is_active == True, Neighbourhood.is_serviceable == True).all()

@router.put('/users/me/neighbourhood')
def select_neighbourhood(body: NeighbourhoodSelect, user: User=Depends(current_user), db: Session=Depends(get_db)):
    area = db.get(Neighbourhood, body.neighbourhood_id)
    if not area or not area.is_active or (not area.is_serviceable):
        raise HTTPException(404, 'Service area not found')
    user.selected_neighbourhood_id = area.id
    db.commit()
    return {'success': True, 'neighbourhood_id': area.id, 'name': area.name}
