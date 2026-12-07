-- 1. Dimensión Película
CREATE TABLE IF NOT EXISTS dim_movie (
    movie_sk SERIAL PRIMARY KEY,
    imdb_id VARCHAR(20) UNIQUE NOT NULL,
    movielens_id INT,
    title VARCHAR(500) NOT NULL,
    release_year INT,
    runtime_minutes INT
);

-- 2. Dimensión Género
CREATE TABLE IF NOT EXISTS dim_genre (
    genre_sk SERIAL PRIMARY KEY,
    genre_name VARCHAR(100) UNIQUE NOT NULL
);

-- 3. Dimensión Persona (Actores / Directores)
CREATE TABLE IF NOT EXISTS dim_person (
    person_sk SERIAL PRIMARY KEY,
    imdb_person_id VARCHAR(20) UNIQUE NOT NULL,
    full_name VARCHAR(255) NOT NULL,
    birth_year INT,
    primary_profession VARCHAR(100)
);

-- 4. Tabla de Hechos Central (Métricas de Películas)
CREATE TABLE IF NOT EXISTS fact_movie_metrics (
    fact_id SERIAL PRIMARY KEY,
    movie_sk INT REFERENCES dim_movie(movie_sk),
    primary_genre_sk INT REFERENCES dim_genre(genre_sk),
    lead_person_sk INT REFERENCES dim_person(person_sk),
    imdb_rating NUMERIC(3, 1),
    imdb_votes INT,
    movielens_avg_rating NUMERIC(3, 2),
    movielens_rating_count INT
);
