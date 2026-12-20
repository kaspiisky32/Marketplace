from fastapi import APIRouter, HTTPException, status

from app import movie_database
from app.schemas.movie import MovieCreate, MovieRead, MovieUpdate


router = APIRouter(prefix="/movies", tags=["Фильмы"])


@router.get("/", response_model=list[MovieRead])
def list_movies():
    return list(movie_database.movies_db.values())


@router.post(
    "/",
    response_model=MovieRead,
    status_code=status.HTTP_201_CREATED,
)
def create_movie(movie: MovieCreate):
    movie_id = movie_database.next_movie_id
    created = MovieRead(id=movie_id, **movie.model_dump())
    movie_database.movies_db[movie_id] = created
    movie_database.next_movie_id += 1
    return created


@router.get("/{movie_id}", response_model=MovieRead)
def get_movie(movie_id: int):
    movie = movie_database.movies_db.get(movie_id)
    if movie is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Фильм не найден",
        )
    return movie


@router.put("/{movie_id}", response_model=MovieRead)
def replace_movie(movie_id: int, movie: MovieCreate):
    if movie_id not in movie_database.movies_db:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Фильм не найден",
        )
    updated = MovieRead(id=movie_id, **movie.model_dump())
    movie_database.movies_db[movie_id] = updated
    return updated


@router.patch("/{movie_id}", response_model=MovieRead)
def update_movie(movie_id: int, patch: MovieUpdate):
    stored = movie_database.movies_db.get(movie_id)
    if stored is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Фильм не найден",
        )
    changes = patch.model_dump(exclude_unset=True)
    updated = MovieRead.model_validate(
        stored.model_dump() | changes
    )
    movie_database.movies_db[movie_id] = updated
    return updated


@router.delete(
    "/{movie_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_movie(movie_id: int):
    if movie_id not in movie_database.movies_db:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Фильм не найден",
        )
    del movie_database.movies_db[movie_id]
