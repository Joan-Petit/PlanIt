from sqlalchemy import (
    Column, Integer, String, Float, Date, Time, Boolean, ForeignKey,
    CheckConstraint, UniqueConstraint, DateTime, Double, JSON
)
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import relationship

Base = declarative_base()

class Region(Base):
    __tablename__ = "regions"
    region_id = Column(Integer, primary_key=True)
    region_name = Column(String(50), nullable=False)

    cities = relationship("City", back_populates="region")

class WeatherCode(Base):
    __tablename__ = "weather_codes"
    code = Column(Integer, primary_key=True)
    description = Column(String(100), nullable=False)

    weather = relationship("Weather", back_populates="weather_code_rel")

class City(Base):
    __tablename__ = "cities"
    city_id = Column(Integer, primary_key=True)
    name = Column(String(50), nullable=False)
    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)
    population = Column(Integer, nullable=False)
    region_id = Column(Integer, ForeignKey('regions.region_id'), nullable=False)
    price_level = Column(Integer, nullable=False)
    safety_level = Column(Integer, nullable=False)
    cultural_attractions = Column(Integer, nullable=False)
    nightlife = Column(Integer, nullable=False)
    parks = Column(Integer, nullable=False)
    beaches = Column(Integer, nullable=False)
    shopping = Column(Integer, nullable=False)
    public_transport_quality = Column(Integer, nullable=False)
    eco_friendly = Column(Integer, nullable=False)
    healthcare_quality = Column(Integer, nullable=False)

    region = relationship("Region", back_populates="cities")
    places = relationship("Place", back_populates="city")
    weather = relationship("Weather", back_populates="city")
    cities_seen = relationship("CitySeen", back_populates="city")
    attendance_guide = relationship("AttendanceGuide", back_populates="city")
    models_guide = relationship("ModelsGuide", back_populates="city")

class Place(Base):
    __tablename__ = "places"
    place_id = Column(Integer, primary_key=True)
    name = Column(String(100), nullable=False)
    city_id = Column(Integer, ForeignKey('cities.city_id'), nullable=False)
    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)
    type = Column(String(10), nullable=False)
    attributes = Column(String(100), nullable=False)
    environment = Column(String(10), nullable=False)
    popularity = Column(String(10), nullable=False)
    rain_friendly = Column(Integer, nullable=False)

    city = relationship("City", back_populates="places")
    attendance = relationship("Attendance", back_populates="place")
    schedules = relationship("Schedule", back_populates="place")
    places_seen = relationship("PlaceSeen", back_populates="place")
    models_guide = relationship("ModelsGuide", back_populates="place")

class User(Base):
    __tablename__ = "users"
    user_id = Column(Integer, primary_key=True)
    username = Column(String(50), unique=True, nullable=False)
    password = Column(String(50), nullable=False)
    cluster = Column(String(20), nullable=False)

    places_seen = relationship("PlaceSeen", back_populates="user")
    cities_seen = relationship("CitySeen", back_populates="user")

class Attendance(Base):
    __tablename__ = "attendance"
    place_id = Column(Integer, ForeignKey('places.place_id'), primary_key=True)
    day = Column(Date, primary_key=True)
    hour = Column(Time, primary_key=True)
    attendance = Column(Integer, nullable=False)

    place = relationship("Place", back_populates="attendance")

class Schedule(Base):
    __tablename__ = "schedules"
    schedule_id = Column(Integer, primary_key=True)
    place_id = Column(Integer, ForeignKey('places.place_id'), nullable=False)
    start_date = Column(String(10), nullable=False)
    end_date = Column(String(10), nullable=False)
    day_of_week = Column(Integer, nullable=False)
    status = Column(String(10), nullable=False)
    opening_time = Column(Time)
    last_admission = Column(Time)
    closing_time = Column(Time)
    visit_duration = Column(Time)

    place = relationship("Place", back_populates="schedules")

