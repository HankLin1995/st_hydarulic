from design_rainfall import generate_design_rainfall, to_csv


def test_generate_design_rainfall_uses_expected_shape():
    points = generate_design_rainfall(2500, 20, 0.75)

    assert len(points) == 144
    assert points[0].time == "0:00"
    assert points[-1].time == "23:50"
    assert max(point.value for point in points) == points[72].value


def test_csv_header_matches_requested_format():
    points = generate_design_rainfall(2500, 20, 0.75, duration_hours=1)
    csv_text = to_csv(points)

    assert csv_text.splitlines()[0] == "Time(H:M),Value"
