from app.schemas.movie import MovieRead


movies_db: dict[int, MovieRead] = {}
next_movie_id: int = 1
