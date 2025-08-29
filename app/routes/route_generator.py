from fastapi import APIRouter, Depends, HTTPException, Request, Query
from sqlalchemy.orm import Session
from sqlalchemy import func
from database import get_db
from models import User, Place, PlaceSeen
from dependencies import get_current_user
from functions import store_and_get_routes, get_ruta_optima_por_dia, get_weather_dataframe, predict_attendance_for_place, generate_visit_schedule, asignar_place_id_a_franjas
from limiter import limiter
from datetime import date
import pandas as pd

router = APIRouter()

@router.get("/routes")
@limiter.limit("10/minute")
def route_generator(
    request: Request,
    start_date: date = Query(...),
    end_date: date = Query(...),
    city_id: int = Query(...),
    current_username: str = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    # Validar usuario
    user = db.query(User).filter(User.username == current_username).first()
    if not user:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")

    if user.cluster == None:
        city_places_rating = (
            db.query(
                PlaceSeen.place_id,
                Place.name,
                Place.latitude,
                Place.longitude,
                func.avg(PlaceSeen.rating).label("avg_rating")
            )
            .join(Place, PlaceSeen.place_id == Place.place_id)
            .filter(Place.city_id == city_id)
            .group_by(PlaceSeen.place_id, Place.latitude, Place.longitude)
            .order_by(func.avg(PlaceSeen.rating).desc())
            .all()
        )

    else:
        # Usuarios del mismo cluster
        cluster_users = db.query(User.user_id).filter(User.cluster == user.cluster).all()
        user_ids = [u.user_id for u in cluster_users]

        # Obtener ratings medios por lugar
        city_places_rating = (
            db.query(
                PlaceSeen.place_id,
                Place.name,
                Place.latitude,
                Place.longitude,
                func.avg(PlaceSeen.rating).label("avg_rating")
            )
            .join(Place, PlaceSeen.place_id == Place.place_id)
            .filter(Place.city_id == city_id)
            .filter(PlaceSeen.user_id.in_(user_ids))
            .group_by(PlaceSeen.place_id, Place.latitude, Place.longitude)
            .order_by(func.avg(PlaceSeen.rating).desc())
            .all()
        )

    weather_df = get_weather_dataframe(city_id,start_date,end_date,db)

    all_predictions = []

    for place in city_places_rating:
        try:
            prediction = predict_attendance_for_place(place,weather_df,db)

            if prediction.empty:
                continue

            all_predictions.append(prediction)

        except Exception as e:
            print(f"Error al predecir attendance para place_id {place.place_id}: {e}")

    if all_predictions == []:
        raise HTTPException(status_code=404, detail="No se pudieron generar predicciones de afluencia para estas fechas")

    final_df = pd.concat(all_predictions, ignore_index=True)

    final_df_sorted = final_df.sort_values(
        by=["year", "month", "day_of_month", "hour", "avg_rating"], 
        ascending=[True, True, True, True, False]
    ).reset_index(drop=True)

    filtered_df = asignar_place_id_a_franjas(final_df_sorted)

    visit_places_schedule = generate_visit_schedule(filtered_df)

    # RUTAS desde lugares únicos
    routes = store_and_get_routes(
        nodes=filtered_df[['place_id', 'latitude', 'longitude']],
        db=db,
        mode='foot-walking' # o 'driving-car'
    )

    optimized_routes = get_ruta_optima_por_dia(visit_places_schedule, routes)

    return {
        "start_date": start_date,
        "end_date": end_date,
        "city_id": city_id,
        "routes": optimized_routes
    }
