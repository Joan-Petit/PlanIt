# Place Recommender API

## Installation

To install and set up the Place Recommender API, follow these steps:

1. Clone the repository:
```
git clone https://github.com/joanpetitba/ProjecteFinal
```

2. Create a virtual environment and activate it:
```
python -m venv venv
source venv/bin/activate  # On Windows, use `venv\Scripts\activate`
```

3. Install the required dependencies:
```
pip install -r requirements.txt
```

4. Start the API server:
```
python main.py
```

The API will now be running at `http://localhost:8000`.

## Usage

The Place Recommender API provides the following endpoints:

### Authentication

- `POST /login`: Authenticate a user and obtain an access token.
- `POST /register`: Register a new user.

### Recommendations

- `GET /recommendations/places`: Get personalized place recommendations for the authenticated user.
- `GET /recommendations/cities-weather`: Get recommended cities with current weather information.

### Route Generation

- `GET /routes`: Generate an optimized daily route for the authenticated user, based on the specified start and end dates, and city.

### Rating

- `POST /rate`: Allow the authenticated user to rate a visited place.

### User Information

- `GET /me`: Retrieve information about the authenticated user.

To use the API, you will need to obtain an access token by logging in. Include the access token in the `Authorization` header of your requests as `Bearer <token>`.

## API Reference

### Authentication

**Login**
- Endpoint: `POST /login`
- Request Body:
  - `username`: The username of the user.
  - `password`: The password of the user.
- Response:
  - `username`: The username of the authenticated user.
  - `user_id`: The ID of the authenticated user.
  - `access_token`: The access token to be used in subsequent requests.
  - `token_type`: The type of the access token (always "bearer").

**Register**
- Endpoint: `POST /register`
- Request Body:
  - `username`: The username of the new user.
  - `password`: The password of the new user.
- Response:
  - `user_id`: The ID of the newly created user.
  - `username`: The username of the newly created user.

### Recommendations

**Get Place Recommendations**
- Endpoint: `GET /recommendations/places`
- Response:
  - `place_id`: The ID of the recommended place.
  - `name`: The name of the recommended place.
  - `city_id`: The ID of the city where the recommended place is located.
  - `type`: The type of the recommended place.
  - `attributes`: The attributes of the recommended place.
  - `hybrid_score`: The hybrid score of the recommended place.

**Get City Recommendations with Weather**
- Endpoint: `GET /recommendations/cities-weather`
- Response:
  - `city_id`: The ID of the recommended city.
  - `city_name`: The name of the recommended city.
  - `date`: The date of the weather information.
  - `hour`: The hour of the weather information.
  - `weather_code`: The code of the weather condition.
  - `weather_name`: The name of the weather condition.
  - `raining_probability`: The probability of rain.

### Route Generation

**Generate Optimized Route**
- Endpoint: `GET /routes`
- Query Parameters:
  - `start_date`: The start date of the route.
  - `end_date`: The end date of the route.
  - `city_id`: The ID of the city for which to generate the route.
- Response:
  - `start_date`: The start date of the generated route.
  - `end_date`: The end date of the generated route.
  - `city_id`: The ID of the city for which the route was generated.
  - `routes`: A dictionary containing the optimized daily routes, with the following structure:
    - `{day: {'places': [...], 'geometry': [...]}}`

### Rating

**Rate a Place**
- Endpoint: `POST /rate`
- Request Body:
  - `place_id`: The ID of the place to be rated.
  - `rating`: The rating for the place (between 1 and 10).
- Response:
  - `response`: `True` if the rating was successfully saved, `False` otherwise.

### User Information

**Get User Information**
- Endpoint: `GET /me`
- Response:
  - `message`: A greeting message with the username of the authenticated user.
