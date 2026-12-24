import httpx
import respx

from wincal.services.places import SEARCH_URL, USER_AGENT, PlaceSearch, parse_place


def test_parse_place() -> None:
    place = parse_place({"name": "Example Palace", "display_name": "Example Palace, Sampletown"})
    assert place is not None
    assert place.name == "Example Palace"
    unnamed = parse_place({"display_name": "Example Street 9, Sampletown"})
    assert unnamed is not None
    assert unnamed.name == "Example Street 9"
    assert parse_place({"display_name": ""}) is None


@respx.mock
def test_search_identifies_the_app_and_drops_duplicates() -> None:
    hit = {"name": "Music Hall", "display_name": "Music Hall, Sampletown"}
    route = respx.get(SEARCH_URL).mock(return_value=httpx.Response(200, json=[hit, hit, "junk"]))
    places = PlaceSearch().search("music hall")
    assert [p.name for p in places] == ["Music Hall"]
    request = route.calls[0].request
    assert request.headers["User-Agent"] == USER_AGENT
    assert request.url.params["q"] == "music hall"


def test_blank_query_sends_nothing() -> None:
    assert PlaceSearch().search("   ") == []
