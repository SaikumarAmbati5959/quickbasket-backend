from difflib import SequenceMatcher
from typing import Literal, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from app.modules.mobile.database import get_db
from app.modules.mobile.helpers import get_product_pricing, serialize_product_card
from app.modules.mobile.models import Category, Product, SearchQueryLog, Store, User
from app.modules.mobile.security import current_user

router = APIRouter(prefix="/search", tags=["Search"])


@router.get("/suggestions")
def search_suggestions(
    q: Optional[str] = Query(default=None),
    store_id: Optional[str] = Query(default=None),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    trending_rows = (
        db.query(Product.name)
        .filter(Product.is_active == True)
        .order_by(Product.popularity_score.desc())
        .limit(6)
        .all()
    )
    trending = [r[0].lower() for r in trending_rows]

    suggestions = []
    if q and q.strip():
        q_clean = q.strip()
        matched_prods = (
            db.query(Product)
            .filter(Product.is_active == True, Product.name.ilike(f"%{q_clean}%"))
            .order_by(Product.popularity_score.desc())
            .limit(8)
            .all()
        )
        for p in matched_prods:
            suggestions.append(
                {
                    "text": p.name,
                    "type": "PRODUCT",
                    "product_id": p.id,
                }
            )
            if len(suggestions) >= 8:
                break

    return {
        "success": True,
        "suggestions": suggestions[:8],
        "trending": trending,
    }


@router.get("")
def search_products_v2(
    q: str = Query(..., min_length=1, max_length=100),
    store_id: str = Query(...),
    category_id: Optional[str] = Query(default=None),
    sort: Optional[Literal["RELEVANCE", "PRICE_LOW", "PRICE_HIGH"]] = Query(default="RELEVANCE"),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    store = db.get(Store, store_id)
    if not store or not store.is_active:
        raise HTTPException(404, "Store not found")

    q_lower = q.strip().lower()
    base_q = db.query(Product).filter(Product.is_active == True)
    if category_id:
        base_q = base_q.filter(Product.category_id == category_id)
    all_prods = base_q.all()

    exact_matches = []
    meta_matches = []
    synonym_matches = []
    fuzzy_matches = []

    cat_names = {c.id: c.name.lower() for c in db.query(Category).all()}

    for p in all_prods:
        name_l = p.name.lower()
        brand_l = (p.brand or "").lower()
        kw_l = (p.keywords or "").lower()
        syn_l = (p.synonyms or "").lower()
        cat_l = cat_names.get(p.category_id, "")

        if q_lower in name_l:
            exact_matches.append(p)
        elif q_lower in brand_l or q_lower in cat_l or q_lower in kw_l:
            meta_matches.append(p)
        elif q_lower in syn_l:
            synonym_matches.append(p)
        else:
            ratio = SequenceMatcher(None, q_lower, name_l).ratio()
            if ratio >= 0.55:
                fuzzy_matches.append(p)

    matched = exact_matches + meta_matches + synonym_matches + fuzzy_matches
    if matched:
        result_type = "EXACT"
    else:
        related = []
        if category_id:
            related = (
                db.query(Product)
                .filter(Product.is_active == True, Product.category_id == category_id)
                .limit(limit)
                .all()
            )
        if related:
            matched = related
            result_type = "RELATED"
        else:
            matched = (
                db.query(Product)
                .filter(Product.is_active == True)
                .order_by(Product.popularity_score.desc())
                .limit(limit)
                .all()
            )
            result_type = "POPULAR"

    if sort == "PRICE_LOW":
        matched.sort(key=lambda p: (get_product_pricing(db, p, store_id) or {}).get("price", 0))
    elif sort == "PRICE_HIGH":
        matched.sort(key=lambda p: (get_product_pricing(db, p, store_id) or {}).get("price", 0), reverse=True)

    total = len(matched)
    start = (page - 1) * limit
    page_items = matched[start : start + limit]
    products_out = [c for p in page_items if (c := serialize_product_card(db, p, store_id))]

    db.add(
        SearchQueryLog(
            user_id=user.id,
            store_id=store_id,
            query=q.strip()[:100],
            result_type=result_type,
            result_count=total,
        )
    )
    db.commit()

    return {
        "success": True,
        "result_type": result_type,
        "query": q,
        "pagination": {"page": page, "limit": limit, "total": total},
        "products": products_out,
    }
