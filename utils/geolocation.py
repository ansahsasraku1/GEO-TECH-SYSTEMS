"""Browser-side, one-time location capture for attendance."""
import math
import time

import streamlit as st

from utils import attendance

LOCATION_MAX_AGE_SECONDS = 120


_LOCATION_COMPONENT = st.components.v2.component(
    "geotech_attendance_location",
    html="""
    <div class="location-capture">
      <button id="capture-location" type="button">Capture current location</button>
      <span id="location-status" role="status" aria-live="polite"></span>
    </div>
    """,
    css="""
    .location-capture {
      display: flex;
      align-items: center;
      flex-wrap: wrap;
      gap: 0.75rem;
      font: 14px "Inter", "Source Sans", "Segoe UI", system-ui, sans-serif;
    }
    #capture-location {
      min-height: 2.5rem;
      border: 1px solid #cdd5e3;
      border-radius: 8px;
      padding: 0.5rem 0.95rem;
      color: #0b3d91;
      background: #ffffff;
      font: inherit;
      font-weight: 600;
      cursor: pointer;
      box-shadow: 0 1px 2px rgba(16, 24, 40, 0.05);
      transition: background-color 160ms ease, border-color 160ms ease;
    }
    #capture-location:hover { background: #eef3fb; border-color: #0b3d91; }
    #capture-location:focus-visible {
      outline: none;
      box-shadow: 0 0 0 3px rgba(11, 61, 145, 0.25);
    }
    #location-status { color: #5d6a82; font-size: 13px; line-height: 1.45; }
    """,
    js="""
    export default function (component) {
      const { parentElement, setStateValue } = component
      const button = parentElement.querySelector("#capture-location")
      const status = parentElement.querySelector("#location-status")
      if (!button || !status) return

      const captureLocation = () => {
        setStateValue("location", null)
        setStateValue("error", "")
        status.textContent = "Requesting location permission..."

        if (!navigator.geolocation) {
          const message = "This browser does not support location access."
          status.textContent = message
          setStateValue("error", message)
          return
        }

        navigator.geolocation.getCurrentPosition(
          (position) => {
            setStateValue("location", {
              latitude: position.coords.latitude,
              longitude: position.coords.longitude,
              accuracy: position.coords.accuracy,
              timestamp: Date.now()
            })
            status.textContent = "Location captured. You can now sign in or out."
          },
          (error) => {
            const messages = {
              1: "Location permission was denied. Allow location access in browser settings.",
              2: "Your location could not be determined. Try again outdoors or near a window.",
              3: "The location request timed out. Try again."
            }
            const message = messages[error.code] || "Unable to capture your location."
            status.textContent = message
            setStateValue("error", message)
          },
          { enableHighAccuracy: true, timeout: 20000, maximumAge: 0 }
        )
      }

      button.onclick = captureLocation
      if (button.dataset.initialRequestStarted !== "true") {
        button.dataset.initialRequestStarted = "true"
        captureLocation()
      }
    }
    """,
)


def capture_location(*, key: str):
    return _LOCATION_COMPONENT(
        key=key,
        on_location_change=lambda: None,
        on_error_change=lambda: None,
    )


def attendance_reading(location, office_latitude, office_longitude, radius_m):
    """Validate a fresh browser location and return distance/accuracy when inside the fence."""
    if not isinstance(location, dict):
        return None, "Capture your current location before signing attendance."
    try:
        latitude = float(location["latitude"])
        longitude = float(location["longitude"])
        accuracy_m = float(location["accuracy"])
        captured_at = float(location["timestamp"]) / 1000
    except (KeyError, TypeError, ValueError):
        return None, "The location reading was invalid. Capture your location again."

    age = time.time() - captured_at
    if not math.isfinite(age) or age < -5 or age > LOCATION_MAX_AGE_SECONDS:
        return None, "The location reading expired. Capture your location again."
    try:
        within_area, distance_m, message = attendance.check_geofence(
            latitude,
            longitude,
            accuracy_m,
            office_latitude,
            office_longitude,
            radius_m,
        )
    except ValueError as exc:
        return None, str(exc)
    if not within_area:
        return None, (
            f"{message} Estimated distance: {distance_m:.0f} m. "
            "Move closer to the office and capture your location again."
        )
    return (distance_m, accuracy_m), (
        f"Location confirmed: {distance_m:.0f} m from the office "
        f"(GPS accuracy ±{accuracy_m:.0f} m)."
    )


def device_type() -> str:
    """Best-effort device class based on the browser's user-agent header."""
    user_agent = (st.context.headers.get("User-Agent") or "").lower()
    if "ipad" in user_agent or "tablet" in user_agent or (
        "android" in user_agent and "mobile" not in user_agent
    ):
        return "Tablet"
    if "mobi" in user_agent or "iphone" in user_agent:
        return "Phone"
    return "Computer"
