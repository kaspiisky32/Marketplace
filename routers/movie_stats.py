from fastapi import APIRouter

from app.movie_database import movies_db


router = APIRouter(prefix="/stats", tags=["Статистика фильмов"])


@router.get("/movies")
def get_movie_summary():
    total = len(movies_db)
    average_rating = (
        sum(movie.rating for movie in movies_db.values()) / total
        if total
        else 0
    )
    return {"total": total, "average_rating": average_rating}
