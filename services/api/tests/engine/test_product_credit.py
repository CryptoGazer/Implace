import pytest

from booklet.entries import antigens_of
from engine.assess import evaluate_full
from tests.engine.helpers import AS_OF, dose, person


@pytest.mark.parametrize(
    "product,code", [("Zostavax", "zoster"), ("MenC", "men_acwy"), ("Beyfortus", "rsv")]
)
def test_non_equivalent_product_is_not_credited(product, code):
    assert code not in antigens_of(product, None)[0]
    legacy = dose(code, "2021").model_copy(update={"product_raw": product})
    profile = person("2009-01-01" if code == "men_acwy" else "1948-01-01")
    out = evaluate_full(code, profile, [legacy], AS_OF, "ZH", {})
    assert out.status not in ("UP_TO_DATE", "SERIES_IN_PROGRESS")
