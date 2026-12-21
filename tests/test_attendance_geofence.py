import config
import unittest
from datetime import date, datetime
from unittest.mock import patch

import pandas as pd
import pyarrow as pa

from utils import attendance
from utils.attendance import check_geofence, distance_between_m


class AttendanceGeofenceTests(unittest.TestCase):
    def test_office_coordinate_is_inside_fence_with_accurate_reading(self):
        within, distance, _ = check_geofence(5.6037, -0.1870, 5, 5.6037, -0.1870)

        self.assertTrue(within)
        self.assertEqual(distance, 0)

    def test_position_beyond_100_metres_is_rejected(self):
        distance = distance_between_m(5.6037, -0.1870, 5.6037, -0.1858)

        within, actual_distance, _ = check_geofence(
            5.6037, -0.1858, 5, 5.6037, -0.1870
        )
        self.assertGreater(distance, 100)
        self.assertFalse(within)
        self.assertAlmostEqual(actual_distance, distance)

    def test_uncertain_accuracy_cannot_cross_the_fence_boundary(self):
        within, distance, _ = check_geofence(
            5.6037, -0.1865, 70, 5.6037, -0.1870
        )

        self.assertGreater(distance, 0)
        self.assertFalse(within)

    def test_invalid_coordinate_is_rejected(self):
        with self.assertRaises(ValueError):
            check_geofence(91, 0, 5, 5.6037, -0.1870)

    def test_attendance_history_hours_are_arrow_compatible_numeric_values(self):
        users = pd.DataFrame([{"user_id": "U0001", "created_at": "2026-11-24"}])
        records = pd.DataFrame([
            {
                "user_id": "U0001",
                "date": "2026-11-24",
                "sign_in_time": "08:00:00",
                "sign_out_time": "16:30:00",
            },
            {
                "user_id": "U0001",
                "date": "2026-11-25",
                "sign_in_time": "08:00:00",
                "sign_out_time": "",
            },
        ])

        with (
            patch("utils.attendance.storage.now", return_value=datetime(2026, 11, 25, 12)),
            patch("utils.attendance.close_expired_sessions", return_value=0),
            patch("utils.attendance.work_settings.work_hours",
                  return_value=dict(attendance.work_settings.DEFAULT_WORK_HOURS)),
            patch("utils.attendance.storage.read_table", side_effect=[users, records]),
        ):
            history = attendance.history(
                "U0001", date(2026, 11, 24), date(2026, 11, 25)
            )

        self.assertTrue(pd.api.types.is_numeric_dtype(history["Hours"]))
        self.assertEqual(history.loc[1, "Hours"], 8.5)
        self.assertTrue(pd.isna(history.loc[0, "Hours"]))
        pa.Table.from_pandas(history, preserve_index=False)


if __name__ == "__main__":
    unittest.main()


class GeofenceMessageTests(unittest.TestCase):
    OFFICE = (5.567989, -0.206333)

    def test_far_away_says_how_far(self):
        ok, _, msg = attendance.check_geofence(5.6, -0.2, 10, *self.OFFICE, radius_m=150)
        self.assertFalse(ok)
        self.assertIn("from the office", msg)

    def test_inside_but_imprecise_says_use_phone(self):
        # 40 m from the office, but the laptop only knows its position to within 400 m
        ok, _, msg = attendance.check_geofence(5.56835, -0.206333, 400, *self.OFFICE, radius_m=150)
        self.assertFalse(ok)
        self.assertIn("not precise enough", msg)
        self.assertIn("phone", msg)

    def test_precise_phone_at_office_passes(self):
        ok, _, _ = attendance.check_geofence(5.56835, -0.206333, 15, *self.OFFICE, radius_m=150)
        self.assertTrue(ok)

    def test_configured_radius_is_150_m(self):
        self.assertEqual(config.ATTENDANCE_RADIUS_METERS, 150)

