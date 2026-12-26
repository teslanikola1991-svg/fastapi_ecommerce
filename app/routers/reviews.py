from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, update, func
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.products import Product as ProductModel
from app.models.reviews import Review as ReviewModel
from app.schemas import Review as ReviewSchema, ReviewCreate
from app.db_depends import get_db, get_async_db
from app.models.users import User as UserModel
from app.auth import get_current_seller, get_current_buyer
from app.auth import get_current_user

router = APIRouter(
    prefix="/reviews",
    tags=["reviews"],
)
async def update_product_rating(db: AsyncSession, product_id: int):
    result = await db.execute(
        select(func.avg(ReviewModel.grade)).where(
            ReviewModel.product_id == product_id,
            ReviewModel.is_active == True
        )
    )
    avg_rating = result.scalar() or 0.0
    product = await db.get(ProductModel, product_id)
    product.rating = avg_rating
    await db.commit()


@router.get("/", response_model=list[ReviewSchema])
async def get_all_reviews(db: AsyncSession = Depends(get_async_db)):
    """
     Получение всех отзывов
    """
    reviews = await db.scalars(select(ReviewModel).where(ReviewModel.is_active == True))
    return reviews.all()


@router.get("/{product_id}/reviews", response_model=list[ReviewSchema])
async def get_review(product_id: int,  db: AsyncSession = Depends(get_async_db)):
    """
    Получение отзывов о конкретном товаре
    """
    product = await db.scalar(select(ProductModel).where(ProductModel.id == product_id,
                                                         ProductModel.is_active == True))
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found or inactive")
    reviews = await db.scalars(select(ReviewModel).where(ReviewModel.product_id == product_id,
                                                         ReviewModel.is_active == True))
    return reviews.all()


@router.post("/", response_model=ReviewSchema, status_code=status.HTTP_201_CREATED)
async def create_review(review: ReviewCreate, db: AsyncSession = Depends(get_async_db),
                        current_user: UserModel = Depends(get_current_user),
                        current_buyer: UserModel = Depends(get_current_buyer)):
    # Проверка, что товар существует и активен
    product = await db.scalar(select(ProductModel).where(
        ProductModel.id == review.product_id,
        ProductModel.is_active == True))
    if not product:
        raise HTTPException(status_code=400, detail="Product not found or inactive")
    if review.grade < 1 or review.grade > 5:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Grade must be between 1 and 5"
        )

    db_review = ReviewModel(**review.model_dump(), user_id=current_user.id)
    db.add(db_review)
    await db.commit()
    return db_review

@router.delete("/reviews/{review_id}")
async def delete_review(review_id: int, db: AsyncSession = Depends(get_async_db),
                        current_user: UserModel = Depends(get_current_user)):
    review = await db.scalar(select(ReviewModel).where(
        ReviewModel.id == review_id,
        ReviewModel.is_active == True
    ))
    if not review:
        raise HTTPException(status_code=404, detail="Review not found or already inactive")
    if review.user_id != current_user.id and current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only delete your own reviews or must be an admin"
        )
    await db.execute(
        update(ReviewModel)
        .where(ReviewModel.id == review_id)
        .values(is_active=False)
    )
    await db.commit()

    # Пересчёт среднего рейтинга товара
    await update_product_rating(review.product_id, db)

    return {"message": "Review deleted"}