class PlaceSeen(Base):
    __tablename__ = "places_seen"
    user_id = Column(Integer, ForeignKey('users.user_id'), primary_key=True)
    place_id = Column(Integer, ForeignKey('places.place_id'), primary_key=True)
    date = Column(DateTime, primary_key=True)
    rating = Column(Double)

    user = relationship("User", back_populates="places_seen")
    place = relationship("Place", back_populates="places_seen")

    __table_args__ = (
        CheckConstraint('rating BETWEEN 1 AND 10'),
    )

class CitySeen(Base):
    __tablename__ = "cities_seen"
    user_id = Column(Integer, ForeignKey('users.user_id'), primary_key=True)
    city_id = Column(Integer, ForeignKey('cities.city_id'), primary_key=True)
    arrival_date = Column(Date, primary_key=True)
    depart_date = Column(Date, nullable=False)
    rating = Column(Double)

    user = relationship("User", back_populates="cities_seen")
    city = relationship("City", back_populates="cities_seen")

    __table_args__ = (
        CheckConstraint('rating BETWEEN 1 AND 10'),
        CheckConstraint('depart_date >= arrival_date'),
    )

class Weather(Base):
    __tablename__ = "weather"
    date = Column(Date, primary_key=True)
    hour = Column(Integer, primary_key=True)
    city_id = Column(Integer, ForeignKey('cities.city_id'), primary_key=True)
    year = Column(Integer, nullable=False)
    month = Column(Integer, nullable=False)
    day = Column(Integer, nullable=False)
    day_of_week = Column(Integer, nullable=False)
    temperature_2m = Column(Float, nullable=False)
    relative_humidity_2m = Column(Integer, nullable=False)
    apparent_temperature = Column(Float, nullable=False)
    precipitation = Column(Float, nullable=False)
    rain = Column(Float, nullable=False)
    snowfall = Column(Float, nullable=False)
    weather_code = Column(Integer, ForeignKey('weather_codes.code'), nullable=False)
    surface_pressure = Column(Float, nullable=False)
    cloud_cover = Column(Integer, nullable=False)
    cloud_cover_low = Column(Integer, nullable=False)
    cloud_cover_mid = Column(Integer, nullable=False)
    cloud_cover_high = Column(Integer, nullable=False)
    wind_speed_10m = Column(Float, nullable=False)
    wind_direction_10m = Column(Integer, nullable=False)
    raining = Column(Boolean, nullable=False)
    raining_probability = Column(Float)

    city = relationship("City", back_populates="weather")
    weather_code_rel = relationship("WeatherCode", back_populates="weather")

class AttendanceGuide(Base):
    __tablename__ = "attendance_guide"
    city_id = Column(Integer, ForeignKey('cities.city_id'), primary_key=True)
    month = Column(Integer, primary_key=True)
    season = Column(String(50), nullable=False)

    city = relationship("City", back_populates="attendance_guide")

class ModelsGuide(Base):
    __tablename__ = "models_guide"
    model_type = Column(String(255), primary_key=True)
    city_id = Column(Integer, ForeignKey('cities.city_id'), primary_key=True)
    place_id = Column(Integer, ForeignKey('places.place_id'), primary_key=True, nullable=True)
    path = Column(String(255), nullable=False)
    features = Column(String(255), nullable=False)
    weather_code_accuracy = Column(Double)
    raining_accuracy = Column(Double)
    attendance_accuracy = Column(Double)

    city = relationship("City", back_populates="models_guide")
    place = relationship("Place", back_populates="models_guide")

class Route(Base):
    __tablename__ = "routes"

    route_id = Column(Integer, primary_key=True, autoincrement=True)
    from_place_id = Column(Integer, ForeignKey("places.place_id"), nullable=False)
    to_place_id = Column(Integer, ForeignKey("places.place_id"), nullable=False)
    mode = Column(String(50), nullable=False)
    duration_min = Column(Float, nullable=False)
    geometry = Column(JSON, nullable=False)

    __table_args__ = (
        UniqueConstraint('from_place_id', 'to_place_id', 'mode', name='unique_route'),
    )