import pandas as pd
import joblib
import numpy as np
from datetime import datetime
import sys
from pathlib import Path

# Asegurar que se puede importar main/
ROOT_DIR = Path(__file__).resolve().parents[1]
sys.path.append(str(ROOT_DIR))

def predict_city_attendance(city_id:int, start_date:datetime, end_date:datetime):

    engine = database_connection()

    with engine.begin() as conn:
        weather_df = pd.read_sql_query("""
            SELECT date, hour, weather_code, raining
            FROM weather
            WHERE (date BETWEEN %s AND %s)
            AND city_id = %s""",
            conn,
            params=(start_date, end_date, city_id,)
        )
    
    for _, row in   weather_df.iterrows():
        model_path = f"Models/{city_id}_attendance_model.pkl"
        model = joblib.load(model_path)


def predict_place_attendance(city_id: int, place_id: int, start_date: datetime, end_date: datetime):
    engine = database_connection()

    model_path = f"AttendancePrediction/Models/{place_id}_attendance_model.pkl"
    model = joblib.load(model_path)

    with engine.begin() as conn:
        weather_df = pd.read_sql_query("""
            SELECT date, hour, weather_code, raining
            FROM weather
            WHERE (date BETWEEN %s AND %s)
              AND city_id = %s
            ORDER BY date, hour
        """, conn, params=(start_date.date(), end_date.date(), city_id,))

    # Procesamiento temporal
    weather_df['date'] = pd.to_datetime(weather_df['date'])
    weather_df['year'] = weather_df['date'].dt.year
    weather_df['month'] = weather_df['date'].dt.month
    weather_df['day_of_month'] = weather_df['date'].dt.day
    weather_df['weekday'] = weather_df['date'].dt.weekday
    weather_df['is_weekend'] = weather_df['weekday'].isin([5, 6])

    weather_df.insert(0, 'place_id', place_id)

    # Cargar lista de features usada para entrenar
    with engine.begin() as conn:
        features_str = pd.read_sql("""
            SELECT features FROM models_guide WHERE place_id = %s AND model_type = 'attendance'
        """, conn, params=(place_id,)).iloc[0]['features']
    features = features_str.split(',')

    # Asegurar columnas correctas
    X_input = weather_df[features]

    # Predecir en batch
    weather_df['attendance'] = model.predict(X_input)
    weather_df['attendance'] = np.clip(weather_df['attendance'],0,None)
    weather_df['attendance'] = weather_df['attendance'].astype(int)

    # Preparar salida
    predictions = weather_df[['year', 'month', 'day_of_month', 'hour', 'attendance']].copy()
    predictions.columns = ['year', 'month', 'day', 'hour', 'attendance']
    predictions['place_id'] = place_id
    predictions = predictions[['place_id', 'year', 'month', 'day', 'hour', 'attendance']]

    return predictions

def clean_attendance_predictions(predictions:pd.DataFrame):
    # Eliminar registros donde attendance sea 0
    predictions = predictions[predictions['attendance'] != 0]

    # Agrupar por año, mes, dia y hora
    grouped = predictions.groupby(['year', 'month', 'day', 'hour'])['attendance'].sum().reset_index()

    # Hora con el minimo attendance por dia
    min_by_day = grouped.loc[grouped.groupby(['year', 'month', 'day'])['attendance'].idxmin()]

    return min_by_day


# USO
if __name__ == '__main__':
    start_date = datetime(2024, 7, 12)
    end_date = datetime(2024, 7, 13)

    predictions = predict_place_attendance(
        city_id=5,
        place_id=38,
        start_date=start_date,
        end_date=end_date
    )

    predictions.to_csv("AttendancePrediction/attendance_predictions.csv", index=False)
    print("Predicciones guardadas.")

    min_attendance = clean_attendance_predictions(predictions)
    min_attendance.to_csv("AttendancePrediction/min_attendance.csv", index=False)
