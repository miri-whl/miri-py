# Weather API Reference v1.1.0

Complete API reference for the Weather API Service with examples, error handling, and agent integration patterns.

## Base URL
```
http://localhost:8000
```

## Authentication
No authentication required for basic usage. For live weather data, configure the `OPENWEATHER_API_KEY` environment variable.

## Rate Limiting
- **Default**: 100 requests per minute per IP
- **Burst**: 10 requests per second
- **Headers**: Rate limit information included in response headers

## Content Type
All requests and responses use `application/json` content type.

## Error Handling
All errors follow RFC 7807 Problem Details standard with structured error responses.

---

## Endpoints

### GET /

**Description**: Service information and navigation links

**Parameters**: None

**Response**: 200 OK
```json
{
  "message": "Welcome to the Weather API Service",
  "version": "1.1.0",
  "docs": "/docs",
  "health": "/health",
  "weather": "/weather?city=London&country=GB"
}
```

**Example**:
```bash
curl http://localhost:8000/
```

---

### GET /health

**Description**: Service health status with dependency checks

**Parameters**: None

**Response**: 200 OK
```json
{
  "status": "healthy",
  "timestamp": "2024-01-31T10:30:00Z",
  "version": "1.1.0",
  "uptime_seconds": 3600,
  "dependencies": {
    "external_weather_api": "healthy"
  }
}
```

**Response**: 503 Service Unavailable (when unhealthy)
```json
{
  "status": "unhealthy",
  "timestamp": "2024-01-31T10:30:00Z",
  "version": "1.1.0",
  "issues": [
    "External weather API unavailable"
  ]
}
```

**Example**:
```bash
curl http://localhost:8000/health
```

---

### GET /weather

**Description**: Get current weather information for a city

**Parameters**:
- `city` (required, string): City name (1-100 characters)
- `country` (optional, string): ISO 3166-1 alpha-2 country code (default: "US")

**Response**: 200 OK
```json
{
  "city": "London",
  "country": "GB",
  "temperature": 18.5,
  "description": "Partly cloudy",
  "humidity": 65,
  "wind_speed": 12.3,
  "timestamp": "2024-01-31T10:30:00Z",
  "source": "live"
}
```

**Error Responses**:

**400 Bad Request** - Invalid parameters:
```json
{
  "type": "https://weather-api.com/errors/validation-error",
  "title": "Validation Error",
  "detail": "Invalid request parameters",
  "status": 400,
  "instance": "/weather",
  "errors": [
    {
      "field": "city",
      "code": "length_error",
      "message": "City name must be between 1 and 100 characters",
      "value": ""
    }
  ]
}
```

**404 Not Found** - City not found:
```json
{
  "type": "https://weather-api.com/errors/city-not-found",
  "title": "City Not Found",
  "detail": "The specified city could not be found",
  "status": 404,
  "instance": "/weather",
  "city": "InvalidCity",
  "country": "XX",
  "suggestions": [
    "Check the city name spelling",
    "Try including the country code",
    "Use a major city name in the area"
  ]
}
```

**429 Too Many Requests** - Rate limit exceeded:
```json
{
  "type": "https://weather-api.com/errors/rate-limit-exceeded",
  "title": "Rate Limit Exceeded",
  "detail": "Too many requests, please try again later",
  "status": 429,
  "instance": "/weather",
  "retry_after": 60,
  "limit": "100 per minute",
  "reset_time": "2024-01-31T10:31:00Z"
}
```

**500 Internal Server Error** - Server error:
```json
{
  "type": "https://weather-api.com/errors/internal-error",
  "title": "Internal Server Error",
  "detail": "An unexpected error occurred",
  "status": 500,
  "instance": "/weather",
  "correlation_id": "abc123-def456-ghi789",
  "timestamp": "2024-01-31T10:30:00Z"
}
```

**Examples**:

Basic request:
```bash
curl "http://localhost:8000/weather?city=London"
```

With country code:
```bash
curl "http://localhost:8000/weather?city=London&country=GB"
```

Handle errors with jq:
```bash
response=$(curl -s "http://localhost:8000/weather?city=InvalidCity")
echo $response | jq '.suggestions[]'
```

---

## Agent Integration Examples

