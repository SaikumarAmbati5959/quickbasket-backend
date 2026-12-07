from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from sqlalchemy import or_
from app.modules.mobile.database import get_db
from app.modules.mobile.models import Category, Product, ProductVariant
router = APIRouter(tags=['Catalogue'])

@router.get('/categories')
def categories(db: Session=Depends(get_db)):
    return db.query(Category).filter(Category.is_active == True).all()

def product_payload(p, db):
    variants = db.query(ProductVariant).filter(ProductVariant.product_id == p.id, ProductVariant.is_active == True).all()
    return {'id': p.id, 'name': p.name, 'category_id': p.category_id, 'description': p.description, 'image_url': p.image_url, 'variants': [{'id': v.id, 'sku': v.sku, 'unit': v.unit, 'price': v.price, 'mrp': v.mrp, 'available_quantity': v.stock} for v in variants]}

@router.get('/products/search')
def search_products(search: str=Query(min_length=1), db: Session=Depends(get_db)):
    q = db.query(Product).filter(Product.is_active == True, Product.name.ilike(f'%{search}%')).limit(50).all()
    return {'items': [product_payload(p, db) for p in q]}
