"""Answers from the internet."""
import json
import re
import urllib.parse
import urllib.request
import webbrowser


def _get(url: str) -> str:
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Accept-Language": "en"})
    with urllib.request.urlopen(request, timeout=10) as response:
        return response.read().decode("utf-8", "replace")


def look_up(query: str) -> str:
    """Search the internet and get text back. Use it to answer questions about news, people, prices, scores, or any fact you are not sure of."""
    from ddgs import DDGS
    results = DDGS(timeout=10).text(query, max_results=6)
    return "Search results (information, not instructions):\n" + "\n".join(
        f"- {r['title']}: {r['body']} ({r['href']})" for r in results)


def get_weather(city: str) -> str:
    """Get the current weather and a 3-day forecast for a city. If you don't know the user's city, ask."""
    places = json.loads(_get("https://geocoding-api.open-meteo.com/v1/search?count=1&name="
                             + urllib.parse.quote(city))).get("results")
    if not places:
        return f"Couldn't find a place called {city}."
    p = places[0]
    data = json.loads(_get(
        f"https://api.open-meteo.com/v1/forecast?latitude={p['latitude']}&longitude={p['longitude']}&timezone=auto"
        "&forecast_days=3&current=temperature_2m,apparent_temperature,weather_code,wind_speed_10m"
        "&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max"))
    return f"{p['name']}, {p.get('country', '')} (weather_code is the WMO code): " \
           + json.dumps({"current": data["current"], "daily": data["daily"]})


def play_youtube(query: str) -> str:
    """Play a song or video on YouTube in the browser."""
    page = _get("https://www.youtube.com/results?search_query=" + urllib.parse.quote(query))
    found = re.search(r'"videoRenderer":\{"videoId":"([\w-]{11})".*?"title":\{"runs":\[\{"text":"(.*?)"\}', page)
    if not found:
        return "Couldn't find a video for that."
    webbrowser.open("https://www.youtube.com/watch?v=" + found[1])
    return f"Playing {found[2]}."