### Python with httpx
```python
import asyncio
import httpx
from typing import Optional, Dict, Any

class WeatherAPIClient:
    def __init__(self, base_url: str = "http://localhost:8000"):
        self.base_url = base_url
    
    async def get_weather(
        self, 
        city: str, 
        country: str = "US"
    ) -> Optional[Dict[str, Any]]:
        """Get weather data with error handling."""
        async with httpx.AsyncClient() as client:
            try:
                response = await client.get(
                    f"{self.base_url}/weather",
                    params={"city": city, "country": country},
                    timeout=10.0
                )
                
                if response.status_code == 200:
                    return response.json()
                elif response.status_code == 404:
                    error_data = response.json()
                    print(f"City not found: {error_data.get('suggestions', [])}")
                    return None
                elif response.status_code == 429:
                    error_data = response.json()
                    retry_after = error_data.get('retry_after', 60)
                    print(f"Rate limited. Retry after {retry_after} seconds")
                    return None
                else:
                    print(f"API error: {response.status_code}")
                    return None
                    
            except httpx.TimeoutException:
                print("Request timeout")
                return None
            except Exception as e:
                print(f"Unexpected error: {e}")
                return None

# Usage
async def main():
    client = WeatherAPIClient()
    weather = await client.get_weather("London", "GB")
    if weather:
        print(f"Temperature in {weather['city']}: {weather['temperature']}°C")

asyncio.run(main())
```

### JavaScript/Node.js with fetch
```javascript
class WeatherAPIClient {
    constructor(baseUrl = 'http://localhost:8000') {
        this.baseUrl = baseUrl;
    }
    
    async getWeather(city, country = 'US') {
        try {
            const url = new URL('/weather', this.baseUrl);
            url.searchParams.set('city', city);
            url.searchParams.set('country', country);
            
            const response = await fetch(url, {
                method: 'GET',
                headers: {
                    'Accept': 'application/json',
                },
                signal: AbortSignal.timeout(10000) // 10 second timeout
            });
            
            const data = await response.json();
            
            if (response.ok) {
                return data;
            } else if (response.status === 404) {
                console.log('City not found:', data.suggestions);
                return null;
            } else if (response.status === 429) {
                console.log(`Rate limited. Retry after ${data.retry_after} seconds`);
                return null;
            } else {
                console.error('API error:', response.status, data);
                return null;
            }
            
        } catch (error) {
            if (error.name === 'TimeoutError') {
                console.error('Request timeout');
            } else {
                console.error('Unexpected error:', error);
            }
            return null;
        }
    }
}

// Usage
const client = new WeatherAPIClient();
client.getWeather('London', 'GB').then(weather => {
    if (weather) {
        console.log(`Temperature in ${weather.city}: ${weather.temperature}°C`);
    }
});
```

### Batch Processing Example
```python
import asyncio
from typing import List, Dict

async def get_weather_batch(cities: List[Dict[str, str]]) -> List[Dict]:
    """Get weather for multiple cities with rate limiting."""
    client = WeatherAPIClient()
    semaphore = asyncio.Semaphore(5)  # Max 5 concurrent requests
    
    async def fetch_with_semaphore(city_info):
        async with semaphore:
            result = await client.get_weather(
                city_info['city'], 
                city_info.get('country', 'US')
            )
            return {
                'input': city_info,
                'weather': result,
                'success': result is not None
            }
    
    tasks = [fetch_with_semaphore(city) for city in cities]
    return await asyncio.gather(*tasks)

# Usage
cities = [
    {'city': 'London', 'country': 'GB'},
    {'city': 'New York', 'country': 'US'},
    {'city': 'Tokyo', 'country': 'JP'},
    {'city': 'Sydney', 'country': 'AU'}
]

results = await get_weather_batch(cities)
for result in results:
    if result['success']:
        weather = result['weather']
        print(f"{weather['city']}: {weather['temperature']}°C")
    else:
        print(f"Failed to get weather for {result['input']['city']}")
```

## Response Headers

### Standard Headers
- `Content-Type`: `application/json`
- `Content-Length`: Response body size
- `Date`: Response timestamp

### Rate Limiting Headers
- `X-RateLimit-Limit`: Request limit per window
- `X-RateLimit-Remaining`: Remaining requests in current window
- `X-RateLimit-Reset`: Timestamp when rate limit resets
- `Retry-After`: Seconds to wait before retrying (when rate limited)

### Error Correlation
- `X-Correlation-ID`: Unique identifier for error tracking

## Status Codes

| Code | Description | When |
|------|-------------|------|
| 200 | OK | Successful request |
| 400 | Bad Request | Invalid parameters |
| 404 | Not Found | City not found |
| 422 | Unprocessable Entity | Validation error |
| 429 | Too Many Requests | Rate limit exceeded |
| 500 | Internal Server Error | Server error |
| 503 | Service Unavailable | Service temporarily unavailable |

## OpenAPI Specification

The complete OpenAPI 3.0 specification is available at:
- **JSON**: [/docs/api/openapi.json](openapi.json)
- **Interactive**: [/docs](/docs)
- **ReDoc**: [/redoc](/redoc)
