import joblib
import numpy as np
import pandas as pd
import os
import mysql.connector
from tensorflow.keras.models import load_model
from sqlalchemy import create_engine, text
from datetime import timedelta, datetime


def autoregressive_forecast(model, initial_sequence, steps_ahead):
    predictions = []

    current_seq = initial_sequence.copy()

    for _ in range(steps_ahead):
        # Input shape: (1, 168, N_features)
        input_seq = np.expand_dims(current_seq, axis=0)

        feat_pred, weather_pred, rain_pred = model.predict(input_seq, verbose=0)

        # Guardar la predicción
        predictions.append((feat_pred, np.argmax(weather_pred), rain_pred[0][0]))

        # Desplazar la ventana
        current_seq = np.vstack([current_seq[1:], feat_pred])

    return predictions


if __name__ == "__main__":

    BASE_DIR = os.path.dirname(os.path.abspath(__file__))  # carpeta periodic_code_execute

    STEPS_AHEAD = 24*30

    user = 'root'
    password = '2TheProBro3'
    host = 'localhost'
    database =  'main'

    engine = create_engine(f"mysql+mysqlconnector://{user}:{password}@{host}/{database}")

    with engine.begin() as conn:

        # Consultar ciudades
        cities_df = pd.read_sql_query("SELECT DISTINCT city_id, name FROM cities", conn)
        cities = {row['city_id']:row['name'] for _,row in cities_df.iterrows()}

    for city_id, city_name in cities.items():
        try:
            city_name_cleaned = city_name.lower().replace(" ","")

            model_dir = os.path.join(BASE_DIR, "models", "weather", city_name_cleaned)

            scaler_path = os.path.join(model_dir, "scaler_weather_features.pkl")
            label_encoder_path = os.path.join(model_dir, "label_encoder_weather_code.pkl")
            model_path = os.path.join(model_dir, f"{city_name_cleaned}_weather_forecasting.h5")

            with engine.begin() as conn:
                city_weather_df = pd.read_sql_query(
                    text("SELECT * FROM weather WHERE city_id = :city_id ORDER BY date DESC, hour DESC LIMIT 168"),
                    conn,
                    params={"city_id": city_id}
                )


                weather_model_features_df = pd.read_sql_query(
                    text("SELECT features FROM models_guide WHERE model_type = 'weather' AND city_id = :city_id"),
                    conn,
                    params={"city_id":city_id}
                )
                
                features = weather_model_features_df.iloc[0]['features'].split(",")

            # === Cargar scaler, encoder y modelo ===
            scaler = joblib.load(scaler_path)
            le = joblib.load(label_encoder_path)
            model = load_model(model_path)

            # === Preparar secuencia inicial (últimas 168h) ===
            new_data = city_weather_df[features].iloc[-168:]
            normalized_input = scaler.transform(new_data)

            # === Predecir 168 horas futuras (7 días) ===
            forecast = autoregressive_forecast(model, normalized_input, steps_ahead=STEPS_AHEAD)

            # === Construir DataFrame con desnormalización incluida ===
            normalized_feats = [feat_pred for feat_pred, _, _ in forecast]
            weather_idxs = [code for _, code, _ in forecast]
            raining_probs = [rain for _, _, rain in forecast]

            # Desnormalizar los features predichos
            descaled_feats = scaler.inverse_transform(np.squeeze(normalized_feats))

            # Crear DataFrame
            forecast_df = pd.DataFrame(descaled_feats, columns=features)
            forecast_df["weather_code"] = le.inverse_transform(weather_idxs)
            forecast_df["raining_probability"] = raining_probs
            forecast_df["hour_ahead"] = range(1, len(forecast_df) + 1)

            # CLEAN FORECAST VALUES
            # Establir el minim valor a 0
            for col in ['precipitation', 'rain', 'snowfall']:
                if col in forecast_df.columns:
                    forecast_df[col] = forecast_df[col].clip(lower=0)

            # Arrodonir els % a dos decimals
            for col in ['cloud_cover_mid','cloud_cover_low', 'cloud_cover', 'raining_probability']:
                if col in forecast_df.columns:
                    forecast_df[col] = forecast_df[col].round(3)

            last_row = city_weather_df.iloc[-1]
            last_datetime = datetime.combine(last_row['date'], datetime.min.time()) + timedelta(hours=int(last_row['hour']))

            # Calcular las fechas futuras
            forecast_df["datetime"] = forecast_df["hour_ahead"].apply(lambda h: last_datetime + timedelta(hours=h))

            # Crear columnas a partir de datetime
            forecast_df["date"] = forecast_df["datetime"].dt.date
            forecast_df["year"] = forecast_df["datetime"].dt.year
            forecast_df["month"] = forecast_df["datetime"].dt.month
            forecast_df["day"] = forecast_df["datetime"].dt.day
            forecast_df["hour"] = forecast_df["datetime"].dt.hour
            forecast_df["day_of_week"] = forecast_df["datetime"].dt.weekday
            forecast_df["city_id"] = city_id

            # Elimina datetime si no lo necesitas
            forecast_df.drop(columns=["datetime","hour_ahead"], inplace=True)

            start_datetime = last_datetime + timedelta(hours=1)
            end_datetime = start_datetime + timedelta(hours=STEPS_AHEAD - 1)

            start_date = start_datetime.date()
            start_hour = start_datetime.hour
            end_date = end_datetime.date()
            end_hour = end_datetime.hour

            with engine.begin() as conn:

                conn.execute(
                    text("""
                    DELETE FROM weather
                    WHERE city_id = :city_id
                    AND (
                        (date > :start_date AND date < :end_date)
                        OR (date = :start_date AND hour >= :start_hour)
                        OR (date = :end_date AND hour <= :end_hour)
                    )
                """),

                    {
                        "city_id": city_id,
                        "start_date": start_date,
                        "start_hour": start_hour,
                        "end_date": end_date,
                        "end_hour": end_hour
                    }
                )

            with engine.begin() as conn:

                forecast_df.to_sql("weather",conn,if_exists="append",index=False, method="multi")

        except Exception as e:
            print(e)
            break