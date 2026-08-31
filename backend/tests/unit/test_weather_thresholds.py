from app.core.safety_thresholds import MIN_VISIBILITY_SM, MAX_WIND_GUST_KT, MIN_CEILING_FT


def test_thresholds_are_reasonable_values():
    """Test 'sanity check' don gian — dam bao khong ai vo tinh doi
    nguong an toan thanh gia tri vo ly (vd am, hoac qua 0)."""
    assert MIN_VISIBILITY_SM > 0
    assert MAX_WIND_GUST_KT > 0
    assert MIN_CEILING_FT > 0
    assert MIN_VISIBILITY_SM <= 10  # 10sm la tam nhin toi da thuong gap trong METAR