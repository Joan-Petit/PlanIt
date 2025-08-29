from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from sqlalchemy import func
from database import get_db
from models import User, Place, PlaceSeen, Weather, WeatherCode,City, CitySeen
from dependencies import get_current_user
from functions import place_recommender, city_recommender, load_dataframes
from limiter import limiter
from datetime import datetime

router = APIRouter()

@router.get("/recommendations/places")
@limiter.limit("10/minute")
def get_place_recommendations(
    request: Request,
    current_username: str = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    user = db.query(User).filter(User.username == current_username).first()
    if not user:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")

    if user.cluster is None:
        # CAMBIO: fallback por popularidad
        place_scores = (
            db.query(
                Place.place_id,
                Place.name,
                Place.city_id,
                Place.type,
                Place.attributes,
                func.avg(PlaceSeen.rating).label("avg_rating")
            )
            .join(PlaceSeen, Place.place_id == PlaceSeen.place_id)
            .group_by(Place.place_id)
            .order_by(func.avg(PlaceSeen.rating).desc())
            .limit(5)
            .all()
        )
        return [
            {
                "place_id": p.place_id,
                "name": p.name,
                "city_id": p.city_id,
                "type": p.type,
                "attributes": p.attributes,
                "hybrid_score": p.avg_rating
            }
            for p in place_scores
        ]

    # CAMBIO: uso de función factor común
    users_df, places_df, places_seen_df = load_dataframes(db)

    places_df = place_recommender(
        user_id=user.user_id,
        cluster=user.cluster,
        users=users_df,
        places=places_df,
        places_seen=places_seen_df
    ).head(5)

    # CAMBIO: mejora formato JSON de salida
    return places_df.to_dict(orient="records")



@router.get("/recommendations/cities-weather")
@limiter.limit("10/minute")
def get_cities_with_weather(
    request: Request,
    current_username: str = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    user = db.query(User).filter(User.username == current_username).first()
    if not user:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")

    today = datetime.now().strftime("%Y-%m-%d")
    hour = datetime.now().hour

    if user.cluster is None:
        # Obtener las mejores places basadas en rating general
        top_cities = (
            db.query(
                City.city_id,
                City.name,
                func.avg(CitySeen.rating).label("avg_rating")
            )
            .join(CitySeen, City.city_id == CitySeen.city_id)
            .group_by(City.city_id, City.name)
            .order_by(func.avg(CitySeen.rating).desc())
            .limit(5)
            .all()
        )

        # Extraer la lista de city_ids únicos
        recommended_cities_ids = list({city.city_id for city in top_cities})

    else:
        # Usuarios con cluster (recomendaciones personalizadas)
        users_df, places_df, places_seen_df = load_dataframes(db)

        recomendaciones_df = place_recommender(
            user_id=user.user_id,
            users=users_df,
            cluster=user.cluster,
            places=places_df,
            places_seen=places_seen_df
        )

        ciudades_df = city_recommender(recomendaciones_df, top_n=5)

        recommended_cities_ids = ciudades_df['city_id'].tolist()

    weather_data = (
        db.query(
            Weather.city_id,
            City.name.label("city_name"),
            Weather.date,
            Weather.hour,
            Weather.weather_code,
            WeatherCode.description.label("weather_name"),
            Weather.raining_probability
            
        )
        .filter(
            Weather.city_id.in_(recommended_cities_ids),
            Weather.date == today,
            Weather.hour == hour
        )
        .join(WeatherCode, Weather.weather_code == WeatherCode.code)
        .join(City, Weather.city_id == City.city_id)
        .order_by(Weather.city_id, Weather.date, Weather.hour)
        .all()
    )

    result = [
        {
            "city_id": w.city_id,
            "city_name": w.city_name,
            "date": w.date.isoformat(),
            "hour": w.hour,
            "weather_code": w.weather_code,
            "weather_name": w.weather_name,
            "raining_probability": w.raining_probability
        }
        for w in weather_data
    ]

    return result



